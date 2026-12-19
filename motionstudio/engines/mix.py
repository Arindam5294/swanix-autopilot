"""Mix: Studio engines working together in one video. Each scene goes to the engine that suits it best (charts and lists ->
Remotion, maths -> Manim, 3D / space -> three.js, real-world footage -> Montage when a stock key is set; the
storyboard may also name a scene's "engine"). Consecutive scenes on the same engine render together, any engine
that fails falls back to Remotion for its scenes only, and the parts are joined at the exact plan length."""
import os, pathlib, re, shutil, subprocess
from util import SIZES, log, tool, run, duration, have

MATH = re.compile(r"\b(math|equation|formula|theorem|proof|calculus|algebra|geometry|derivative|integral|vector|graph of)\b", re.I)
THREE = re.compile(r"\b(3d|planet|galaxy|orbit|molecule|atom|space|universe|black hole|rotating|globe)\b", re.I)
REAL = re.compile(r"\b(footage|city|ocean|sea|nature|forest|people|crowd|street|animal|wildlife|travel|mountain|office|factory)\b", re.I)
KNOWN = ("remotion", "manim", "threejs", "montage", "motion-canvas", "hyperframes")


def pick(s):
    want = str(s.get("engine") or "").lower()
    if want in KNOWN:
        return want
    t = s.get("type", "title")
    text = " ".join(str(s.get(k, "")) for k in ("heading", "body", "visual_prompt", "narration"))
    if t in ("stat", "chart", "bullets", "cta", "quote"):
        return "remotion"                      # data and text scenes look sharpest in Remotion
    if t == "three" or THREE.search(text):
        return "threejs"
    if t == "diagram" and MATH.search(text) or MATH.search(text) and have("manim"):
        return "manim" if have("manim") else "remotion"
    if REAL.search(text) and (os.environ.get("PEXELS_API_KEY") or os.environ.get("PIXABAY_API_KEY")):
        return "montage"
    return "remotion"


def balance(scenes, chosen):
    """Every video uses several engines together: with 4+ scenes, the hook opens in 3D (three.js), a list or
    diagram scene is drawn by Manim, and a real-world scene uses footage (Montage) when a stock key is set, so no
    video is one engine alone. Data scenes (stat, chart, cta) always stay on Remotion for sharp type."""
    chosen = list(chosen)
    if len(scenes) < 4:
        return chosen
    free = lambda i: scenes[i].get("type") not in ("stat", "chart", "cta") and not scenes[i].get("engine")
    if "threejs" not in chosen and free(0):
        chosen[0] = "threejs"
    if "manim" not in chosen and have("manim"):
        for i, s in enumerate(scenes):
            if i and free(i) and s.get("type") in ("diagram", "bullets") and chosen[i] == "remotion":
                chosen[i] = "manim"; break
    if "montage" not in chosen and (os.environ.get("PEXELS_API_KEY") or os.environ.get("PIXABAY_API_KEY")):
        for i, s in enumerate(scenes):
            if i and free(i) and s.get("type") in ("title", "quote") and chosen[i] == "remotion":
                chosen[i] = "montage"; break
    return chosen


def render(plan, out, work):
    from engines import get
    work = pathlib.Path(work) / "mix"; work.mkdir(parents=True, exist_ok=True)
    w, h = SIZES[plan["aspect"]]
    chosen = balance(plan["scenes"], [pick(s) for s in plan["scenes"]])
    groups = []
    for s, e in zip(plan["scenes"], chosen):
        if groups and groups[-1][0] == e:
            groups[-1][1].append(s)
        else:
            groups.append([e, [s]])
    log("mix: " + " | ".join(f"{e} x{len(g)}" for e, g in groups))
    parts = []
    for i, (eng, scenes) in enumerate(groups):
        sub = dict(plan, scenes=scenes, engine=eng)
        want = sum(float(s["duration"]) for s in scenes)
        raw = work / f"part{i:02d}_{eng}.mp4"
        try:
            get(eng).render(sub, raw, work / f"w{i:02d}")
            tool(f"mix:{eng}", "used", f"{len(scenes)} scene(s)")
        except Exception as e:
            if eng == "remotion":
                raise
            log(f"mix: {eng} failed ({str(e)[:200]}), Remotion renders these {len(scenes)} scene(s)")
            tool(f"mix:{eng}", "failed -> remotion", str(e)[:160])
            get("remotion").render(dict(sub, engine="remotion"), raw, work / f"w{i:02d}r")
        # same size / fps / pixel format and the exact length of its scenes, so the joins stay in sync with the voice
        fixed = work / f"fix{i:02d}.mp4"
        run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-an", "-vf",
             f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,fps=30,setsar=1,"
             f"tpad=stop_mode=clone:stop_duration=5,format=yuv420p", "-t", f"{want:.3f}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", str(fixed)])
        parts.append(fixed)
    if len(parts) == 1:
        shutil.copy(parts[0], out)
        return out
    lst = work / "parts.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    log(f"mix: {len(parts)} parts joined, {duration(str(out)):.2f}s")
    return out
