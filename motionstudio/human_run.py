#!/usr/bin/env python3
"""Opt-in realistic-human shot ("engine": "human"): MakeHuman CC0 human + CMU mocap + Cycles.

Nothing here is used by the default engines (edge-tts, three.js cinema, shatter are unchanged).

  python motionstudio/human_run.py --brief motionstudio/examples/human_test.json            # everything, one machine
  python motionstudio/human_run.py --stage setup   --brief B                                  # fetch assets -> $MS_WORK/human/assets.json
  python motionstudio/human_run.py --stage chunks  --brief B                                  # JSON list of frame ranges
  python motionstudio/human_run.py --stage preview --brief B                                  # stage 1 Workbench + stage 2 EEVEE previews
  python motionstudio/human_run.py --stage frames  --brief B --range 1-12 --frames_dir D      # stage 3 Cycles frames
  python motionstudio/human_run.py --stage stills  --brief B                                  # elbow / knee / hand / face close-ups
  python motionstudio/human_run.py --stage encode  --brief B --frames_dir D                   # MP4 + contact sheet + credits

Staged previews are opt-in: "preview": ["workbench", "eevee"] in the brief (or --preview workbench,eevee).
  stage 1 workbench: solid shading, every 6th frame, 50% size -> preview_1_workbench.mp4 + .jpg sheet (layout / camera)
  stage 2 eevee:     EEVEE, every 2nd frame, 50% size       -> preview_2_eevee.mp4 + .jpg sheet (light / material)
  stage 3 cycles:    the final render.
Previews need an OpenGL context (the workflow uses xvfb + Mesa). If one cannot open, the preview is skipped with a
warning and the Cycles render still runs.
Brief keys: human{skin,hair,eyes,clothes,muscle,tone}, mocap{clip,start,heading,look_up,arms_in,finger_curl,foot_lock},
set{hdri,floor,hdri_strength,floor_tint}, camera{lens,fstop,azimuth,distance,distance_end,height,handheld},
render{samples,noise_threshold,shutter,exposure,scale,quality}, seconds, fps, size.
"""
import argparse, glob, json, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
BL = os.path.join(HERE, "blender")
WORK = os.path.join(os.environ.get("MS_WORK", "/tmp/motionstudio"), "human")
OUT = os.path.join(HERE, "out", "human")
QUALITY = {"draft": {"scale": 0.5, "samples": 24}, "standard": {"scale": 1.0, "samples": 48}, "final": {"scale": 1.0, "samples": 64}}


def blender():
    return os.environ.get("MS_BLENDER") or shutil.which("blender") or "blender"


def load_brief(p):
    b = json.load(open(p)) if not p.strip().startswith("{") else json.loads(p)
    q = b.get("render", {}).get("quality")
    if q in QUALITY:
        for k, v in QUALITY[q].items():
            b.setdefault("render", {}).setdefault(k, v)
    return b


def write_brief(b):
    os.makedirs(WORK, exist_ok=True)
    p = os.path.join(WORK, "brief.json"); json.dump(b, open(p, "w"), indent=1); return p


def setup(bp):
    os.makedirs(WORK, exist_ok=True)
    ap = os.path.join(WORK, "assets.json")
    if not os.path.exists(ap):
        r = subprocess.run([sys.executable, os.path.join(BL, "human_setup.py"), bp], capture_output=True, text=True)
        if r.returncode:
            sys.exit("human_setup failed: " + r.stderr[-1500:])
        open(ap, "w").write(r.stdout.strip().splitlines()[-1])
    return ap


def shot(bp, ap, out_dir, *extra, log=None):
    cmd = [blender(), "-b", "--factory-startup", "-P", os.path.join(BL, "human_shot.py"), "--", bp, ap, out_dir, *extra]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if log:
        open(log, "a").write(r.stdout[-20000:] + r.stderr[-5000:])
    rep = [l for l in r.stdout.splitlines() if l.startswith("HUMAN_SHOT ")]
    return r.returncode, (json.loads(rep[-1][11:]) if rep else None), r.stdout[-2000:] + r.stderr[-2000:]


def nframes(b):
    return int(round(float(b.get("seconds", 5.0)) * int(b.get("fps", 24))))


def chunks(b, size=12):
    n = nframes(b)
    return [f"{a}-{min(n, a + size - 1)}" for a in range(1, n + 1, size)]


def ffmpeg_seq(pattern_dir, out_mp4, fps, files=None):
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    if files:  # arbitrary list (previews): concat via a numbered temp dir
        tmp = out_mp4 + "_seq"; os.makedirs(tmp, exist_ok=True)
        for i, f in enumerate(files):
            shutil.copy(f, os.path.join(tmp, f"s_{i:04d}.png"))
        src = os.path.join(tmp, "s_%04d.png")
    else:
        tmp = None; src = os.path.join(pattern_dir, "f_%04d.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", src, "-c:v", "libx264", "-preset", "slow",
                    "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_mp4], check=True)
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)


def sheet(files, out_jpg, cols=5, width=384):
    from PIL import Image
    ims = [Image.open(f).convert("RGB") for f in files]
    if not ims:
        return
    w = width; h = int(ims[0].height * w / ims[0].width)
    rows = (len(ims) + cols - 1) // cols
    S = Image.new("RGB", (cols * w, rows * h))
    for i, im in enumerate(ims):
        S.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
    S.save(out_jpg, quality=88)


def preview(b, bp, ap, stages):
    os.makedirs(OUT, exist_ok=True)
    n = nframes(b); fps = int(b.get("fps", 24)); done = {}
    for k, (stage, step) in enumerate((("workbench", 6), ("eevee", 2)), 1):
        if stage not in stages:
            continue
        d = os.path.join(WORK, f"preview_{stage}"); os.makedirs(d, exist_ok=True)
        t = time.time(); ok = True
        frames = list(range(1, n + 1, step))
        # one Blender process per contiguous run would re-render skipped frames; render them one by one instead
        for f in frames:
            rc, rep, tail = shot(bp, ap, d, "--stage", stage, "--scale", "0.5", "--range", f"{f}-{f}", log=os.path.join(OUT, f"preview_{stage}.log"))
            if rc or not os.path.exists(os.path.join(d, f"f_{f:04d}.png")):
                print(f"::warning::preview stage {k} ({stage}) skipped: {tail[-400:]}"); ok = False; break
        if ok:
            files = [os.path.join(d, f"f_{f:04d}.png") for f in frames]
            ffmpeg_seq(d, os.path.join(OUT, f"preview_{k}_{stage}.mp4"), max(1, fps // step), files)
            sheet(files[:: max(1, len(files) // 10)][:10], os.path.join(OUT, f"preview_{k}_{stage}.jpg"))
            done[stage] = round(time.time() - t, 1)
    print("PREVIEW", json.dumps(done))
    return done


def stills(b, bp, ap, frame=None):
    os.makedirs(OUT, exist_ok=True)
    f = str(frame or b.get("inspect_frame", 40))
    for c in ("closeup-elbow", "closeup-knee", "closeup-hand", "closeup-hand-back", "closeup-face"):
        rc, rep, tail = shot(bp, ap, OUT, "--stage", "cycles", "--scale", "0.5", "--samples", str(b.get("render", {}).get("samples", 64)),
                             "--still", f, "--cam", c)
        if rc:
            print("::warning::still", c, "failed", tail[-300:])


def frames(b, bp, ap, rng, d):
    os.makedirs(d, exist_ok=True)
    shutil.copy(ap, os.path.join(d, "assets.json"))  # licences travel with the frames to the encode job
    rc, rep, tail = shot(bp, ap, d, "--stage", "cycles", "--range", rng, "--report", os.path.join(d, f"report_{rng}.json"))
    if rc:
        sys.exit("render failed: " + tail)
    print("FRAMES", rng, json.dumps(rep))


def encode(b, bp, ap, d):
    os.makedirs(OUT, exist_ok=True)
    fps = int(b.get("fps", 24)); n = nframes(b)
    have = sorted(glob.glob(os.path.join(d, "f_*.png")))
    if len(have) < n:
        sys.exit(f"only {len(have)}/{n} frames")
    mp4 = os.path.join(OUT, "human_test.mp4")
    ffmpeg_seq(d, mp4, fps)
    sheet(have[:: max(1, n // 10)][:10], os.path.join(OUT, "contact.jpg"))
    reps = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(d, "report_*.json")))]
    lic = json.load(open(ap)).get("licences", {})
    credits = {"brief": b, "licences": lic, "render": reps[:1], "render_seconds_per_chunk": [r.get("render_s") for r in reps]}
    json.dump(credits, open(os.path.join(OUT, "credits.json"), "w"), indent=1)
    print("ENCODED", mp4)


def main():
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--brief", default=os.path.join(HERE, "examples", "human_test.json"))
    ap_.add_argument("--stage", default="all", choices=["all", "setup", "chunks", "preview", "frames", "stills", "encode"])
    ap_.add_argument("--range"); ap_.add_argument("--frames_dir", default=os.path.join(WORK, "frames"))
    ap_.add_argument("--preview", help="comma list overriding the brief, e.g. workbench,eevee or none")
    a = ap_.parse_args()
    b = load_brief(a.brief)
    if a.preview is not None:
        b["preview"] = [] if a.preview in ("", "none", "off") else a.preview.split(",")
    if a.stage == "chunks":
        print(json.dumps(chunks(b))); return
    bp = write_brief(b)
    if a.stage == "encode":
        return encode(b, bp, os.path.join(a.frames_dir, "assets.json"), a.frames_dir)
    ap = setup(bp)
    if a.stage == "setup":
        print(ap); return
    if a.stage in ("preview", "all") and b.get("preview"):
        preview(b, bp, ap, b["preview"])
    if a.stage == "preview":
        return
    if a.stage == "stills":
        stills(b, bp, ap); return
    if a.stage == "frames":
        frames(b, bp, ap, a.range or f"1-{nframes(b)}", a.frames_dir); return
    if a.stage == "all":
        frames(b, bp, ap, f"1-{nframes(b)}", a.frames_dir); stills(b, bp, ap)
    encode(b, bp, ap, a.frames_dir)


if __name__ == "__main__":
    main()
