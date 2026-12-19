"""Storyboard writer. Gemini first (JSON mode), then Groq, then OpenRouter; built-in demo plan when no key works.

Plan schema (every engine reads the same thing):
  {title, theme, aspect, fps, engine, style, music_mood,
   scenes: [{type, heading, body, items[], value, unit, prefix, data[{label,value}], quote, author,
             shape, keywords[], visual_prompt, narration, duration}]}
Scene types: title, bullets, stat, chart, diagram, three, quote, cta."""
import json, os, pathlib, re, sys

from util import MS, ROOT, log, tool

sys.path.insert(0, str(ROOT))
try:
    from common import ai as swanix_ai          # reuse the repo's HTTP + OpenAI-style helpers
except Exception:                               # running outside the repo
    swanix_ai = None

TYPES = ("title", "bullets", "stat", "chart", "diagram", "three", "quote", "cta")
THEMES = ("violet", "ocean", "ember", "forest", "rose")
ENGINES = ("mix", "remotion", "manim", "motion-canvas", "threejs", "hyperframes", "montage", "veo")


def director_notes():
    p = MS / "skills" / "director-notes.md"
    return p.read_text() if p.exists() else ""


def prompt_for(user_prompt, aspect, seconds, engine):
    n = max(3, min(10, round(seconds / 5)))
    return f"""You are the director of a short motion-graphics video. Write its storyboard as JSON only.

USER PROMPT: {user_prompt}
FORMAT: aspect {aspect}, about {seconds} seconds total, {n} scenes (+-1). Engine: {engine}.

{director_notes()}

Return exactly this JSON shape (no markdown):
{{"title": str, "theme": one of {list(THEMES)}, "engine": one of {list(ENGINES)} (pick the best fit if engine is auto),
 "music_mood": "calm|upbeat|epic|dark", "scenes": [{{
   "type": one of {list(TYPES)},
   "heading": "<= 6 words", "body": "<= 10 words (optional)",
   "items": ["<= 4 words", ...] (bullets/diagram, 3-5 items),
   "value": number, "unit": str, "prefix": str (stat only),
   "data": [{{"label": str, "value": number}}] (chart only, 3-6 bars, real numbers only),
   "quote": str, "author": str (quote only),
   "shape": "torus|sphere|cube" (three only),
   "keywords": ["2-3 stock footage search words"],
   "visual_prompt": "one cinematic sentence describing the shot (for AI video engines)",
   "narration": "1-2 spoken sentences, conversational, <= 28 words",
   "duration": seconds}}]}}
Rules: first scene type title (a hook), last scene type cta. Never invent statistics: if unsure, use bullets instead of stat/chart.
Narration must match what is on screen. Keep on-screen text short."""


def _gemini_models(k):
    """Preferred model first, then Google's rolling alias, then whatever flash model the key can list."""
    seen = []
    for m in (os.environ.get("GEMINI_MODEL"), "gemini-flash-latest", "gemini-2.5-flash"):
        if m and m not in seen:
            seen.append(m)
    try:
        import json as _j, urllib.request as _u
        req = _u.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", headers={"x-goog-api-key": k})
        with _u.urlopen(req, timeout=30) as r:
            ms = _j.loads(r.read()).get("models", [])
        names = [x["name"].split("/", 1)[-1] for x in ms if "generateContent" in x.get("supportedGenerationMethods", [])]
        flash = [n for n in names if "flash" in n and "image" not in n and "tts" not in n and "live" not in n]
        flash.sort(key=lambda n: ("preview" in n or "exp" in n, "lite" in n, n), reverse=False)
        for n in flash:
            if n not in seen:
                seen.append(n)
    except Exception as e:
        print(f"gemini list models failed: {e}")
    return seen


def _gemini(p):
    k = os.environ.get("GEMINI_API_KEY")
    if not k:
        raise RuntimeError("no GEMINI_API_KEY")
    body = {"contents": [{"parts": [{"text": p}]}],
            "generationConfig": {"temperature": 0.6, "responseMimeType": "application/json", "maxOutputTokens": 8192}}
    last = None
    for m in _gemini_models(k)[:6]:
        try:
            d = swanix_ai.http(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", body,
                               {"x-goog-api-key": k}, timeout=180)
            print(f"gemini model: {m}")
            return "".join(x.get("text", "") for x in d["candidates"][0]["content"]["parts"])
        except Exception as e:
            last = e
            print(f"gemini {m} failed: {e}")
    raise RuntimeError(f"all gemini models failed: {last}")


def _groq(p):
    return swanix_ai.openai_style("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY",
                                  os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"), p)


def _openrouter(p):
    return swanix_ai.openai_style("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY",
                                  os.environ.get("OPENROUTER_MODEL", "openrouter/free"), p)


def parse_json(text):
    text = re.sub(r"^```(json)?|```$", "", text.strip(), flags=re.M)
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0) if m else text)


def demo_plan(user_prompt="Motion Studio demo"):
    topic = (user_prompt or "Motion Studio").strip().rstrip(".")[:60]
    return {"title": topic, "theme": "ocean", "engine": "remotion", "music_mood": "upbeat", "scenes": [
        {"type": "title", "heading": topic if len(topic.split()) <= 6 else "Motion Studio", "body": "prompt in, video out",
         "narration": "This video was planned, voiced, captioned and rendered by Motion Studio, on a free GitHub runner."},
        {"type": "bullets", "heading": "What happens", "items": ["A storyboard is written", "Scenes are animated", "Voice and captions added"],
         "narration": "First a storyboard is written. Then every scene is animated, and a voice and captions are added."},
        {"type": "diagram", "heading": "The pipeline", "items": ["Prompt", "Storyboard", "Render", "Final MP4"],
         "narration": "Prompt, storyboard, render, and finally one clean MP4."},
        {"type": "stat", "heading": "Open source tools", "value": 50, "unit": "+", "narration": "More than fifty open source tools are wired in."},
        {"type": "cta", "heading": "Make your own", "body": "Run workflow", "narration": "Press run workflow and make your own."},
    ]}


def normalize(plan, aspect, seconds, engine):
    scenes = []
    for s in (plan.get("scenes") or [])[:12]:
        if not isinstance(s, dict):
            continue
        t = str(s.get("type", "title")).lower().strip()
        t = {"hook": "title", "list": "bullets", "counter": "stat", "bar_chart": "chart", "flow": "diagram"}.get(t, t)
        s["type"] = t if t in TYPES else "title"
        if s["type"] == "chart":
            data = []
            for d in s.get("data") or []:
                try:
                    data.append({"label": str(d["label"])[:14], "value": float(str(d["value"]).replace(",", ""))})
                except Exception:
                    pass
            if len(data) < 2:
                s["type"], s["items"] = "bullets", [d["label"] for d in data] or [s.get("heading", "")]
            s["data"] = data
        if s["type"] == "stat":
            try:
                s["value"] = float(str(s.get("value")).replace(",", ""))
            except Exception:
                s["type"] = "title"
        if s["type"] in ("bullets", "diagram"):
            s["items"] = [str(x)[:40] for x in (s.get("items") or [])][:6] or [str(s.get("body") or s.get("heading") or "")]
        s["heading"] = str(s.get("heading") or "")[:60]
        s["narration"] = re.sub(r"\s+", " ", str(s.get("narration") or s["heading"])).strip()
        scenes.append(s)
    if not scenes:
        scenes = demo_plan()["scenes"]
    each = max(2.0, float(seconds) / len(scenes))
    for s in scenes:
        try:
            s["duration"] = max(1.5, min(20.0, float(s.get("duration") or each)))
        except Exception:
            s["duration"] = each
    plan["scenes"] = scenes
    plan["aspect"] = aspect
    plan["fps"] = 30
    plan["theme"] = plan.get("theme") if plan.get("theme") in THEMES else "violet"
    plan["engine"] = engine if engine != "auto" else (plan.get("engine") if plan.get("engine") in ENGINES else "remotion")
    plan.setdefault("style", "auto")
    return plan


def auto_engine(prompt):
    p = prompt.lower()
    if re.search(r"\b(math|equation|theorem|proof|calculus|algebra|geometry|derivative|integral|vector)\b", p):
        return "manim"
    if re.search(r"\b(3d|three\.?js|planet|galaxy|molecule|orbit|space)\b", p):
        return "threejs"
    if re.search(r"\b(footage|stock|travel|documentary|b-roll|city|nature)\b", p):
        return "montage"
    return None


def write(user_prompt, aspect="9:16", seconds=30, engine="auto"):
    p = prompt_for(user_prompt, aspect, seconds, engine)
    errors = []
    if swanix_ai:
        for name, fn in (("gemini", _gemini), ("groq", _groq), ("openrouter", _openrouter)):
            try:
                plan = parse_json(fn(p))
                if plan.get("scenes"):
                    tool("gemini-skills" if name == "gemini" else name, "used", f"storyboard via {name}")
                    plan["planned_by"] = name
                    break
            except Exception as e:
                errors.append(f"{name}: {str(e)[:160]}")
                log("planner", name, "failed:", str(e)[:200])
        else:
            plan = None
    else:
        plan = None
    if not plan:
        log("no LLM available, using the built-in demo plan", "; ".join(errors)[:400])
        plan = demo_plan(user_prompt)
        plan["planned_by"] = "demo"
    if engine == "auto":
        engine = "mix"          # auto = every engine together, each scene on the one that suits it
    return normalize(plan, aspect, seconds, engine)
