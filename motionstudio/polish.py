#!/usr/bin/env python3
"""Polish: the helper layer every story film gets after its main tool (Human / Cinema) finishes.

    python3 motionstudio/polish.py --video out/spec/film.mp4 --title "Lehar" --tagline "Ek family. Ek raat." \
        --mood "tsunami storm night" [--fx auto|rain|embers|dust|snow|none] [--brand "Swanix Motion Studios"]

1. FX layer (picked from the story's words, or --fx): rain + lightning flashes for storms / tsunami / flood,
   embers for fire / war, drifting dust for desert / ruins, snow for cold. Rendered with Pillow as a looping
   particle plate and screen-blended over the film, so it never covers the actors.
2. Film grade: gentle S-curve contrast, teal-orange balance, vignette, fine grain.
3. Title card (2.5 s) before the film and an end card (3 s) after it, with fades; the soundtrack is kept in sync.
The input file is replaced by the polished one (the unpolished original stays in a temp folder). Any failure leaves the input
untouched and exits 0 with a warning, so polish can never cost you a finished video. CPU only, no paid APIs.
"""
import argparse, json, math, os, random, re, shutil, subprocess, sys, tempfile

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
FONT2 = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
KW = [("rain", r"tsunami|storm|toofan|tufan|flood|baadh|baarish|barish|rain|cyclone|lehar|thunder|bijli"),
      ("embers", r"fire|aag|war|yudh|battle|explosion|blast|jal|burn|lava"),
      ("snow", r"snow|baraf|barf|winter|thand|ice"),
      ("dust", r"desert|ruins|dust|dhool|earthquake|bhukamp|collapse|apocalypse|doomsday")]


def sh(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def probe(v):
    o = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
                                            "-of", "json", v]))
    vs = next(s for s in o["streams"] if s["codec_type"] == "video")
    n, d = vs.get("r_frame_rate", "30/1").split("/")
    return int(vs["width"]), int(vs["height"]), float(o["format"]["duration"]), round(float(n) / float(d or 1)) or 30, \
        any(s["codec_type"] == "audio" for s in o["streams"])


def pick_fx(text):
    t = (text or "").lower()
    for name, rx in KW:
        if re.search(rx, t):
            return name
    return "none"


def plate(kind, w, h, fps, work, seconds=2.0):
    """A seamless looping particle plate on black (screen blend makes black transparent)."""
    from PIL import Image, ImageDraw, ImageFilter
    W, H = w // 2, h // 2                      # half res, upscaled: softer and 4x faster
    n = int(seconds * fps)
    rnd = random.Random(7)
    if kind == "rain":
        drops = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(0.7, 1.3)) for _ in range(int(W * H / 2600))]
    elif kind == "snow":
        drops = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(0.5, 1.5)) for _ in range(int(W * H / 5000))]
    else:
        drops = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(0.4, 1.6)) for _ in range(int(W * H / 9000))]
    d = os.path.join(work, "plate"); os.makedirs(d, exist_ok=True)
    for f in range(n):
        p = f / n
        im = Image.new("RGB", (W, H)); dr = ImageDraw.Draw(im)
        for x, y, s in drops:
            if kind == "rain":            # whole-screen loop: each drop travels exactly H*k per loop
                yy = (y + p * H * 2 * s) % H; xx = (x - p * W * 0.25 * s) % W
                c = int(90 + 60 * s); dr.line([(xx, yy), (xx - 3 * s, yy + 22 * s)], fill=(c, c, int(c * 1.1)), width=1)
            elif kind == "snow":
                yy = (y + p * H * s * 0.5) % H; xx = (x + math.sin(2 * math.pi * (p + s)) * 6) % W
                r = 1.5 * s; dr.ellipse([xx - r, yy - r, xx + r, yy + r], fill=(220, 225, 235))
            elif kind == "embers":
                yy = (y - p * H * s * 0.6) % H; xx = (x + math.sin(2 * math.pi * (p * 2 + s)) * 10) % W
                r = 1.2 * s; fl = 0.6 + 0.4 * math.sin(2 * math.pi * (p * 3 + s))
                dr.ellipse([xx - r, yy - r, xx + r, yy + r], fill=(int(255 * fl), int(130 * fl), int(30 * fl)))
            else:  # dust
                yy = (y + math.sin(2 * math.pi * (p + s)) * 8) % H; xx = (x + p * W * 0.3 * s) % W
                r = 1.0 * s; dr.ellipse([xx - r, yy - r, xx + r, yy + r], fill=(120, 105, 85))
        im = im.filter(ImageFilter.GaussianBlur(0.6 if kind == "rain" else 1.2))
        im.save(os.path.join(d, f"{f:04d}.png"))
    out = os.path.join(work, "plate.mp4")
    sh(["ffmpeg", "-y", "-framerate", str(fps), "-i", os.path.join(d, "%04d.png"), "-vf", f"scale={w}:{h}:flags=bicubic",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", out])
    return out


def esc(t):
    return (t or "").replace("\\", "\\\\").replace(":", "\\:").replace("'", "\u2019").replace("%", "\\%")


def card(path, w, h, fps, secs, big, small, has_audio):
    fs = max(40, int(w * 0.075)); fs2 = max(24, int(w * 0.034))
    fade = f"fade=t=in:st=0:d=0.6,fade=t=out:st={secs - 0.7:.2f}:d=0.7"
    wrap = lambda t, n: [x.strip() for x in re.findall(r".{1,%d}(?:\s+|$)" % n, (t or "").strip()) if x.strip()]
    big_l, small_l = wrap(big, 16)[:3], wrap(small, 32)[:2]
    lh, lh2 = int(fs * 1.25), int(fs2 * 1.4)
    total = len(big_l) * lh + (int(fs * 0.6) + len(small_l) * lh2 if small_l else 0)
    y0 = (h - total) // 2
    vf = []
    for i, line in enumerate(big_l):    # one drawtext per line, each centred on its own
        vf.append(f"drawtext=fontfile={FONT}:text='{esc(line)}':fontcolor=white:fontsize={fs}:x=(w-text_w)/2:y={y0 + i * lh}")
    y1 = y0 + len(big_l) * lh + int(fs * 0.6)
    for i, line in enumerate(small_l):
        vf.append(f"drawtext=fontfile={FONT2}:text='{esc(line)}':fontcolor=0xC8C8C8:fontsize={fs2}:x=(w-text_w)/2:y={y1 + i * lh2}")
    cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=0x07080a:s={w}x{h}:r={fps}:d={secs}"]
    if has_audio:
        cmd += ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo", "-t", str(secs)]
    cmd += ["-vf", ",".join(vf + [fade, "format=yuv420p"]), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]
    cmd += (["-c:a", "aac", "-b:a", "160k", "-shortest"] if has_audio else []) + [path]
    sh(cmd)


def polish(a):
    v = a.video
    w, h, dur, fps, has_audio = probe(v)
    work = tempfile.mkdtemp(prefix="polish_")
    fx = pick_fx(" ".join([a.mood, a.title, a.tagline])) if a.fx == "auto" else a.fx
    grade = ("curves=all='0/0 0.25/0.21 0.5/0.5 0.75/0.79 1/1',colorbalance=rs=-0.04:bs=0.05:rh=0.05:bh=-0.04,"
             "eq=saturation=1.06,vignette=PI/5,noise=alls=3:allf=t")
    body = os.path.join(work, "body.mp4")
    if fx != "none":
        pl = plate(fx, w, h, fps, work)
        flash = ",eq=brightness='if(lt(mod(t,7.3),0.08),0.18,0)':eval=frame" if fx == "rain" and re.search(r"storm|toofan|thunder|bijli|tsunami", a.mood.lower()) else ""
        fc = (f"[1:v]format=yuv420p,setpts=PTS-STARTPTS[p];[0:v]format=yuv420p[b];"
              f"[b][p]blend=all_mode=screen:all_opacity={0.55 if fx == 'rain' else 0.7}[m];[m]{grade}{flash},format=yuv420p[v]")
        cmd = ["ffmpeg", "-y", "-i", v, "-stream_loop", "-1", "-i", pl, "-filter_complex", fc, "-map", "[v]"]
    else:
        cmd = ["ffmpeg", "-y", "-i", v, "-vf", grade + ",format=yuv420p", "-map", "0:v"]
    cmd += (["-map", "0:a", "-c:a", "aac", "-b:a", "160k"] if has_audio else []) + ["-t", f"{dur:.3f}", "-c:v", "libx264",
                                                                                   "-preset", "medium", "-crf", "18", "-r", str(fps), body]
    sh(cmd)
    parts = [body]
    if a.cards:
        intro, outro = os.path.join(work, "intro.mp4"), os.path.join(work, "outro.mp4")
        card(intro, w, h, fps, 2.5, a.title, a.tagline, has_audio)
        card(outro, w, h, fps, 3.0, a.end or a.title, a.brand, has_audio)
        parts = [intro, body, outro]
    out = os.path.join(work, "final.mp4")
    n = len(parts)
    inputs = sum([["-i", p] for p in parts], [])
    streams = "".join(f"[{i}:v][{i}:a]" if has_audio else f"[{i}:v]" for i in range(n))
    fc = f"{streams}concat=n={n}:v=1:a={1 if has_audio else 0}[v]" + ("[a]" if has_audio else "")
    sh(["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", "[v]", *(["-map", "[a]", "-c:a", "aac", "-b:a", "160k"] if has_audio else []),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "9M", "-bufsize", "18M",   # grain + rain explode the
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out])                                      # bitrate; cap keeps it < 50 MB
    raw = os.path.join(work, "raw_" + os.path.basename(v))   # kept out of the output folder: one finished file is delivered
    shutil.move(v, raw); shutil.move(out, v)
    print(json.dumps({"polished": v, "fx": fx, "cards": bool(a.cards), "seconds": round(probe(v)[2], 2), "raw": raw}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", default=""); ap.add_argument("--dir", default="", help="polish the largest mp4 in this folder")
    ap.add_argument("--spec", default="", help="spec.json / film.json: title, logline and scene moods are read from it")
    ap.add_argument("--title", default=""); ap.add_argument("--tagline", default=""); ap.add_argument("--mood", default="")
    ap.add_argument("--end", default=""); ap.add_argument("--brand", default="Swanix Motion Studios")
    ap.add_argument("--fx", default="auto", choices=["auto", "rain", "embers", "dust", "snow", "none"])
    ap.add_argument("--cards", default="true")
    a = ap.parse_args()
    a.cards = str(a.cards).lower() in ("1", "true", "yes", "on")
    try:
        if a.dir and not a.video:
            vids = [os.path.join(a.dir, f) for f in os.listdir(a.dir) if f.endswith(".mp4") and not f.endswith("_raw.mp4")]
            a.video = max(vids, key=os.path.getsize) if vids else ""
        if not a.video or not os.path.exists(a.video):
            print("::warning::polish: no video to polish"); return
        if a.spec and os.path.exists(a.spec):
            s = json.load(open(a.spec, encoding="utf-8"))
            a.title = a.title or s.get("title", "")
            a.tagline = a.tagline or s.get("logline", "")[:90]
            words = [str(sc.get(k, "")) for sc in s.get("scenes", []) for k in ("set", "location", "mood")]
            a.mood = " ".join([a.mood, s.get("music_mood", ""), s.get("brief", ""), *words])
        a.title = a.title or os.path.splitext(os.path.basename(a.video))[0].replace("_", " ").title()
        polish(a)
    except subprocess.CalledProcessError as e:
        print("::warning::polish skipped (ffmpeg):", (e.stderr or b"")[-400:].decode(errors="ignore"))
    except Exception as e:
        print("::warning::polish skipped:", str(e)[:300])


if __name__ == "__main__":
    main()
