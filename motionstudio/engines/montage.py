"""Montage engine (MoneyPrinterTurbo / OpenReels style): real stock clips or photos per scene + kinetic text.
Sources, in order, per scene keywords: Pexels videos (PEXELS_API_KEY, free), Pixabay videos (PIXABAY_API_KEY, free),
Nano Banana keyframes (GEMINI_API_KEY with image access), Wikimedia Commons photos (no key, Ken Burns).
Each scene: footage cropped to the frame, darkened, heading drawn on top; scenes joined with ffmpeg."""
import json, os, pathlib, random, urllib.parse, urllib.request

from util import run, log, tool, SIZES, MS, ROOT

UA = {"User-Agent": "swanix-motion-studio/1.0 (github.com/Arindam5294/swanix-autopilot)"}
FONT = ROOT / "botbeat" / "fonts" / "Montserrat-ExtraBoldItalic.ttf"


def _get(url, headers=None, timeout=60):
    import time, urllib.error
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(headers or {})}), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 2:
                raise
            time.sleep(4 * (attempt + 1))   # Wikimedia rate limit: back off and retry


def pexels(q, portrait):
    k = os.environ.get("PEXELS_API_KEY")
    if not k:
        return None
    d = json.loads(_get(f"https://api.pexels.com/videos/search?per_page=5&orientation={'portrait' if portrait else 'landscape'}&query={urllib.parse.quote(q)}", {"Authorization": k}))
    for v in d.get("videos", []):
        files = sorted([f for f in v["video_files"] if f.get("width")], key=lambda f: abs((f["height"] if portrait else f["width"]) - 1920))
        if files:
            return ("video", files[0]["link"])


def pixabay(q, portrait):
    k = os.environ.get("PIXABAY_API_KEY")
    if not k:
        return None
    d = json.loads(_get(f"https://pixabay.com/api/videos/?key={k}&per_page=5&q={urllib.parse.quote(q)}"))
    for h in d.get("hits", []):
        v = h["videos"].get("large") or h["videos"].get("medium")
        if v and v.get("url"):
            return ("video", v["url"])


def nano_banana(prompt, path, aspect):
    k = os.environ.get("GEMINI_API_KEY")
    if not k or os.environ.get("MS_NANO_BANANA", "1") != "1":
        return None
    from engines.veo import gemini_image
    return ("image", gemini_image(prompt, path, aspect))


def commons(q):
    url = ("https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6&gsrlimit=8"
           f"&gsrsearch={urllib.parse.quote(q + ' filetype:bitmap')}&prop=imageinfo&iiprop=url|size&iiurlwidth=2000")
    d = json.loads(_get(url))
    pages = sorted((d.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        if ii.get("width", 0) >= 800 and ii.get("thumburl"):
            return ("image", ii["thumburl"])


def fetch(scene, i, work, plan):
    portrait = plan["aspect"] == "9:16"
    q = " ".join(scene.get("keywords") or [scene.get("heading", "")])[:80] or plan["title"]
    for name, fn in (("pexels", lambda: pexels(q, portrait)), ("pixabay", lambda: pixabay(q, portrait)),
                     ("nano-banana", lambda: nano_banana(scene.get("visual_prompt") or q, pathlib.Path(work) / f"nb_{i}.png", plan["aspect"])),
                     ("commons", lambda: commons(q))):
        try:
            r = fn()
            if r:
                kind, src = r
                dst = pathlib.Path(work) / f"src_{i}.{'mp4' if kind == 'video' else 'jpg'}"
                if str(src).startswith("http"):
                    dst.write_bytes(_get(src, timeout=180))
                else:
                    dst = pathlib.Path(src)
                return kind, dst, name
        except Exception as e:
            log(f"montage {name} failed for '{q}':", str(e)[:160])
    return None, None, None


def _esc(t):
    return str(t).replace("\\", "\\\\").replace(":", r"\:").replace("'", "’").replace("%", r"\%")


def render(plan, out, work):
    w, h = SIZES[plan["aspect"]]
    parts, used = [], set()
    font = f"fontfile='{FONT}':" if FONT.exists() else ""
    for i, s in enumerate(plan["scenes"]):
        kind, src, name = fetch(s, i, work, plan)
        d = s["duration"]
        part = pathlib.Path(work) / f"m_{i:02d}.mp4"
        txt = (f",drawtext={font}text='{_esc(s.get('heading', '').upper())}':fontcolor=white:fontsize={int(w * 0.075)}:"
               f"x=(w-text_w)/2:y=h*0.30:borderw=6:bordercolor=black@0.6:alpha='min(1,t/0.4)'")
        grade = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},eq=brightness=-0.08:saturation=1.1,vignette"
        if kind == "video":
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", src, "-t", f"{d:.3f}",
                   "-vf", f"{grade},fps=30{txt}", "-an"]
        elif kind == "image":
            z = random.choice(["zoom+0.0009", "max(1.15-0.0009*on,1)"])
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", src, "-t", f"{d:.3f}",
                   "-vf", f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
                          f"zoompan=z='{z}':d={int(d * 30) + 5}:s={w}x{h}:fps=30,eq=brightness=-0.08,vignette{txt}"]
        else:
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"gradients=s={w}x{h}:c0=0x140c2a:c1=0x1e90ff:speed=0.02:r=30",
                   "-t", f"{d:.3f}", "-vf", f"null{txt}"]
        run(cmd + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30", part], timeout=900)
        parts.append(part)
        used.add(name or "gradient")
    lst = pathlib.Path(work) / "montage.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
    tool("moneyprinterturbo-style montage", "used", "sources: " + ", ".join(sorted(used)))
    return out
