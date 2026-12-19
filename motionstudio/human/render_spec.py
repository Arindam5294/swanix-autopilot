#!/usr/bin/env python3
"""Render a validated Stage B spec (motionstudio/human/spec.py) into one video: every shot on its scene's own set,
characters acting their actions, the camera framed from each shot's size/lens/move and checked by camera_safety(),
narration laid OVER the action. Opt-in; nothing here changes the default engines (edge-tts, three.js cinema, shatter).

  python motionstudio/human/render_spec.py --spec S --stage plan     -> $MS_WORK/spec/plan.json + prints the chunk matrix
  python motionstudio/human/render_spec.py --spec S --stage setup    -> fetches CC0 assets for every shot
  python motionstudio/human/render_spec.py --spec S --stage measure  -> camera-safety / framing QA per shot (no render)
  python motionstudio/human/render_spec.py --spec S --stage frames --chunk s1a:1-12 --frames_dir D
  python motionstudio/human/render_spec.py --spec S --stage encode --frames_dir D   -> out/spec/<title>.mp4 + credits
  python motionstudio/human/render_spec.py --spec S                  -> everything on one machine

S is a spec.json path or JSON text (the director's output; it is validated again here).
Assets: MakeHuman CC0 (system assets + macro targets), CMU mocap, Poly Haven CC0 HDRIs/textures. Narration: free
edge-tts (falls back to espeak-ng). No music unless the spec names a file with a licence ("music": {"path", "licence"}).
"""
import argparse, asyncio, copy, glob, hashlib, json, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BL = os.path.join(ROOT, "blender")
sys.path.insert(0, HERE)
import spec as SP  # noqa: E402

WORK = os.path.join(os.environ.get("MS_WORK", "/tmp/motionstudio"), "spec")
OUT = os.path.join(ROOT, "out", "spec")
CREDIT = SP.LIB and json.load(open(os.path.join(HERE, "actions.json"))).get("credit", "")
QUALITY = {"draft": {"scale": 0.5, "samples": 24}, "standard": {"scale": 1.0, "samples": 48}, "final": {"scale": 1.0, "samples": 64}}
CHUNK = 12
ETH = {"light": ("caucasian", None), "light_f": ("caucasian", None), "medium": ("asian", None), "medium_f": ("asian", None),
       "dark": ("african", None), "dark_f": ("african", None), "older": ("caucasian", "middle"), "older_f": ("caucasian", "middle")}
AGE = {"young": "young", "adult": "adult", "old": "old", "middle": "middle"}
BUILD = {"slim": "slim", "average": "average", "muscular": "athletic", "athletic": "athletic", "heavy": "heavy"}
HAIR_HEX = ["#1a120d", "#2b1d14", "#120e0b", "#3a2618", "#4a3423"]


def blender():
    return os.environ.get("MS_BLENDER") or shutil.which("blender") or "blender"


def load_spec(s):
    sp = json.loads(s) if s.strip().startswith("{") else json.load(open(s))
    sp = sp.get("spec", sp)
    sp, issues = SP.validate(sp)
    return sp, issues


def age_of(v):
    s = str(v or "").lower()
    m = re.search(r"\d+", s)
    if m:
        n = int(m.group()); return "young" if n < 32 else "adult" if n < 45 else "middle" if n < 60 else "old"
    for k in ("old", "middle", "adult", "young"):
        if k in s:
            return k
    return "adult" if not s else "young" if any(w in s for w in ("teen", "boy", "girl", "kid")) else "adult"


def mood_of(v):
    s = str(v or "").lower()
    for keys, m in ((("night", "dark", "evening"), "night"), (("tense", "danger", "angry", "fight", "fear"), "tense"),
                    (("warm", "cosy", "cozy", "romantic", "golden"), "warm"), (("cold", "focus", "corporate", "sad", "clinical"), "cold"),
                    (("day", "sunny", "bright", "lively", "open", "happy"), "day")):
        if any(k in s for k in keys):
            return m
    return "neutral"


def human_for(c):
    eth, age_override = ETH.get(c.get("skin"), ("caucasian", None))
    seed = int(hashlib.md5(json.dumps(c, sort_keys=True).encode()).hexdigest()[:6], 16)
    h = {"body": c["gender"], "ethnicity": eth, "age": age_override or age_of(c.get("age")),
         "build": BUILD.get(str(c.get("body", "average")), "average"), "hair": SP.HAIRS.get(c.get("hair")),
         "hair_hex": c.get("hair_hex") or HAIR_HEX[seed % len(HAIR_HEX)],
         "eyebrows": "eyebrow001", "eyelashes": "eyelashes01", "eyes": "brown", "tone": [1.0, 1.0, 1.0],
         "clothes": SP.clothes_for(c["outfit"], c.get("colour_hex"))}
    if h["age"] == "old" and not c.get("hair_hex"):
        h["hair_hex"] = "#cfcac2"
    if not h["hair"]:
        h.pop("hair"); h.pop("hair_hex")
    return h


def take_for(action):
    a = SP.runnable(action)
    t = SP.LIB[a]["takes"][0]
    return a, t


def segments_for(acts, seconds):
    """one character's actions in a shot -> back-to-back mocap segments; a short non-looping take is followed by idle."""
    per = seconds / len(acts)
    out = []
    for a in acts:
        name, t = take_for(a["action"])
        loco = SP.LIB[name].get("locomotion") or t.get("cycle")
        seg = {"action": name, "clip": t["clip"], "start": float(t.get("start", 0.5)), "seconds": per,
               "cycle": bool(t.get("cycle")), "arms_out": float(t.get("arms_out", 0)), "seat": bool(SP.LIB[name].get("seat"))}
        avail = float(t["end"]) - seg["start"] if t.get("end") else None
        if avail and per > avail + 0.25 and not loco:
            seg["seconds"] = avail
            out.append(seg)
            iname, it = take_for("idle")
            out.append({"action": iname, "clip": it["clip"], "start": float(it.get("start", 0.5)), "seconds": per - avail,
                        "cycle": False, "arms_out": 0.0})
        else:
            out.append(seg)
    return out


def plan(sp, quality="standard"):
    chars = {c["id"]: c for c in sp["characters"]}
    shots = []
    q = QUALITY.get(quality, QUALITY["standard"])
    t = 0.0
    for si, sc in enumerate(sp["scenes"]):
        for hi, sh in enumerate(sc["shots"]):
            ids = []
            for a in sh["actions"]:
                if a["char"] not in ids:
                    ids.append(a["char"])
            n = len(ids)
            marks = {cid: [(-0.85 + 1.7 * k / max(1, n - 1)) if n > 1 else 0.0, 0.0] for k, cid in enumerate(ids)}
            interact = n > 1 and not any(SP.LIB[SP.runnable(a["action"])].get("locomotion") for a in sh["actions"])
            cl = []
            for k, cid in enumerate(ids):
                acts = [a for a in sh["actions"] if a["char"] == cid]
                mark = acts[0].get("mark") or marks[cid]
                face = None
                if interact:
                    other = ids[(k + 1) % n]
                    om = next((a.get("mark") for a in sh["actions"] if a["char"] == other and a.get("mark")), None) or marks[other]
                    # face the partner, opened 30 % toward the camera (-Y) so faces read on screen
                    face = [om[0], om[1] - 0.6 * abs(om[0] - mark[0])]
                cl.append({"id": cid, "human": human_for(chars[cid]), "segments": segments_for(acts, sh["seconds"]),
                           "mark": mark, "direction": acts[0].get("direction", "none"), "face": face})
            line = sh.get("line") or {}
            shots.append({"id": sh["id"], "scene": sc["id"], "t0": round(t, 3), "fps": int(sp.get("fps", 24)), "seconds": sh["seconds"],
                          "size": sp.get("size", [1920, 1080]),
                          "set": {"preset": sc["set"], "mood": mood_of(sc.get("mood"))},
                          "render": {"samples": q["samples"], "scale": q["scale"], "exposure": -0.4},
                          "characters": cl,
                          "camera": {"size": sh["size"], "lens": sh["lens"], "move": sh["move"], "angle": sh.get("angle", "eye"),
                                     "subject": sh.get("subject") or ids[0], "azimuth": (-18 if (si + hi) % 2 == 0 else 18),
                                     "min_m": sh["min_cam_m"]},
                          "line": {"who": line.get("who", "narrator"), "text": line.get("text", "")}})
            t += sh["seconds"]
    return {"title": sp.get("title", "untitled"), "logline": sp.get("logline", ""), "shots": shots, "runtime_s": round(t, 2),
            "music": sp.get("music") if isinstance(sp.get("music"), dict) else None}


def chunks(P):
    out = []
    for s in P["shots"]:
        n = int(round(s["seconds"] * s["fps"]))
        out += [f"{s['id']}:{a}-{min(n, a + CHUNK - 1)}" for a in range(1, n + 1, CHUNK)]
    return out


def shot_files(s):
    d = os.path.join(WORK, s["id"]); os.makedirs(d, exist_ok=True)
    sp_ = os.path.join(d, "shot.json"); json.dump(s, open(sp_, "w"), indent=1)
    return d, sp_


def setup_shot(s):
    """CC0 assets for one shot: makehuman + system assets for each character, every clip, the set's HDRI + floor."""
    d, _ = shot_files(s)
    ap = os.path.join(d, "assets.json")
    if os.path.exists(ap):
        return ap
    merged = {"bvh": {}, "licences": {}}
    for c in s["characters"]:
        for seg in c["segments"]:
            b = {"human": c["human"], "mocap": {"clip": seg["clip"]}, "set": s["set"]}
            bp = os.path.join(d, f"setup_{c['id']}_{seg['clip']}.json"); json.dump(b, open(bp, "w"))
            r = subprocess.run([sys.executable, os.path.join(BL, "human_setup.py"), bp], capture_output=True, text=True)
            if r.returncode:
                sys.exit(f"human_setup failed for {s['id']}/{c['id']}: " + r.stderr[-1500:])
            a = json.loads(r.stdout.strip().splitlines()[-1])
            merged["bvh"][seg["clip"]] = a["bvh"]
            for k in ("makehuman", "system", "hdri", "floor"):
                merged[k] = a[k]
            merged["licences"].update(a.get("licences", {}))
    json.dump(merged, open(ap, "w"), indent=1)
    return ap


def run_scene(s, *extra):
    d, sp_ = shot_files(s)
    ap = setup_shot(s)
    cmd = [blender(), "-b", "--factory-startup", "-P", os.path.join(BL, "human_scene.py"), "--", sp_, ap, *extra]
    r = subprocess.run(cmd, capture_output=True, text=True)
    open(os.path.join(d, "log.txt"), "a").write(r.stdout[-20000:] + "\n--- stderr ---\n" + r.stderr[-6000:])
    return r


def measure(P):
    os.makedirs(OUT, exist_ok=True)
    res = {}
    for s in P["shots"]:
        r = run_scene(s, os.path.join(WORK, s["id"], "qa"), "--measure", "1")
        line = [l for l in r.stdout.splitlines() if l.startswith("HUMAN_SCENE_QA ")]
        res[s["id"]] = json.loads(line[-1][15:]) if line else {"error": (r.stdout[-600:] + r.stderr[-900:])}
        cam = res[s["id"]].get("camera", {})
        print("QA", s["id"], json.dumps({"size": cam.get("size"), "distance_m": cam.get("distance_m"), "pullbacks": cam.get("pullbacks"),
                                        "safety_ok": (cam.get("safety") or {}).get("ok"), "min_head_m": (cam.get("safety") or {}).get("min_head_m"),
                                        "error": res[s["id"]].get("error", "")[:300]}))
    json.dump(res, open(os.path.join(OUT, "qa.json"), "w"), indent=1)
    return res


def frames(P, chunk, d):
    sid, rng = chunk.split(":")
    s = next(x for x in P["shots"] if x["id"] == sid)
    od = os.path.join(d, sid); os.makedirs(od, exist_ok=True)
    r = run_scene(s, od, "--range", rng, "--report", os.path.join(od, f"report_{rng}.json"))
    if r.returncode or not glob.glob(os.path.join(od, "f_*.png")):
        sys.exit(f"render failed {chunk}: " + r.stdout[-1500:] + r.stderr[-1500:])
    shutil.copy(os.path.join(WORK, sid, "assets.json"), os.path.join(od, "assets.json"))  # licences travel with the frames
    print("FRAMES", chunk)


# ---------------------------------------------------------------- narration (free TTS) over the action
def voice_for(text, who):
    if re.search(r"[\u0900-\u097F]", text):
        return "hi-IN-MadhurNeural" if who in ("narrator", "A") else "hi-IN-SwaraNeural"
    hinglish = re.search(r"\b(hai|nahi|kya|mein|aur|ka|ki|ke|tha|hoon|bhai|yaar|chalo)\b", text.lower())
    if hinglish:
        return "en-IN-PrabhatNeural"
    return "en-US-GuyNeural"


def tts(text, who, mp3):
    try:
        import edge_tts
        asyncio.run(edge_tts.Communicate(text, voice_for(text, who), rate="+0%").save(mp3))
        if os.path.getsize(mp3) > 0:
            return "edge-tts " + voice_for(text, who)
    except Exception as e:
        print("::warning::edge-tts failed:", str(e)[:200])
    wav = mp3[:-4] + ".wav"
    lang = "hi" if re.search(r"[\u0900-\u097F]", text) else "en"
    subprocess.run(["espeak-ng", "-v", lang, "-w", wav, text], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, mp3], check=True)
    return "espeak-ng " + lang


def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", p], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def encode(P, d):
    os.makedirs(OUT, exist_ok=True)
    parts = []
    for s in P["shots"]:
        n = int(round(s["seconds"] * s["fps"]))
        fd = os.path.join(d, s["id"])
        have = sorted(glob.glob(os.path.join(fd, "f_*.png")))
        if len(have) < n:
            sys.exit(f"shot {s['id']}: only {len(have)}/{n} frames")
        mp4 = os.path.join(WORK, f"{s['id']}.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(s["fps"]), "-i", os.path.join(fd, "f_%04d.png"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", mp4], check=True)
        parts.append(mp4)
    lst = os.path.join(WORK, "concat.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    silent = os.path.join(WORK, "picture.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent], check=True)
    total = P["runtime_s"]
    # narration: each shot's line starts 0.25 s into its shot, over the picture
    ins, filt, k, voices, warn = [], [], 0, [], []
    for s in P["shots"]:
        txt = (s.get("line") or {}).get("text", "").strip()
        if not txt:
            continue
        mp3 = os.path.join(WORK, f"vo_{s['id']}.mp3")
        voices.append({"shot": s["id"], "engine": tts(txt, s["line"].get("who", "narrator"), mp3), "text": txt})
        dl = dur(mp3)
        if dl > s["seconds"] + 1.5:
            warn.append(f"line of {s['id']} runs {dl:.1f} s over a {s['seconds']} s shot")
        ins += ["-i", mp3]; k += 1
        ms = int((s["t0"] + 0.25) * 1000)
        filt.append(f"[{k}:a]adelay={ms}|{ms},volume=1.0[v{k}]")
    music = P.get("music")
    if music and music.get("path") and music.get("licence"):
        ins += ["-i", music["path"]]; k += 1
        filt.append(f"[{k}:a]volume=0.18,afade=t=out:st={max(0, total - 1.5)}:d=1.5[v{k}]")
    final = os.path.join(OUT, re.sub(r"[^a-z0-9]+", "_", P["title"].lower()).strip("_")[:40] + ".mp4")
    if k:
        mix = "".join(f"[v{i}]" for i in range(1, k + 1)) + f"amix=inputs={k}:normalize=0:duration=longest,apad,atrim=0:{total}[a]"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, *ins, "-filter_complex", ";".join(filt + [mix]),
                        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", final], check=True)
    else:
        shutil.copy(silent, final)
    lic = {}
    for s in P["shots"]:
        ap = os.path.join(d, s["id"], "assets.json")
        if os.path.exists(ap):
            lic.update(json.load(open(ap)).get("licences", {}))
    credits = {"title": P["title"], "runtime_s": total, "shots": [{k_: s[k_] for k_ in ("id", "scene", "seconds", "set", "camera")} for s in P["shots"]],
               "narration": voices, "warnings": warn, "licences": lic, "cmu_credit": CREDIT,
               "music": music if music and music.get("licence") else "none"}
    json.dump(credits, open(os.path.join(OUT, "credits.json"), "w"), indent=1, ensure_ascii=False)
    sheet = os.path.join(OUT, "contact.jpg")
    try:
        from PIL import Image
        fs = []
        for s in P["shots"]:
            hv = sorted(glob.glob(os.path.join(d, s["id"], "f_*.png")))
            fs += [hv[0], hv[len(hv) // 2], hv[-1]]
        ims = [Image.open(f).convert("RGB") for f in fs]
        w = 384; h = int(ims[0].height * w / ims[0].width)
        S_ = Image.new("RGB", (3 * w, h * len(P["shots"])))
        for i, im in enumerate(ims):
            S_.paste(im.resize((w, h)), ((i % 3) * w, (i // 3) * h))
        S_.save(sheet, quality=88)
    except Exception as e:
        print("::warning::contact sheet:", e)
    print("ENCODED", final, json.dumps({"warnings": warn}))
    return final


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--stage", default="all", choices=["all", "plan", "setup", "measure", "frames", "encode"])
    ap.add_argument("--quality", default="standard", choices=list(QUALITY))
    ap.add_argument("--chunk"); ap.add_argument("--frames_dir", default=os.path.join(WORK, "frames"))
    a = ap.parse_args()
    sp, issues = load_spec(a.spec)
    P = plan(sp, a.quality)
    os.makedirs(WORK, exist_ok=True); os.makedirs(OUT, exist_ok=True)
    json.dump(P, open(os.path.join(WORK, "plan.json"), "w"), indent=1, ensure_ascii=False)
    open(os.path.join(OUT, "script.md"), "w").write(SP.to_markdown(sp, issues))
    if a.stage == "plan":
        print(json.dumps(chunks(P))); return
    if a.stage == "setup":
        for s in P["shots"]:
            setup_shot(s)
        print("SETUP ok"); return
    if a.stage == "measure":
        measure(P); return
    if a.stage == "frames":
        frames(P, a.chunk, a.frames_dir); return
    if a.stage == "encode":
        encode(P, a.frames_dir); return
    measure(P)
    for c in chunks(P):
        frames(P, c, a.frames_dir)
    encode(P, a.frames_dir)


if __name__ == "__main__":
    main()
