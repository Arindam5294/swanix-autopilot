#!/usr/bin/env python3
"""Turn one viral clip into a finished Botbeat Short (1080x1920, <=28 s):
hook bar on top, the real footage in the middle, word-timed captions, pro English voiceover
(signature local OmniVoice narrator, edge-tts/gTTS as backups).
Usage: python make_short.py '<json from find_clip.py>'  -> writes out/short.mp4 + out/metadata.json"""
import json, os, sys, re, asyncio, pathlib, subprocess, shutil, hashlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "common"))
from ai import ask  # same free AI chain: Gemini -> Groq -> OpenRouter
try:
    from common.tool_registry import video_prompt_bits
    TOOL_BITS = video_prompt_bits()
except Exception:
    TOOL_BITS = ""
HERE = pathlib.Path(__file__).resolve().parent
CFG = json.load(open(HERE / "config.json"))
OUT = HERE / "out"; WORK = pathlib.Path("/tmp/botbeat")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
W, H, FPS = 1080, 1920, 30

def sh(*a, **k):
    r = subprocess.run(list(a), capture_output=True, text=True, **k)
    if r.returncode: raise RuntimeError(" ".join(map(str, a))[:200] + "\n" + r.stderr[-1500:])
    return r.stdout

# Restored to the exact order that made every Short up to Oct 25 2026 (runs #33-#40 all green):
# [] = yt-dlp's own default clients, which use deno + the bgutil PO-token service (:4416) automatically.
# The Oct 26 edit that forced android/android_vr/ios first removed this default and every run failed after it.
# Extra clients stay as late fallbacks only.
ATTEMPTS = [
    [],
    ["--extractor-args", "youtube:player_client=tv,web_safari"],
    ["--extractor-args", "youtube:player_client=mweb"],
    ["--extractor-args", "youtube:player_client=android_vr"],
    ["--extractor-args", "youtube:player_client=android"],
]

def trim(p):
    lim = CFG['max_clip_minutes'] * 60
    try:
        if duration(p) > lim + 1:
            tmp = p.with_name("src_trim.mp4")
            sh("ffmpeg", "-y", "-v", "error", "-i", str(p), "-t", str(lim), "-c", "copy", str(tmp)); tmp.replace(p)
    except Exception as e:
        print("trim skipped:", e, file=sys.stderr)

def download(url):
    """Try several YouTube clients, first direct, then through the free Cloudflare WARP proxy if the workflow set one up.
    YouTube now demands a signed-in session for datacenter IPs (GitHub runners), so authenticated cookies (the
    YT_COOKIES secret -> cookies.txt) are required. The local PO-token provider (pot service on :4416) is used
    when cookies are present to pass the bot check."""
    dst = WORK / "src.mp4"
    if os.path.exists(url): shutil.copy(url, dst); return dst
    base = ["yt-dlp", "-q", "--no-playlist", "-f", "bv*[height<=1080]+ba/b[height<=1080]/b", "--merge-output-format", "mp4",
            "--hls-prefer-native", "--concurrent-fragments", "4", "-o", str(dst)]
    # No --download-sections: it hands the download to ffmpeg, which can't use the WARP SOCKS proxy (ffmpeg exit 8).
    # yt-dlp downloads natively (proxy works), then we trim locally.
    has_cookies = os.path.exists("cookies.txt")
    if has_cookies: base += ["--cookies", "cookies.txt"]
    # With a signed-in session, prefer the web player that mints a PO token via the local provider (port 4416).
    attempts = ATTEMPTS[:]
    # (Oct 26 cookie-only web/po_token override removed: invalid po_token syntax; default clients already use bgutil.)
    # Route order: your own home/residential proxy (secret YTDLP_HOME_PROXY, never blocked like datacenter IPs),
    # then direct, then the free WARP proxy. Same full-quality download on every route.
    proxies = ([os.environ["YTDLP_HOME_PROXY"]] if os.environ.get("YTDLP_HOME_PROXY") else []) + [None] \
              + ([os.environ["YTDLP_PROXY"]] if os.environ.get("YTDLP_PROXY") else [])
    last = None
    # With cookies, also try every route without them: bad/rotated cookies give HTTP 400 'invalid argument'.
    plan = [(px, extra, True) for px in proxies for extra in attempts] if has_cookies else []
    plan += [(px, extra, False) for px in proxies for extra in attempts]
    for px, extra, use_ck in plan:
        if True:
            cmd = (base if use_ck else [a for a in base if a not in ("--cookies", "cookies.txt")]) + extra + (["--proxy", px] if px else []) + [url]
            try:
                for f in WORK.glob("src.*"): f.unlink()
                sh(*cmd, timeout=600)
                if dst.exists() and dst.stat().st_size > 100000:
                    trim(dst)
                    print("downloaded via", px or "direct", extra or "default", file=sys.stderr); return dst
            except Exception as e:
                err = str(e)
                if "[Piracy]" in err or "primarily used for piracy" in err.lower():
                    raise RuntimeError(f"yt-dlp blocked this domain (piracy list): {url}") from e
                if ("not a bot" in err or "LOGIN_REQUIRED" in err or "HTTP Error 400" in err or "invalid argument" in err
                        or "Failed to extract any player response" in err or "Sign in" in err or "HTTP Error 403" in err
                        or "SABR" in err or "unable to download video data" in err):
                    last = RuntimeError(
                        "YouTube blocked this download (Sign in to confirm you’re not a bot) because the "
                        "GitHub runner looks like a robot. Fix: export cookies from a logged-in Chrome via the "
                        "'Get cookies.txt LOCALLY' extension and set them as the Actions secret YT_COOKIES "
                        "(or commit them as botbeat/cookies.txt), then re-run this workflow.\nyt-dlp said: " + err[-400:])
                elif not (last and "not a bot" in str(last)):
                    last = e
                print("download attempt failed:", px or "direct", extra or "default", "cookies" if use_ck else "no-cookies", file=sys.stderr)
    raise last or RuntimeError("download failed")

def duration(p):
    return float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)).strip())

REFUSAL = re.compile(r"no source (was )?provided|source (details|data|information)|empty fields|cannot be generated|"
                     r"can(no|')t (generate|create|write|help)|unable to (generate|create|write)|please (provide|paste|share)|"
                     r"kindly (provide|paste)|in your next message|no[- ]invention|as an ai\b|i('m| am) sorry|"
                     r"insufficient (information|details)|not enough (information|details)|placeholder", re.I)

def check_script(s):
    """Reject an LLM refusal or meta-chatter before it becomes a Short (exit 6 = drop this clip, no upload)."""
    for k in ("hook", "vo", "cta", "title", "description"):
        if not str(s.get(k, "")).strip():
            print(f"Script is missing '{k}'. Not making a Short from it.", file=sys.stderr); sys.exit(6)
    blob = " ".join(str(s.get(k, "")) for k in ("hook", "vo", "cta", "title", "description"))
    m = REFUSAL.search(blob)
    if m:
        print(f"Script is an AI refusal, not a story ('{m.group(0)}'). Not making a Short from it.", file=sys.stderr); sys.exit(6)
    if len(s["vo"].split()) < 22:
        print("Voiceover too short to be a real script. Not making a Short from it.", file=sys.stderr); sys.exit(6)
    ws = s["vo"].split()
    if len(ws) > 44:   # hard cap: keep the Short at 15-18 s even if the writer ran long (cut at the last full sentence)
        cut = " ".join(ws[:44]); m = re.search(r"^(.*[.?!])", cut, re.S)
        s["vo"] = m.group(1) if m and len(m.group(1).split()) >= 22 else cut
    return s

def script(clip):
    if clip.get("mode") == "general":
        return script_general(clip)
    prompt = f"""You are the head writer of Botbeat, a GLOBAL English AI + robotics Shorts channel (viewers mostly in India, the US,
the UK and worldwide). You write like the best Shorts creators: every second earns the next one.
Source clip title: {clip['title']}
Source description: {clip['desc'][:1200]}
Uploader: {clip.get('uploader','')}  Views: {clip.get('views',0)}
HARD RULES: only facts stated in the title/description (never invent numbers, prices, dates or quotes); no slang, no crypto,
no hype words ('insane', 'crazy', 'mind-blowing', 'game changer'); name a country only when the title/description states it and it
matters to the story (never lead with a country, lead with WHAT happens).

HOOK PLAYBOOK (0-2 s decides everything; over half of our viewers swipe away in the first 1-2 seconds, so frame 1 must grab):
1. Write 3 different hooks using 3 different formulas from this list, then pick the strongest:
   - Stakes / consequence: what this means for jobs, homes, money, safety ("THIS ROBOT JUST TOOK A WAREHOUSE SHIFT")
   - First-ever / record: only if the source says it ("FIRST ROBOT TO ...")
   - Contrast / surprise: expectation vs reality ("IT LOOKS HUMAN. IT ISN'T.")
   - Specific number from the source ("10 HOURS. NO BREAKS.")
   - Open question the clip answers ("CAN AI PASS A JOB INTERVIEW?")
   - Setup + open loop (our best Short, 95.5% stayed to watch: "Two AIs Had a Job Interview. Then THIS Happened"):
     a plain setup, then an unanswered gap ("ENGINEERS GAVE IT 3 SECONDS...", "THEN THIS HAPPENED")
   The hook must describe what is ON SCREEN in the first second, max 6 words, ALL CAPS, never generic ("YOU WON'T BELIEVE", "WATCH THIS", "WAIT FOR IT").
2. Voiceover structure (32-40 words MAX so the Short ends at 15-18 seconds, spoken fast, short sentences, zero filler):
   - Line 1 (max 8 words): start mid-action at peak tension and leave a question open, present tense, no intro, never "In this video", "Have you ever", "Meet".
   - Line 2: who made it and what it does, plainly (company / lab / product name from the source).
   - Open loop: tease the most surprising fact ("But the strangest part is...") and pay it off within the next sentence.
   - Optional, only if words remain: why it matters to a normal viewer in one short sentence, only if the source supports it.
   - Last line: a short question that connects back to line 1 so the Short loops.
3. CTA on screen at the end: max 5 words, ALL CAPS, a one-word-answer question ("WOULD YOU TRUST IT?").

Return ONLY JSON with keys:
"hook_options": the 3 hooks you wrote; "hook": the strongest one;
"vo": the voiceover; "cta": the CTA;
"title": under 60 characters: front-load the searchable subject (company / robot / model name people type), then the curiosity
  gap or stake (setup + "Then THIS Happened"-style open loop works best for us), one emoji, ending with " #shorts #ai". Never clickbait the video doesn't deliver;
"description": line 1 repeats the searchable subject in a plain sentence, then 1-2 sentences, then credit line "Clip: <uploader>",
  then "Follow @thebotbeat for a new robot or AI moment every day.", then 8 hashtags;
"tags": list of 14 tags (subject, company, product, category terms, plus broad ai/robots/tech);
"ig_caption": Instagram Reels caption: line 1 = scroll-stopping hook (max 10 words, 1 emoji), blank line, 2 short lines with the
  real facts, blank line, a question people can answer in one word in the comments, then "Follow for a new robot or AI moment every day 🤖",
  then "Clip: <uploader>", blank line, then 15 hashtags in one line: 4 big (#robots #ai #technology #tech), 6 mid (#robotics #humanoidrobot
  #artificialintelligence #futuretech #innovation #techreels), 5 niche about this exact clip (company, product, what it does)."""
    txt = ask(prompt + "\nAnswer with valid JSON only.", min_len=200)
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0))

def script_general(clip):
    """Mix mode: a big general trend. Narrate ONLY that trend; never drag robots/AI in."""
    prompt = f"""You write YouTube Shorts for Botbeat's 'Trending Now' segment: calm, professional English news narration.
Trending topic: {clip['topic']}
Source clip title: {clip['title']}
Source description: {clip['desc'][:1200]}
Uploader: {clip.get('uploader','')}
Talk ONLY about this trending topic and what the clip shows. Do NOT mention robots, AI or technology unless the
title/description is about them. Only facts stated in the title/description (never invent scores, numbers, quotes),
no slang, no crypto, no hype words.
Return ONLY JSON with keys:
"hook": top-of-screen hook, max 5 words, ALL CAPS, about {clip['topic']};
"vo": voiceover, 32-40 words max (Short must end at 15-18 s), sentence 1 (max 8 words) starts mid-action and names the most surprising thing on screen, no intro, ends with a short question that links back to sentence 1;
"cta": max 5 words ALL CAPS question shown at the end;
"title": viral title under 70 characters about {clip['topic']} with one emoji, ending with " #shorts #trending";
"description": 2-3 sentences + credit line "Clip: <uploader>" + 8 hashtags about the topic;
"tags": list of 14 tags about the topic.
"ig_caption": Instagram Reels caption: line 1 = scroll-stopping hook (max 10 words, 1 emoji), blank line, 2 short lines with the
  real facts, blank line, a question people can answer in one word in the comments, then "Follow for a new robot or AI moment every day 🤖",
  then "Clip: <uploader>", blank line, then 15 hashtags in one line: 4 big (#robots #ai #technology #tech), 6 mid (#robotics #humanoidrobot
  #artificialintelligence #futuretech #innovation #techreels), 5 niche about this exact clip (company, what it shows)."""
    txt = ask(prompt + "\nAnswer with valid JSON only.", min_len=200)
    s = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
    if re.search(r"\brobot|humanoid", s.get("vo", ""), re.I) and not re.search(r"robot|humanoid", clip["title"] + clip["desc"], re.I):
        raise RuntimeError("script drifted to robots for a non-robot trend")
    return s

def is_slideshow(src):
    """Photo slideshow / static news card? (frozen picture most of the time). Real footage moves."""
    try:
        d = min(duration(src), 120)
        out = subprocess.run(["ffmpeg", "-hide_banner", "-t", str(d), "-i", str(src), "-vf", "scale=320:-2,freezedetect=n=0.003:d=1.5",
                              "-an", "-f", "null", "-"], capture_output=True, text=True, timeout=300).stderr
        frozen = sum(float(x) for x in re.findall(r"freeze_duration: ([\d.]+)", out))
        print(f"slideshow check: {frozen:.0f}s of {d:.0f}s frozen", file=sys.stderr)
        return d > 0 and frozen / d >= CFG.get("max_frozen_ratio", 0.45)
    except Exception as e:
        print("slideshow check skipped:", e, file=sys.stderr); return False

def omni_tts(clean, mp3):
    """Signature Botbeat voice: OmniVoice (VoiceStudio's engine), local + free. Returns words or None."""
    if os.environ.get("BOTBEAT_VOICE", CFG.get("voice_engine", "omni")) != "omni":
        return None
    try:
        import omnivoice  # noqa: F401
    except Exception:  # install on the runner (CPU torch, ~3 min); any hiccup -> edge-tts
        try:
            pip = [sys.executable, "-m", "pip", "install", "-q"]
            subprocess.run(pip + ["torch", "torchaudio", "--index-url", "https://download.pytorch.org/whl/cpu"], check=True, timeout=300)
            subprocess.run(pip + ["omnivoice", "soundfile", "faster-whisper"], check=True, timeout=300)
            print("tts: OmniVoice installed", file=sys.stderr)
        except Exception as e:
            print(f"tts: OmniVoice install failed ({type(e).__name__}), using edge-tts", file=sys.stderr); return None
    tf, wj = WORK / "vo.txt", WORK / "vo_words.json"
    tf.write_text(clean)
    try:
        subprocess.run([sys.executable, str(HERE / "omni_tts.py"), str(tf), mp3, str(wj)],
                       check=True, timeout=int(CFG.get("omni_timeout", 900)))
        words = json.load(open(wj))
        if os.path.getsize(mp3) > 1000 and words:
            print("tts: used OmniVoice signature voice", file=sys.stderr); return words
    except Exception as e:
        print(f"tts: OmniVoice failed ({type(e).__name__}), falling back to edge-tts", file=sys.stderr)
    return None

async def tts(text, mp3):
    """OmniVoice signature voice first; edge-tts with retries and backup voices next; gTTS last, so a Short is never lost."""
    import edge_tts, asyncio as _a
    clean = re.sub(r"[^\w\s.,!?'%$-]", " ", text)
    clean = re.sub(r"\s+", " ", clean).strip()
    words = omni_tts(clean, mp3)
    if words: return words
    for voice in [CFG["voice"], "en-US-GuyNeural", "en-US-ChristopherNeural"]:
        for attempt in range(3):
            words = []
            try:
                c = edge_tts.Communicate(clean, voice, rate="+4%", boundary="WordBoundary")
                with open(mp3, "wb") as f:
                    async for ch in c.stream():
                        if ch["type"] == "audio": f.write(ch["data"])
                        elif ch["type"] == "WordBoundary": words.append({"t": ch["offset"]/1e7, "d": ch["duration"]/1e7, "w": ch["text"]})
                if os.path.getsize(mp3) > 1000:
                    if not words: words = _even_words(clean, mp3)
                    return words
            except Exception as e:
                print(f"tts failed: {voice} try {attempt+1}: {type(e).__name__}", file=sys.stderr)
            await _a.sleep(5 * (attempt + 1))
    from gtts import gTTS
    gTTS(clean, lang="en", tld="com").save(mp3)
    print("tts: used gTTS backup", file=sys.stderr)
    return _even_words(clean, mp3)

def _even_words(text, mp3):
    ws = text.split(); d = duration(mp3) or len(ws) * 0.35; step = d / max(1, len(ws))
    return [{"t": i * step, "d": step, "w": w} for i, w in enumerate(ws)]

def pick_segments(src, total):
    """Fast cuts on scene changes from the most active part of the clip."""
    d = duration(src)
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-t", str(min(d, 600)),
                          "-vf", "select='gt(scene,0.30)',showinfo", "-an", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    cuts = sorted({round(float(x), 2) for x in re.findall(r"pts_time:([\d.]+)", out)})
    # Hook fix: never open on the source's slow intro, logo or fade. Skip its first seconds and start the Short at the
    # busiest stretch of cuts (peak action), so frame 1 is already mid-motion.
    head = min(2.5, d * 0.1) if d > 10 else 0.0
    cuts = [c for c in cuts if c >= head]
    best, best_n = head, -1
    for c in [head] + cuts:
        if c + total > d: break
        n = sum(1 for x in cuts if c <= x < c + total)
        if n > best_n: best, best_n = c, n
    starts = [best] + [c for c in cuts if best < c < d - 2]
    segs, t = [], 0.0
    for i, s in enumerate(starts):
        nxt = starts[i+1] if i+1 < len(starts) else d
        ln = max(1.2, min(3.2, nxt - s))
        if s + ln > d: continue
        segs.append((s, ln)); t += ln
        if t >= total: break
    if t < total:   # few scene changes: one continuous run from the peak-action point
        st = best if best + total <= d else max(0.0, d - total)
        segs = [(st, min(d - st, total))]
    return segs

def wrap(s, n=16):
    words, lines, cur = s.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur: lines.append(cur); cur = w
        else: cur = (cur + " " + w).strip()
    return lines + [cur] if cur else lines

FONT_DIR = HERE / "fonts"
NEON_FONT = str(FONT_DIR / "Montserrat-BlackItalic.ttf")
NEON_FONT2 = str(FONT_DIR / "Montserrat-ExtraBoldItalic.ttf")
NEON = {"cyan": (30, 110, 255), "pink": (230, 35, 45), "yellow": (230, 35, 45), "white": (30, 110, 255)}

def _font(path, size):
    from PIL import ImageFont
    try: return ImageFont.truetype(path, size)
    except Exception: return ImageFont.truetype(FONT, size)

_SPRITES = {}
def neon_sprite(s, size, glow, path=None):
    """Bold-italic text with a white-to-tint gradient fill, thin dark outline and a solid 3D extruded shadow (blue or red). Cached."""
    from PIL import Image, ImageDraw, ImageFilter
    key = (s, size, glow, path)
    if key in _SPRITES: return _SPRITES[key]
    f = _font(path or NEON_FONT, size)
    sw = max(2, size // 26)
    depth = max(5, size // 11)
    pad = sw * 2 + depth + 16
    l, t, r, b = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), s, font=f, stroke_width=sw)
    w, h = r - l + pad * 2, b - t + pad * 2
    org = (pad - l - depth // 2, pad - t - depth // 2)
    col = NEON[glow]
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((org[0] + depth + 3, org[1] + depth + 5), s, font=f, fill=(0, 0, 0, 120), stroke_width=sw, stroke_fill=(0, 0, 0, 120))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4)))
    d = ImageDraw.Draw(im)
    for k in range(depth, 0, -1):
        c = tuple(int(x * (0.55 + 0.35 * (1 - k / depth))) for x in col)
        d.text((org[0] + k, org[1] + k), s, font=f, fill=c + (255,), stroke_width=sw, stroke_fill=c + (255,))
    d.text(org, s, font=f, fill=(15, 15, 22, 255), stroke_width=sw, stroke_fill=(15, 15, 22, 255))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).text(org, s, font=f, fill=255)
    tint = tuple(int(255 - (255 - x) * 0.55) for x in col)
    y0, y1 = org[1] + t, org[1] + b
    grad = Image.new("RGBA", (w, h))
    gd = ImageDraw.Draw(grad)
    for y in range(h):
        k = min(1, max(0, (y - y0) / max(1, y1 - y0)))
        k = max(0, (k - 0.35) / 0.65)
        gd.line([(0, y), (w, y)], fill=tuple(int(255 + (tc - 255) * k) for tc in tint) + (255,))
    im.paste(grad, (0, 0), mask)
    _SPRITES[key] = im
    return im

def overlay(words, hook, cta, total, credit):
    from PIL import Image
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) == 3 or w["w"].endswith((".", ",", "?", "!")): chunks.append(cur); cur = []
    if cur: chunks.append(cur)
    caps = []
    for i, c in enumerate(chunks):
        t0 = c[0]["t"] + 0.05; t1 = chunks[i+1][0]["t"] + 0.05 if i+1 < len(chunks) else total
        caps.append((t0, t1, " ".join(x["w"] for x in c).upper()))
    d_ = WORK / "ov"; shutil.rmtree(d_, ignore_errors=True); d_.mkdir()
    cache = {}
    def put(im, y, s, size, glow, path=None, x=None, anchor="m"):
        sp = neon_sprite(s, size, glow, path)
        while sp.width > W - 20 and size > 30:
            size -= 6; sp = neon_sprite(s, size, glow, path)
        if anchor == "r": px = (x or W - 20) - sp.width
        else: px = W // 2 - sp.width // 2
        im.alpha_composite(sp, (max(0, px), int(y - sp.height / 2)))
    from PIL import ImageDraw
    credit_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ctext = "".join(ch for ch in credit if ord(ch) < 0x2000).strip() or credit
    ImageDraw.Draw(credit_layer).text((W - 28, 1360), ctext, font=_font(NEON_FONT2, 30), fill=(255, 255, 255),
                                      stroke_width=3, stroke_fill=(0, 0, 0), anchor="rm")
    hl = wrap(hook.upper(), 14)[:3]
    hsize, gap = (96, 118) if len(hl) <= 2 else (78, 96)
    for i in range(int(total * FPS)):
        t = i / FPS
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for k, line in enumerate(hl):
            put(im, 170 + k*gap, line, hsize, "pink" if k == len(hl) - 1 else "cyan")
        if t > total - CFG.get("cta_seconds", 1.8):
            for k, line in enumerate(wrap(cta.upper(), 19)[:2]): put(im, 1500 + k*115, line, 84, "yellow")
        else:
            for t0, t1, s in caps:
                if t0 <= t < t1: put(im, 1500, s, 84 if len(s) <= 18 else 66, "cyan")
        im.alpha_composite(credit_layer)
        key = hashlib.md5(im.tobytes()).hexdigest(); p = d_ / f"{i:05d}.png"
        if key in cache: os.link(cache[key], p)
        else: im.save(p, compress_level=1); cache[key] = p
    return d_

REMOTION = HERE / "remotion"

def remotion_overlay(words, hook, cta, total, credit):
    """Animated overlay (spring-in hook bar, karaoke captions, CTA pop, progress bar) rendered by Remotion as a
    transparent PNG sequence. Same frame count and file names as overlay(), so the FFmpeg step is unchanged.
    Returns the frame folder, or None (Node/Chrome missing, BOTBEAT_OVERLAY=pil, any render error) -> PIL overlay."""
    if os.environ.get("BOTBEAT_OVERLAY", CFG.get("overlay_engine", "remotion")) != "remotion":
        return None
    if not (REMOTION / "node_modules").exists() or not shutil.which("npx"):
        print("overlay: Remotion not installed, using PIL overlay", file=sys.stderr); return None
    frames = int(total * FPS)
    props = WORK / "overlay_props.json"
    json.dump({"hook": hook, "cta": cta, "credit": credit, "frames": frames,
               "words": [{"t": float(w["t"]), "d": float(w["d"]), "w": str(w["w"])} for w in words]}, open(props, "w"))
    raw, d_ = WORK / "ov_remotion", WORK / "ov"
    shutil.rmtree(raw, ignore_errors=True); shutil.rmtree(d_, ignore_errors=True)
    try:
        sh("npx", "remotion", "render", "src/index.tsx", "Overlay", str(raw), "--sequence", "--image-format=png",
           f"--props={props}", "--log=error", cwd=str(REMOTION), timeout=int(CFG.get("remotion_timeout", 900)))
        pngs = sorted(raw.glob("*.png"), key=lambda p: int(re.findall(r"(\d+)", p.stem)[-1]))
        if len(pngs) < frames:
            raise RuntimeError(f"Remotion rendered {len(pngs)} of {frames} frames")
        d_.mkdir()
        for i, p in enumerate(pngs[:frames]): p.replace(d_ / f"{i:05d}.png")
        print(f"overlay: Remotion animated overlay, {frames} frames", file=sys.stderr)
        return d_
    except Exception as e:
        print(f"overlay: Remotion failed ({str(e)[:300]}), using PIL overlay", file=sys.stderr)
        shutil.rmtree(d_, ignore_errors=True)
        return None

def main():
    clip = json.loads(sys.argv[1])
    shutil.rmtree(WORK, ignore_errors=True); WORK.mkdir(parents=True); OUT.mkdir(exist_ok=True)
    try:
        src = download(clip["url"])
    except RuntimeError as e:
        if "not a bot" in str(e):   # blocked, not broken: exit 3 so the workflow skips cleanly and retries this clip next run
            print(e, file=sys.stderr); sys.exit(3)
        raise
    if clip.get("source", "").startswith("trend") and is_slideshow(src):
        print("This trend clip is a photo slideshow, not real footage. Skipping it.", file=sys.stderr); sys.exit(5)
    if not (clip.get("title") or "").strip():
        print("Clip has no title/description (metadata lookup failed). Skipping, clip retried next run.", file=sys.stderr); sys.exit(3)
    s = check_script(script(clip))
    words = asyncio.run(tts(s["vo"], str(WORK / "vo.mp3")))
    vo_len = duration(WORK / "vo.mp3")
    total = min(CFG["max_seconds"], vo_len + CFG.get("tail_seconds", 1.2))
    segs = pick_segments(src, total)
    BG = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=28:5,eq=brightness=-0.25"
    FG = "scale=1080:-2:flags=lanczos,crop=1080:'min(ih,1000)'"
    fc, L = "", []
    for i, (ss, ln) in enumerate(segs):
        fc += (f"[0:v]trim=start={ss}:duration={ln},setpts=PTS-STARTPTS,fps={FPS},split[a{i}][b{i}];"
               f"[a{i}]{BG}[bg{i}];[b{i}]{FG}[fg{i}];[bg{i}][fg{i}]overlay=0:(H-h)/2,setsar=1[s{i}];")
        L.append(f"[s{i}]")
    fc += "".join(L) + f"concat=n={len(segs)}:v=1:a=0,trim=duration={total}[base];"
    # Voice clash fix: while the narrator talks, the original audio is muffled (speech filtered out, only low rumble/beat
    # stays), so two voices never talk over each other. When the narrator stops, the original fades back in at full.
    E = vo_len + 0.25
    duck = (f"[0:a]asplit=2[o1][o2];"
            f"[o1]lowpass=f=280,lowpass=f=280,volume='0.5*(1-clip((t-{E:.2f})/0.4,0,1))':eval=frame[m];"
            f"[o2]volume='0.8*clip((t-{E:.2f})/0.4,0,1)':eval=frame[f];"
            f"[m][f]amix=inputs=2:normalize=0,atrim=0:{total}[bed];")
    fc += f"[base][1:v]overlay=0:0[v];[2:a]adelay=50|50,volume=1.6,apad[vo];{duck}[vo][bed]amix=inputs=2:duration=shortest:normalize=0,atrim=0:{total},loudnorm=I=-15[a]"
    credit = f"clip: {clip.get('uploader') or 'source'}"
    ov = remotion_overlay(words, s["hook"], s["cta"], total, credit) or overlay(words, s["hook"], s["cta"], total, credit)
    has_audio = "audio" in sh("ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(src))
    if not has_audio:
        fc = fc.replace(f"{duck}[vo][bed]amix=inputs=2:duration=shortest:normalize=0,", "[vo]")
    sh("ffmpeg", "-v", "error", "-y", "-i", str(src), "-framerate", str(FPS), "-i", str(ov / "%05d.png"), "-i", str(WORK / "vo.mp3"),
       "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", str(total), "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
       "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(WORK / "short.mp4"), timeout=1500)
    shutil.copy(WORK / "short.mp4", OUT / "short.mp4")
    s.update({"bucket": clip.get("bucket", ""), "china": bool(clip.get("china")), "mode": clip.get("mode", "ai"), "topic": clip.get("topic", ""), "source_url": clip["url"], "source_views": clip.get("views", 0), "seconds": round(total, 1)})
    json.dump(s, open(OUT / "metadata.json", "w"), indent=1)
    print("made", OUT / "short.mp4", round(total, 1), "s")

if __name__ == "__main__":
    main()