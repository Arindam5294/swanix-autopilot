"""Gemini video engine (Veo / Gemini Omni Flash) + Nano Banana keyframes, via the Gemini REST API.

Google shut down the Veo 3.1 *preview* models in the Gemini API on 2026-10-22; the documented successor is
`gemini-omni-1.2-flash` on the Interactions API (https://ai.google.dev/gemini-api/docs/omni). Both need a paid tier.
Order: MS_VIDEO_MODEL (default gemini-omni-1.2-flash, Interactions API) -> VEO_MODEL if you set one (legacy
predictLongRunning). Any quota / billing / permission error raises VideoUnavailable so run.py falls back to Remotion."""
import base64, json, os, pathlib, time, urllib.error, urllib.request

from util import log, run, tool, SIZES

API = "https://generativelanguage.googleapis.com/v1beta"


class VideoUnavailable(RuntimeError):
    pass


def _post(url, body, timeout=600):
    k = os.environ.get("GEMINI_API_KEY")
    if not k:
        raise VideoUnavailable("GEMINI_API_KEY not set")
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": k})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="ignore")[:400]
        if e.code in (400, 403, 404, 429) or any(w in msg.lower() for w in ("billing", "quota", "paid", "permission", "not found")):
            raise VideoUnavailable(f"HTTP {e.code}: {msg}")
        raise


def _get(url):
    req = urllib.request.Request(url, headers={"x-goog-api-key": os.environ.get("GEMINI_API_KEY", "")})
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.read()


def gemini_image(prompt, path, aspect="9:16"):
    """Nano Banana (Gemini image model) keyframe. Model via MS_IMAGE_MODEL (default gemini-2.5-flash-image)."""
    m = os.environ.get("MS_IMAGE_MODEL", "gemini-2.5-flash-image")
    d = _post(f"{API}/models/{m}:generateContent", {"contents": [{"parts": [{"text": f"{prompt}. Cinematic, {aspect} framing, no text."}]}],
                                                    "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect}}})
    for p in d["candidates"][0]["content"]["parts"]:
        if "inlineData" in p:
            pathlib.Path(path).write_bytes(base64.b64decode(p["inlineData"]["data"]))
            tool("nano-banana", "used", m)
            return str(path)
    raise VideoUnavailable("image model returned no image")


def omni_clip(prompt, aspect, out):
    m = os.environ.get("MS_VIDEO_MODEL", "gemini-omni-1.2-flash")
    d = _post(f"{API}/interactions", {"model": m, "input": prompt,
                                      "response_format": {"type": "video", "aspect_ratio": "9:16" if aspect == "9:16" else "16:9"}}, timeout=900)
    while d.get("status") not in (None, "completed", "failed", "cancelled") and d.get("id"):
        time.sleep(8)
        d = json.loads(_get(f"{API}/interactions/{d['id']}"))
    for step in d.get("steps", []):
        for c in step.get("content", []) or []:
            if c.get("type") == "video" and c.get("data"):
                pathlib.Path(out).write_bytes(base64.b64decode(c["data"]))
                return out
            if c.get("type") == "video" and c.get("uri"):
                pathlib.Path(out).write_bytes(_get(c["uri"]))
                return out
    raise VideoUnavailable(f"{m}: no video in response (status {d.get('status')})")


def veo_clip(prompt, aspect, out):
    m = os.environ.get("VEO_MODEL")
    if not m:
        raise VideoUnavailable("VEO_MODEL not set")
    op = _post(f"{API}/models/{m}:predictLongRunning", {"instances": [{"prompt": prompt}], "parameters": {"aspectRatio": aspect}})
    name = op["name"]
    for _ in range(90):
        op = json.loads(_get(f"{API}/{name}"))
        if op.get("done"):
            break
        time.sleep(10)
    if "error" in op:
        raise VideoUnavailable(str(op["error"])[:300])
    uri = op["response"]["generateVideoResponse"]["generatedSamples"][0]["video"]["uri"]
    pathlib.Path(out).write_bytes(_get(uri))
    return out


def render(plan, out, work):
    w, h = SIZES[plan["aspect"]]
    parts = []
    for i, s in enumerate(plan["scenes"]):
        prompt = s.get("visual_prompt") or f"{s.get('heading')}: {s.get('narration')}"
        raw = pathlib.Path(work) / f"veo_raw_{i}.mp4"
        last = None
        for fn in (omni_clip, veo_clip):
            try:
                fn(prompt, plan["aspect"], raw); last = None; break
            except VideoUnavailable as e:
                last = e; log(f"{fn.__name__}: {e}")
        if last:
            raise VideoUnavailable(str(last))
        part = pathlib.Path(work) / f"veo_{i:02d}.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", raw, "-t", f"{s['duration']:.3f}", "-an",
             "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=30", "-c:v", "libx264", "-crf", "19",
             "-pix_fmt", "yuv420p", part])
        parts.append(part)
    lst = pathlib.Path(work) / "veo.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
    tool("veo / gemini-omni", "used", f"{len(parts)} clips")
    return out
