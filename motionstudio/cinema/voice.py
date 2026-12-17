"""Voiceover + lip-sync for Motion Cinema.

Voice sources (in order of preference, all free):
  1. voice_file / voice_url   - the user's own recording (whole film). Lines are timed on its speech regions.
  2. tts=edge-tts | kokoro    - opt-in free TTS, one clip per line (Hinglish lines get a Hindi voice).
  3. tts=chatterbox           - opt-in, GPU-gated hook (gpu_hooks); falls back to edge-tts.
  4. none                     - silent film; captions timed from reading speed.

Lip-sync: the voice track is baked into per-video-frame mouth channels {o: open, w: wide, r: round}
from loudness + spectral shape (a cheap viseme proxy that runs on CPU). The idea of baking voice into
fixed-rate face-channel curves sampled by the renderer comes from Humanoit's voice clips
(src/motion/voice.js, MIT, https://github.com/azakhary/humanoit); Humanoit's actual voice-to-face model
(MetaHuman Speech2Face) needs separately licensed private models and is NOT included.
"""
import asyncio, os, pathlib, re, shutil, subprocess, urllib.request

import numpy as np

HINGLISH = set("kyunki kyun mera meri mere hai hain bhai yaar nahi nahin kya kaise main mujhe tum aap bas abhi wala wali kar karo raha rahi padhai pura sab kuch accha acha chal bhi toh hum humara apna apni".split())
VOICES = {"en": ["en-IN-PrabhatNeural", "en-US-AndrewNeural"], "hi": ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"]}


def _ff(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True)


def dur(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def lang_of(text):
    words = re.findall(r"[a-zA-Z]+", text.lower())
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    return "hi" if words and sum(w in HINGLISH for w in words) / len(words) >= 0.3 else "en"


def _no_proxy_env():
    # aiohttp rejects proxy URLs whose user name contains ':'; edge-tts works direct on runners
    return {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}


def _edge(text, wav, lang):
    import edge_tts
    mp3 = str(wav) + ".mp3"
    last = None
    saved = dict(os.environ)
    try:
        os.environ.clear(); os.environ.update(_no_proxy_env())
        for v in VOICES[lang]:
            try:
                asyncio.run(edge_tts.Communicate(text, v, rate="+6%").save(mp3))
                if os.path.getsize(mp3) > 1000:
                    _ff("-i", mp3, "-ar", 24000, "-ac", 1, wav)
                    return v
            except Exception as e:  # try the next voice
                last = e
    finally:
        os.environ.clear(); os.environ.update(saved)
    raise RuntimeError(f"edge-tts failed: {last}")


def _kokoro(text, wav, lang):
    from kokoro import KPipeline
    import soundfile as sf
    pipe = KPipeline(lang_code="h" if lang == "hi" else "a", repo_id="hexgrad/Kokoro-82M")
    parts = [a.numpy() if hasattr(a, "numpy") else a for _, _, a in pipe(text, voice="hm_omega" if lang == "hi" else "am_michael", speed=1.0)]
    if not parts:
        raise RuntimeError("kokoro returned no audio")
    sf.write(str(wav), np.concatenate(parts), 24000)
    return "kokoro"


def _trim(wav):
    out = str(wav) + ".t.wav"
    _ff("-i", wav, "-af", "silenceremove=start_periods=1:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_threshold=-42dB,areverse", out)
    if dur(out) > 0.2:
        shutil.move(out, wav)


def synth_lines(lines, work, engine="edge-tts", log=print):
    """Adds l['wav'], l['vo_len'], l['voice'] to each line. Returns the set of engines used."""
    used = set()
    for i, l in enumerate(lines):
        wav = pathlib.Path(work) / f"line_{i:02d}.wav"
        lang = l.get("lang") or lang_of(l["text"])
        order = {"kokoro": [_kokoro, _edge], "chatterbox": [_edge], "edge-tts": [_edge, _kokoro]}.get(engine, [_edge])
        for fn in order:
            try:
                l["voice"] = fn(l["text"], wav, lang)
                _trim(wav)
                l["wav"], l["vo_len"] = str(wav), dur(wav)
                used.add(fn.__name__.strip("_"))
                break
            except Exception as e:
                log(f"tts {fn.__name__} failed on line {i}: {str(e)[:160]}")
    return used


def fetch_user_audio(src, work):
    """voice file path or URL -> mono 24 kHz wav."""
    work = pathlib.Path(work)
    raw = work / "user_voice_src"
    if str(src).startswith(("http://", "https://")):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r, open(raw, "wb") as f:
            shutil.copyfileobj(r, f)
    else:
        shutil.copy(src, raw)
    wav = work / "user_voice.wav"
    _ff("-i", raw, "-ar", 24000, "-ac", 1, wav)
    return str(wav)


def speech_regions(wav, min_gap=0.28):
    """Energy VAD -> [(start, end), ...] in seconds."""
    x = _pcm(wav, 16000)
    hop = 160
    e = np.sqrt(np.convolve(x ** 2, np.ones(400) / 400, "same")[::hop] + 1e-12)
    db = 20 * np.log10(e)
    thr = max(np.percentile(db, 30) + 8, db.max() - 38)
    on = db > thr
    regs, s = [], None
    for i, v in enumerate(on):
        t = i * hop / 16000
        if v and s is None:
            s = t
        if not v and s is not None:
            regs.append([s, t]); s = None
    if s is not None:
        regs.append([s, len(on) * hop / 16000])
    merged = []
    for r in regs:
        if merged and r[0] - merged[-1][1] < min_gap:
            merged[-1][1] = r[1]
        elif r[1] - r[0] > 0.08:
            merged.append(r)
    return merged


def assign_user_audio(lines, wav):
    """Time the script lines on the user's recording: split speech regions in proportion to word counts."""
    regs = speech_regions(wav)
    total = dur(wav)
    if not regs:
        regs = [[0.0, total]]
    words = [max(1, len(l["text"].split())) for l in lines]
    # flatten speech time, then cut it by cumulative word share
    span = sum(b - a for a, b in regs)
    cum, acc = [], 0
    for w in words:
        acc += w; cum.append(acc / sum(words))

    def at(frac):
        need = frac * span
        for a, b in regs:
            if need <= b - a:
                return a + need
            need -= b - a
        return regs[-1][1]
    prev = regs[0][0]
    for l, c in zip(lines, cum):
        l["start"], l["end"] = round(prev, 3), round(at(c), 3)
        prev = l["end"]
        # snap the next start forward to the next speech onset
        nxt = [a for a, b in regs if a >= prev - 0.02]
        if nxt and nxt[0] - prev < 0.8:
            prev = nxt[0]
    return total


def _pcm(path, rate):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<f4").astype(np.float64)


def bake_mouth(wav, frames, fps=30, lead=1):
    """Voice track -> per-frame mouth channels. o=open (loudness), w=wide (bright vowels / E),
    r=round (dark vowels / O, U). Fast attack, slower release, one-frame visual lead."""
    rate = 16000
    x = _pcm(wav, rate)
    hop = rate / fps
    n = frames
    o, w, r = np.zeros(n), np.zeros(n), np.zeros(n)
    win = np.hanning(1024)
    freqs = np.fft.rfftfreq(1024, 1 / rate)
    lo = (freqs > 120) & (freqs < 900)
    mid = (freqs > 900) & (freqs < 2600)
    hi = (freqs > 3200) & (freqs < 7000)
    rms = np.zeros(n)
    for i in range(n):
        c = int((i + lead) * hop)
        seg = x[max(0, c - 512):c + 512]
        if len(seg) < 1024:
            seg = np.pad(seg, (0, 1024 - len(seg)))
        rms[i] = np.sqrt(np.mean(seg ** 2))
        S = np.abs(np.fft.rfft(seg * win)) ** 2
        el, em, eh = S[lo].sum(), S[mid].sum(), S[hi].sum()
        tot = el + em + eh + 1e-12
        w[i] = em / tot
        r[i] = el / tot
        # sibilants (s, sh, f) -> barely open
        if eh / tot > 0.45:
            rms[i] *= 0.45
    db = 20 * np.log10(rms + 1e-9)
    voiced = db > max(-50, db.max() - 34) if len(db) else db
    top = np.percentile(db[voiced], 95) if voiced.any() else -20
    floor = top - 26
    raw = np.clip((db - floor) / (top - floor), 0, 1) ** 0.8
    # attack/release envelope
    for i in range(n):
        p = o[i - 1] if i else 0
        o[i] = p + (raw[i] - p) * (0.75 if raw[i] > p else 0.38)
    w = np.clip((w - 0.25) / 0.4, 0, 1) * (o > 0.1)
    r = np.clip((r - 0.55) / 0.35, 0, 1) * (o > 0.1)
    q = lambda a: [round(float(v), 2) for v in a]
    return {"o": q(o), "w": q(w), "r": q(r)}


def build_track(lines, total, work):
    """Place each line's clip at its start time -> one mono 24 kHz voice track of `total` seconds."""
    out = pathlib.Path(work) / "voice.wav"
    inputs, filt = [], []
    for i, l in enumerate([l for l in lines if l.get("wav")]):
        inputs += ["-i", l["wav"]]
        ms = int(l["start"] * 1000)
        filt.append(f"[{i}:a]adelay={ms}|{ms},apad[a{i}]")
    if not inputs:
        return None
    n = len(filt)
    mix = "".join(f"[a{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0:duration=longest[m]"
    _ff(*inputs, "-filter_complex", ";".join(filt + [mix]), "-map", "[m]", "-t", f"{total:.3f}", "-ar", 24000, "-ac", 1, out)
    return str(out)
