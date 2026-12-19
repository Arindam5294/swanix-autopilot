"""Studio AI chain (free tiers only): Gemini -> Groq -> OpenRouter free models -> lighter fallbacks.

ask(prompt, system=..., check=fn) tries each model in turn. A model's answer is only accepted if it was not
cut off (finish reason) and check(text) accepts it, so a truncated HTML page or broken JSON falls through to
the next model automatically. Rate limits (HTTP 429/503) put that provider on a short cooldown.
Never logs keys."""
import json, os, re, sys, time, pathlib, urllib.request, urllib.error

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "common"))
from ai import http  # same tiny JSON-over-HTTPS helper the rest of the repo uses

DEADLINE = [None]          # run.py sets DEADLINE[0] = epoch seconds; ask() stops retrying after it
_COOL = {}                 # provider -> epoch until which we skip it
_GEMINI_FOUND = []         # discovered current Gemini Flash ids (models list API), best first
_GEMINI_LITE = []          # discovered Flash-Lite ids, best first
_GEMINI_DEAD = set()       # ids that answered 404 in this process
_GEMINI_TRIED = [False]
_OR_FREE = []              # discovered OpenRouter free models
LAST = {"model": ""}


class AIError(RuntimeError):
    pass


def _left():
    return (DEADLINE[0] - time.time()) if DEADLINE[0] else 1e9


def _scrub(s):
    s = str(s)
    for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "TELEGRAM_BOT_TOKEN"):
        v = os.environ.get(k)
        if v and len(v) > 6:
            s = s.replace(v, "***")
    return s[:300]


# ---------------- providers ----------------
def _gemini(model, prompt, system, max_tokens, temp, search=False):
    k = os.environ.get("GEMINI_API_KEY")
    if not k:
        raise AIError("no GEMINI_API_KEY")
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temp}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if search:
        body["tools"] = [{"google_search": {}}]
    d = http(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", body,
             {"x-goog-api-key": k}, timeout=360)
    c = (d.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in c.get("content", {}).get("parts", []) if not p.get("thought"))
    fin = c.get("finishReason", "")
    return text, ("length" if fin == "MAX_TOKENS" else fin.lower()), c.get("groundingMetadata")


def _openai(url, key_env, model, prompt, system, max_tokens, temp):
    k = os.environ.get(key_env)
    if not k:
        raise AIError(f"no {key_env}")
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    d = http(url, {"model": model, "messages": msgs, "max_tokens": max_tokens, "temperature": temp},
             {"Authorization": f"Bearer {k}", "HTTP-Referer": "https://github.com", "X-Title": "studio"}, timeout=360)
    if "choices" not in d:
        raise AIError(str(d.get("error", d))[:200])
    ch = d["choices"][0]
    return (ch.get("message") or {}).get("content") or "", ch.get("finish_reason") or "", None


def gemini_models():
    """Gemini model ids to try, best first: GEMINI_MODELS (if set), then current Flash models discovered from the
    models list API (Google retires ids such as gemini-2.5-flash for new keys: 404 "no longer available"), then the
    -latest aliases. Discovery runs once per process, only when a key is present."""
    pref = [m.strip() for m in os.environ.get("GEMINI_MODELS", "").split(",") if m.strip()]
    _discover_gemini()
    out = []
    for m in pref + _GEMINI_FOUND + ["gemini-flash-latest"]:
        if m not in out and m not in _GEMINI_DEAD:
            out.append(m)
    return out


def gemini_lite():
    """Cheapest current Flash-Lite id for the last-resort slot."""
    _discover_gemini()
    lite = [m for m in _GEMINI_LITE if m not in _GEMINI_DEAD]
    return lite[0] if lite else "gemini-flash-lite-latest"


def _gemini_ver(n):
    v = re.findall(r"(\d+(?:\.\d+)?)", n)
    return (float(v[0]) if v else 0, "preview" not in n, "latest" not in n)


def _discover_gemini():
    if _GEMINI_TRIED[0] or not os.environ.get("GEMINI_API_KEY"):
        return
    _GEMINI_TRIED[0] = True
    try:
        names, tok = [], ""
        for _ in range(5):
            url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200" + (f"&pageToken={tok}" if tok else "")
            req = urllib.request.Request(url, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
            d = json.loads(urllib.request.urlopen(req, timeout=30).read())
            for m in d.get("models", []):
                n = m["name"].split("/")[-1]
                if "generateContent" not in m.get("supportedGenerationMethods", []):
                    continue
                if "flash" in n and not re.search(r"image|tts|live|audio|embed|exp|thinking|8b|native|computer", n):
                    names.append(n)
            tok = d.get("nextPageToken", "")
            if not tok:
                break
        names = sorted(set(names), key=_gemini_ver, reverse=True)
        _GEMINI_FOUND.extend([n for n in names if "lite" not in n][:3])
        _GEMINI_LITE.extend([n for n in names if "lite" in n][:2])
        print("   gemini models:", ", ".join(_GEMINI_FOUND + _GEMINI_LITE) or "none listed")
    except Exception as e:
        print("   gemini discovery failed:", _scrub(e))


def _gemini_404(model, body):
    """Mark a retired id dead; if Google names a replacement ("use models/X"), try that first."""
    _GEMINI_DEAD.add(model)
    m = re.search(r"models/([a-z0-9.\-]+flash[a-z0-9.\-]*)", body.replace(f"models/{model}", ""))
    if m and m.group(1) not in _GEMINI_FOUND and m.group(1) not in _GEMINI_DEAD:
        (_GEMINI_LITE if "lite" in m.group(1) else _GEMINI_FOUND).insert(0, m.group(1))


def openrouter_free():
    if _OR_FREE:
        return _OR_FREE
    pref = [m.strip() for m in os.environ.get("OPENROUTER_MODELS", "").split(",") if m.strip()]
    good = ["nemotron-3-super", "minimax", "nemotron-3-ultra", "deepseek", "qwen", "gemma-4-31b", "glm", "kimi", "llama"]
    found = []
    try:
        d = json.loads(urllib.request.urlopen(urllib.request.Request(
            "https://openrouter.ai/api/v1/models", headers={"User-Agent": "studio"}), timeout=30).read())
        for m in d.get("data", []):
            i = m["id"]
            mx = (m.get("top_provider") or {}).get("max_completion_tokens") or 0
            if i.endswith(":free") and (m.get("context_length") or 0) >= 60000 and mx >= 16000 \
                    and not re.search(r"safety|guard|code|omni|-vl|nano|mini-|lfm|2\.6b|inkling", i):
                found.append(i)
        found.sort(key=lambda i: next((k for k, g in enumerate(good) if g in i), 99))
    except Exception as e:
        print("   openrouter model list failed:", _scrub(e))
    _OR_FREE.extend(pref + [f for f in found if f not in pref][:3] + ["openrouter/free"])
    return _OR_FREE


def chain(max_tokens):
    """(label, provider, callable(prompt, system, temp)) in preference order."""
    out = []
    for m in gemini_models():
        out.append((f"gemini:{m}", "gemini", lambda p, s, t, m=m: _gemini(m, p, s, min(max_tokens * 2, 65000), t)))
    if os.environ.get("TELEGRAM_BOT_TOKEN"):   # v5: Swanix Brain picks the strongest free model with fallback
        out.append(("brain:auto-hard", "brain", lambda p, s, t: _openai("https://swanix-brain.swanixjobs.workers.dev/llm",
                                                                       "TELEGRAM_BOT_TOKEN", "auto|hard", p, s, min(max_tokens, 12000), t)))
    gq = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
    out.append((f"groq:{gq}", "groq", lambda p, s, t: _openai("https://api.groq.com/openai/v1/chat/completions",
                                                            "GROQ_API_KEY", gq, p, s, min(max_tokens, 60000), t)))
    # Free keys stay in Cloudflare: these go through the Swanix Brain /llm proxy, authed with the Telegram bot token (2026-10-22)
    for lab, pm in (("nvidia", "nvidia|z-ai/glm-5.3-flash"), ("mistral", "mistral|mistral-medium-latest"),
                    ("inception", "inception|mercury-3"), ("nara", "nara|minimax-m3.1-flash:free"), ("itera", "itera|qwen/qwen3.8-27b"),
                    ("nvidia-nemotron", "nvidia|nvidia/nemotron-3.5-lightning-30b-a3b"), ("mistral-small", "mistral|mistral-small-latest"),
                    ("nara-nemotron", "nara|nemotron-3.5-lightning-free")):
        if os.environ.get("TELEGRAM_BOT_TOKEN"):
            out.append((f"{lab}:{pm.split('|')[1]}", lab, lambda p, s, t, pm=pm: _openai(
                "https://swanix-brain.swanixjobs.workers.dev/llm", "TELEGRAM_BOT_TOKEN", pm, p, s, min(max_tokens, 16000), t)))
    for m in openrouter_free():
        out.append((f"openrouter:{m}", "openrouter:" + m, lambda p, s, t, m=m: _openai(
            "https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY", m, p, s, min(max_tokens, 60000), t)))
    gl = gemini_lite()
    out.append((f"gemini:{gl}", "gemini-lite", lambda p, s, t: _gemini(gl, p, s, min(max_tokens * 2, 65000), t)))
    out.append(("groq:openai/gpt-oss-20b", "groq20", lambda p, s, t: _openai(
        "https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY", "openai/gpt-oss-20b", p, s, min(max_tokens, 60000), t)))
    return out


def ask(prompt, system="", max_tokens=16000, check=None, temp=0.5, rounds=2, label="ai"):
    """Return check(text) (or text) from the first model whose answer passes. Raises AIError."""
    last = "no provider tried"
    for rnd in range(rounds):
        todo, tried = chain(max_tokens), set()
        while todo:
            name, prov, fn = todo.pop(0)
            if name in tried:
                continue
            tried.add(name)
            if _COOL.get(prov, 0) > time.time():
                continue
            if _left() < 60:
                raise AIError(f"out of time ({last})")
            t0 = time.time()
            try:
                text, fin, _ = fn(prompt, system, temp)
                if fin in ("length", "max_tokens"):
                    raise AIError("answer was cut off (too long for this model)")
                if not text or not text.strip():
                    raise AIError("empty answer")
                res = check(text) if check else text
                LAST["model"] = name
                print(f"   [{label}] {name} ok in {time.time()-t0:.0f}s, {len(text)} chars")
                return res
            except urllib.error.HTTPError as e:
                body = ""
                try:
                    body = e.read().decode()[:600]
                except Exception:
                    pass
                last = f"{name}: HTTP {e.code} {body[:200]}"
                if e.code in (429, 503, 529, 500, 502):
                    _COOL[prov] = time.time() + (90 if e.code == 429 else 45)
                elif e.code == 404 and prov.startswith("gemini"):
                    _gemini_404(name.split(":", 1)[1], body)
                    _discover_gemini()
                    # retry right away with the current ids (before the other providers), not only next round
                    fresh = [c for c in chain(max_tokens) if c[1].startswith("gemini") and c[0] not in tried]
                    todo[:0] = [c for c in fresh if c[1] == prov]
                elif e.code in (400, 401, 403) and prov.startswith("gemini"):
                    _COOL[prov] = time.time() + 3600
            except Exception as e:
                last = f"{name}: {e}"
                if "Request too large" in str(e) or "413" in str(e):
                    _COOL[prov] = time.time() + 60
            print(f"   [{label}] {_scrub(last)}")
        if rnd + 1 < rounds:
            wait = min(60, max(0, _left() - 120))
            if wait <= 0:
                break
            time.sleep(wait)
    raise AIError(_scrub(last))


def researched(prompt):
    """Facts for a Studio job: Gemini grounding first, then Swanix Brain's web-search judgment call."""
    t, src = grounded(prompt)
    if t:
        return t, src
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        return None, []
    try:
        d = http("https://swanix-brain.swanixjobs.workers.dev/llm", {"think": True, "messages": [], "task": prompt + " Use web_search to check current figures. Bullets only, each with its year/source."},
                 {"authorization": "Bearer " + tok, "user-agent": "Mozilla/5.0 swanix-studio"}, timeout=150)
        t = d.get("reply") or d.get("answer") or d.get("text")
        if t:
            print("   [research] via Brain"); return t, []
    except Exception as e:
        print("   brain research unavailable:", _scrub(e))
    return None, []


def grounded(prompt, system=""):
    """Gemini + Google Search grounding (free tier allows it on Flash). Returns (text, sources) or (None, [])."""
    if not os.environ.get("GEMINI_API_KEY"):
        return None, []
    for m in gemini_models()[:2]:
        try:
            text, fin, meta = _gemini(m, prompt, system, 16000, 0.2, search=True)
            if not text:
                continue
            src = []
            for ch in (meta or {}).get("groundingChunks", []):
                w = ch.get("web") or {}
                if w.get("title"):
                    src.append(w["title"])
            if src:
                return text, sorted(set(src))[:6]
            return None, []
        except Exception as e:
            print("   grounding unavailable:", _scrub(e))
    return None, []


def see(png_path, question):
    """Gemini vision: look at a rendered image and answer. Returns text or None."""
    import base64
    k = os.environ.get("GEMINI_API_KEY")
    if not k:
        return None
    b64 = base64.b64encode(open(png_path, "rb").read()).decode()
    for m in gemini_models()[:3]:
        try:
            d = http(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                     {"contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": "image/png", "data": b64}}, {"text": question}]}],
                      "generationConfig": {"maxOutputTokens": 3000, "temperature": 0.2}}, {"x-goog-api-key": k}, timeout=120)
            c = (d.get("candidates") or [{}])[0]
            t = "".join(x.get("text", "") for x in c.get("content", {}).get("parts", []) if not x.get("thought"))
            if t.strip():
                return t
        except Exception as e:
            print("   vision unavailable on", m, _scrub(e))
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")   # fallback: free Workers AI vision via Brain
    if tok:
        try:
            import io
            from PIL import Image
            im = Image.open(png_path).convert("RGB"); im.thumbnail((1080, 1920))
            buf = io.BytesIO(); im.save(buf, "JPEG", quality=85)
            d = http("https://swanix-brain.swanixjobs.workers.dev/llm", {"see": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(), "q": question},
                     {"authorization": "Bearer " + tok, "user-agent": "Mozilla/5.0 swanix-studio"}, timeout=120)
            if d.get("text"):
                print("   [vision]", d.get("model")); return d["text"]
        except Exception as e:
            print("   cf vision unavailable:", _scrub(e))
    return None


def image(prompt, w=1024, h=1024):
    """Free Workers AI image (Leonardo Lucid Origin -> Phoenix -> Flux) via Swanix Brain. Returns JPEG data URI or None."""
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        return None
    try:
        d = http("https://swanix-brain.swanixjobs.workers.dev/llm", {"image": prompt, "w": w, "h": h},
                 {"authorization": "Bearer " + tok, "user-agent": "Mozilla/5.0 swanix-studio"}, timeout=120)
        b64 = d.get("b64")
        if not b64:
            print("   image failed:", _scrub(str(d)[:200])); return None
        import base64, io
        from PIL import Image
        im = Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
        buf = io.BytesIO(); im.save(buf, "JPEG", quality=88)
        print(f"   [image] {d.get('model')} ok {im.size}")
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception as e:
        print("   image unavailable:", _scrub(e)); return None


# ---------------- answer checkers ----------------
def strip_fences(t):
    t = t.strip()
    t = re.sub(r"^```[a-zA-Z]*\s*\n", "", t)
    t = re.sub(r"\n```\s*$", "", t)
    return t.strip()


def html_doc(t):
    """Full HTML document; must contain </html> (otherwise the model was cut off)."""
    t = strip_fences(t)
    i = min([x for x in (t.lower().find("<!doctype"), t.lower().find("<html")) if x >= 0] or [-1])
    j = t.lower().rfind("</html>")
    if i < 0 or j < 0 or j < i:
        raise AIError("HTML incomplete (no </html>)")
    doc = t[i:j + 7]
    if len(doc) < 800 or "<body" not in doc.lower():
        raise AIError("HTML too short")
    return doc


def html_fragment(t, end="<!--END-->"):
    t = strip_fences(t)
    if end not in t:
        raise AIError("fragment incomplete (no END marker)")
    t = t[:t.rfind(end)]
    t = re.sub(r"(?is)<script.*?</script>|<style.*?</style>|</?(html|head|body)[^>]*>|<!doctype[^>]*>", "", t)
    if len(t) < 400:
        raise AIError("fragment too short")
    return t.strip()


def json_obj(t):
    t = strip_fences(t)
    i = min([x for x in (t.find("{"), t.find("[")) if x >= 0] or [-1])
    if i < 0:
        raise AIError("no JSON in answer")
    j = max(t.rfind("}"), t.rfind("]"))
    s = t[i:j + 1]
    try:
        return json.loads(s)
    except Exception:
        s2 = re.sub(r",\s*([}\]])", r"\1", s)              # trailing commas
        s2 = re.sub(r"(?<!\\)\\(?![\"\\/bfnrtu])", r"\\\\", s2)  # lone backslashes (LaTeX)
        try:
            return json.loads(s2)
        except Exception as e:
            raise AIError(f"bad JSON: {e}")
