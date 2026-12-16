"""Voiceover: Kokoro-82M on CPU (Apache-2.0 weights) -> edge-tts -> silence. Each scene gets its own WAV."""
import asyncio, os, pathlib

from util import log, run, silence, duration, tool

KOKORO_VOICE = os.environ.get("MS_KOKORO_VOICE", "af_heart")
EDGE_VOICES = ["en-US-AndrewNeural", "en-US-AndrewMultilingualNeural", "en-US-GuyNeural"]   # same voices as studio/video.py
_kp = None


def _kokoro(text, wav):
    global _kp
    from kokoro import KPipeline
    import numpy as np, soundfile as sf
    if _kp is None:
        _kp = KPipeline(lang_code=os.environ.get("MS_KOKORO_LANG", "a"), repo_id="hexgrad/Kokoro-82M")
    parts = [a.numpy() if hasattr(a, "numpy") else a for _, _, a in _kp(text, voice=KOKORO_VOICE, speed=1.0)]
    if not parts:
        raise RuntimeError("kokoro returned no audio")
    sf.write(wav, np.concatenate(parts), 24000)


def _edge(text, wav):
    import edge_tts
    mp3 = str(wav) + ".mp3"
    last = None
    for v in EDGE_VOICES:
        try:
            asyncio.run(edge_tts.Communicate(text, v, rate="+4%").save(mp3))
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ar", "24000", "-ac", "1", wav], quiet=True)
            return
        except Exception as e:
            last = e
    raise RuntimeError(f"edge-tts failed: {last}")


def synth(text, wav, engine="kokoro"):
    """Returns the engine actually used. Falls back kokoro -> edge-tts -> silence (never stops the video)."""
    order = {"kokoro": [("kokoro", _kokoro), ("edge-tts", _edge)], "edge-tts": [("edge-tts", _edge), ("kokoro", _kokoro)]}.get(engine, [])
    for name, fn in order:
        try:
            fn(text, str(wav))
            return name
        except Exception as e:
            log(f"tts {name} failed:", str(e)[:200])
    silence(str(wav), max(1.5, len(text.split()) / 2.6))
    return "none"


def voice_scenes(plan, work, engine="kokoro"):
    used = set()
    if engine == "none":
        tool("kokoro", "skipped", "voice=none")
        return None
    for i, s in enumerate(plan["scenes"]):
        wav = pathlib.Path(work) / f"vo_{i:02d}.wav"
        used.add(synth(s["narration"], wav, engine))
        s["_vo"] = str(wav)
    for name in ("kokoro", "edge-tts"):
        tool(name, "used" if name in used else "not used")
    return used
