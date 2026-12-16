"""Audio post: auto-editor silence trim, generated music bed, optional Spleeter stem split, final ffmpeg mix."""
import math, os, pathlib, shutil, struct, urllib.request, wave

from util import log, run, duration, have, tool, silence


def trim(wav):
    """Trim long pauses inside one scene's voice clip with auto-editor (keeps 0.12 s margins)."""
    out = str(wav).replace(".wav", ".trim.wav")
    try:
        run(["auto-editor", wav, "--margin", "0.12s", "--edit", "audio:threshold=0.03", "--no-open", "-o", out], timeout=300, quiet=True)
        if duration(out) > 0.3:
            shutil.move(out, wav)
            return "auto-editor"
    except Exception as e:
        log("auto-editor failed, using ffmpeg silenceremove:", str(e)[:200])
    try:
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-af",
             "silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_duration=0.45:stop_threshold=-45dB", out], quiet=True)
        shutil.move(out, wav)
        return "ffmpeg"
    except Exception:
        return "none"


MOODS = {"calm": ([0, 5, 9, 7], 72), "upbeat": ([0, 7, 9, 5], 108), "epic": ([0, 8, 3, 10], 90), "dark": ([0, 8, 5, 7], 80)}


def music_bed(seconds, out, mood="upbeat", rate=44100):
    """A soft generated pad + pulse (pure Python, no samples, no licences). Stable Audio / Magenta are GPU hooks."""
    roots, bpm = MOODS.get(mood, MOODS["upbeat"])
    base = 220.0 * 2 ** (-5 / 12)
    bar = 4 * 60 / bpm
    n = int(seconds * rate)
    frames = bytearray()
    for i in range(n):
        t = i / rate
        chord = roots[int(t / bar) % len(roots)]
        f0 = base * 2 ** (chord / 12)
        pad = sum(math.sin(2 * math.pi * f0 * r * t) for r in (1, 1.26, 1.5, 2)) * 0.06
        beat = (t % (60 / bpm)) / (60 / bpm)
        pulse = math.sin(2 * math.pi * 55 * 2 ** (chord / 12) * t) * math.exp(-beat * 9) * 0.18
        shimmer = math.sin(2 * math.pi * f0 * 4 * t) * 0.012 * (0.5 + 0.5 * math.sin(t * 0.7))
        env = min(1, t / 1.5, (seconds - t) / 2.0)
        v = max(-1, min(1, (pad + pulse + shimmer) * env))
        frames += struct.pack("<h", int(v * 32767))
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(bytes(frames))
    return str(out)


def from_url(url, work, seconds):
    """User-supplied music: download, split with Spleeter (accompaniment stem) when available, else use as is."""
    src = pathlib.Path(work) / "user_audio"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        src.write_bytes(r.read())
    wav = pathlib.Path(work) / "user_audio.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-t", str(seconds + 2), "-ar", "44100", "-ac", "2", wav], quiet=True)
    spleeter = os.environ.get("SPLEETER_BIN") or shutil.which("spleeter")
    if spleeter:
        try:
            run([spleeter, "separate", "-p", "spleeter:2stems", "-o", str(work), str(wav)], timeout=900)
            acc = pathlib.Path(work) / "user_audio" / "accompaniment.wav"
            if acc.exists():
                tool("spleeter", "used", "vocals removed from audio_url")
                return str(acc)
        except Exception as e:
            log("spleeter failed:", str(e)[:300])
    tool("spleeter", "skipped" if not spleeter else "failed", "using the audio as the music bed")
    return str(wav)


def concat_voice(plan, work):
    """Pad each scene's VO to the scene length and join into one track."""
    parts = []
    for i, s in enumerate(plan["scenes"]):
        p = pathlib.Path(work) / f"vo_pad_{i:02d}.wav"
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", s["_vo"], "-af", f"adelay=150|150,apad", "-t", f"{s['duration']:.3f}",
             "-ar", "24000", "-ac", "1", p], quiet=True)
        parts.append(p)
    lst = pathlib.Path(work) / "vo.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    out = pathlib.Path(work) / "voice.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out], quiet=True)
    return str(out)


def mix(video, voice, music, ass, out, fonts_dir=None):
    """Final mux: video + voice + ducked music (sidechain) + burned captions, H.264/AAC, faststart."""
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", video]
    filt, maps, idx = [], [], 1
    vchain = "[0:v]"
    if ass:
        esc = str(ass).replace(":", r"\:").replace("'", r"\'")
        fd = f":fontsdir='{fonts_dir}'" if fonts_dir else ""
        filt.append(f"[0:v]subtitles='{esc}'{fd}[v]")
        vchain = "[v]"
    a_voice = a_music = None
    if voice:
        cmd += ["-i", voice]; a_voice = f"[{idx}:a]"; idx += 1
    if music:
        cmd += ["-stream_loop", "-1", "-i", music]; a_music = f"[{idx}:a]"; idx += 1
    if a_voice and a_music:
        filt.append(f"{a_voice}aresample=44100,asplit=2[vo][sc]")
        filt.append(f"{a_music}aresample=44100,volume=0.35[mu]")
        filt.append("[mu][sc]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[duck]")
        filt.append("[vo][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-15:TP=-1.5[a]")
    elif a_voice:
        filt.append(f"{a_voice}aresample=44100,loudnorm=I=-15:TP=-1.5[a]")
    elif a_music:
        filt.append(f"{a_music}aresample=44100,volume=0.6[a]")
    if filt:
        cmd += ["-filter_complex", ";".join(filt)]
    cmd += ["-map", vchain if ass else "0:v"]
    if a_voice or a_music:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-shortest", out]
    run(cmd, timeout=1800)
    return out
