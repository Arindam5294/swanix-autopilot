"""Word-timed captions: WhisperX (CPU, int8) -> faster-whisper -> openai-whisper (if installed) -> even split of the known narration.
Writes an .srt (for platforms) and a styled .ass (burned in, active word highlighted)."""
import os, pathlib, re

from util import log, tool

MODEL = os.environ.get("MS_WHISPER_MODEL", "small")


def _whisperx(wav):
    import whisperx
    m = whisperx.load_model(MODEL, "cpu", compute_type="int8", language="en")
    audio = whisperx.load_audio(wav)
    res = m.transcribe(audio, batch_size=8)
    am, meta = whisperx.load_align_model(language_code="en", device="cpu")
    res = whisperx.align(res["segments"], am, meta, audio, "cpu", return_char_alignments=False)
    return [{"w": w["word"], "s": float(w["start"]), "e": float(w["end"])} for seg in res["segments"] for w in seg.get("words", []) if "start" in w]


def _pcm16k(wav):
    """Decode with the ffmpeg CLI (avoids PyAV version clashes) -> float32 mono 16 kHz."""
    import subprocess, numpy as np
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", wav, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0


def _faster(wav):
    from faster_whisper import WhisperModel
    m = WhisperModel(MODEL, device="cpu", compute_type="int8")
    segs, _ = m.transcribe(_pcm16k(wav), language="en", word_timestamps=True, vad_filter=False)
    return [{"w": w.word.strip(), "s": float(w.start), "e": float(w.end)} for s in segs for w in (s.words or [])]


def _openai_whisper(wav):
    """openai/whisper (MIT) as a last ASR fallback, only if `openai-whisper` is installed (not by default)."""
    import whisper
    m = whisper.load_model(os.environ.get("MS_OPENAI_WHISPER_MODEL", "base"), device="cpu")
    r = m.transcribe(_pcm16k(wav), language="en", word_timestamps=True, fp16=False)
    return [{"w": w["word"].strip(), "s": float(w["start"]), "e": float(w["end"])} for seg in r["segments"] for w in seg.get("words", [])]


def _even(plan):
    out, t = [], 0.0
    for s in plan["scenes"]:
        words = s["narration"].split()
        span = max(0.5, (s.get("_vo_len") or s["duration"]) - 0.1)
        for i, w in enumerate(words):
            out.append({"w": w, "s": t + 0.15 + span * i / len(words), "e": t + 0.15 + span * (i + 1) / len(words)})
        t += s["duration"]
    return out


def words_for(voice_wav, plan):
    for name, fn in (("whisperx", _whisperx), ("faster-whisper", _faster), ("openai-whisper", _openai_whisper)):
        try:
            w = fn(voice_wav)
            if w:
                tool(name, "used", f"{len(w)} words, model {MODEL}")
                if name != "whisperx":
                    tool("whisperx", "not used", f"fell back to {name}")
                return w
        except Exception as e:
            log(f"{name} unavailable:", str(e)[:200])
    tool("whisperx", "skipped", "no ASR installed; captions timed from the script")
    return _even(plan)


def _ts(t, ass=False):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h}:{m:02d}:{s:05.2f}" if ass else f"{h:02d}:{m:02d}:{int(s):02d},{int((s % 1) * 1000):03d}"


def groups(words, n=3):
    g, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= n or re.search(r"[.,!?;:]$", w["w"]):
            g.append(cur); cur = []
    if cur:
        g.append(cur)
    return g


def write(words, srt, ass, width, height, accent="&H00A6F23C"):
    gs = groups(words)
    with open(srt, "w") as f:
        for i, g in enumerate(gs, 1):
            f.write(f"{i}\n{_ts(g[0]['s'])} --> {_ts(g[-1]['e'])}\n{' '.join(w['w'] for w in g)}\n\n")
    size = int(height * (0.048 if height > width else 0.06))
    marginv = int(height * (0.20 if height > width else 0.08))
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Montserrat Black,{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,{max(3, size // 12)},2,2,60,60,{marginv},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for g in gs:
        for j, w in enumerate(g):
            end = g[j + 1]["s"] if j + 1 < len(g) else w["e"]
            txt = " ".join((f"{{\\c{accent}\\fscx112\\fscy112}}{x['w'].upper()}{{\\r}}" if k == j else x["w"].upper()) for k, x in enumerate(g))
            lines.append(f"Dialogue: 0,{_ts(w['s'], True)},{_ts(max(end, w['s'] + 0.05), True)},Cap,,0,0,0,,{txt}")
    pathlib.Path(ass).write_text(head + "\n".join(lines) + "\n")
    return srt, ass
