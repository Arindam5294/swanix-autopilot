"""Finishing: render call, music edit (start on a strong section, muffle it through the wall in interior
shots, duck under the voice), final mux + loudness, optional upscale / frame interpolation hooks."""
import json, os, pathlib, shutil, subprocess

import numpy as np

from . import beats as beatlib

SR = 44100


def ff(*args, timeout=1800):
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError("ffmpeg: " + r.stderr[-800:])


def pcm(path, sr=SR, ch=2):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-ac", str(ch), "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<f4").reshape(-1, ch).astype(np.float32)


def write_wav(path, x, sr=SR):
    x = np.clip(x, -1, 1)
    p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(sr), "-ac", str(x.shape[1]), "-i", "-", str(path)],
                       input=x.astype("<f4").tobytes(), capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr.decode()[-500:])


def pick_section(path, need):
    """Start offset (s) where the track is at full energy for `need` seconds, landed on a beat."""
    x = pcm(path, 8000, 1)[:, 0]
    if len(x) < 8000 * 4:
        return 0.0, None
    win = 8000
    e = np.sqrt(np.convolve(x ** 2, np.ones(win) / win, "valid")[::800] + 1e-12)  # 0.1 s steps
    span = max(1, int(min(need, len(x) / 8000 - 1) * 10))
    sm = np.convolve(e, np.ones(span) / span, "valid")
    ok = np.where(sm >= 0.85 * sm.max())[0]
    off = float(ok[0] / 10) if len(ok) else 0.0
    try:
        info = beatlib.analyze(path, seconds=150)
        off = beatlib.snap(off, info["beats"], 1.0)
        rel = [round(b - off, 4) for b in info["beats"] if b >= off]
        return max(0.0, off), {"bpm": info["bpm"], "beats": rel, "zero": rel[0] if rel else 0.0}
    except Exception:
        return off, None


def music_edit(path, offset, total, shots, out, room_sets=("room",)):
    """Full mix in exterior/party shots, low-passed + quieter in interior shots (heard through the wall)."""
    x = pcm(path)
    a, n = int(offset * SR), int(total * SR)
    x = x[a:a + n]
    if len(x) < n:  # loop if the film is longer than the rest of the track
        reps = int(np.ceil(n / max(1, len(x))))
        x = np.tile(x, (reps, 1))[:n]
    tmp_in, tmp_lp = pathlib.Path(out).with_suffix(".in.wav"), pathlib.Path(out).with_suffix(".lp.wav")
    write_wav(tmp_in, x)
    ff("-i", tmp_in, "-af", "lowpass=f=520,lowpass=f=520,volume=0.55", tmp_lp)
    lp = pcm(tmp_lp)[:n]
    if len(lp) < n:
        lp = np.pad(lp, ((0, n - len(lp)), (0, 0)))
    env = np.zeros(n, np.float32)  # 1 = muffled
    for s in shots:
        if s["set"] in room_sets:
            env[int(s["start"] * SR):int((s["start"] + s["dur"]) * SR)] = 1
    k = int(0.12 * SR)
    env = np.convolve(env, np.ones(k) / k, "same")
    mix = x * (1 - env)[:, None] + lp * env[:, None]
    fade_in, fade_out = int(0.25 * SR), int(1.4 * SR)
    mix[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    mix[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None] ** 1.5
    write_wav(out, mix)
    for p in (tmp_in, tmp_lp):
        p.unlink(missing_ok=True)
    return str(out)


def mux(video, voice, music, out):
    cmd = ["-i", video]
    filt, idx, av, am = [], 1, None, None
    if voice:
        cmd += ["-i", voice]; av = f"[{idx}:a]"; idx += 1
    if music:
        cmd += ["-i", music]; am = f"[{idx}:a]"; idx += 1
    if av and am:
        filt = [f"{av}aresample={SR},aformat=channel_layouts=stereo,asplit=2[vo][sc]", f"{am}aresample={SR},volume=0.5[mu]",
                "[mu][sc]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[duck]",
                "[vo][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]"]
    elif av:
        filt = [f"{av}aresample={SR},aformat=channel_layouts=stereo,loudnorm=I=-14:TP=-1.5[a]"]
    elif am:
        filt = [f"{am}aresample={SR},loudnorm=I=-15:TP=-1.5[a]"]
    if filt:
        cmd += ["-filter_complex", ";".join(filt), "-map", "0:v", "-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-map", "0:v"]
    cmd += ["-c:v", "copy", "-movflags", "+faststart", "-shortest", out]
    ff(*cmd)
    return out


def upscale_cpu(src, out, w, h):
    """Lanczos upscale (used when the film was rendered at a lower internal resolution)."""
    ff("-i", src, "-vf", f"scale={w}:{h}:flags=lanczos+accurate_rnd,unsharp=5:5:0.35", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", out)
    return out


def interpolate_cpu(src, out, fps=60):
    """ffmpeg motion-compensated interpolation (slow on CPU; opt-in only)."""
    ff("-i", src, "-vf", f"minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", out, timeout=7200)
    return out


def render(film, web, out, work, concurrency=None, log=print):
    """Remotion render of the Cinema composition. Proxy variables are stripped for the headless browser
    (Chrome cannot authenticate to a proxy with credentials and hangs on launch)."""
    props = pathlib.Path(work) / "cinema_props.json"
    props.write_text(json.dumps({"film": film}))
    conc = str(concurrency or max(1, (os.cpu_count() or 2)))
    env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
    cmd = ["npx", "remotion", "render", "src/index.jsx", "Cinema", str(out), f"--props={props}", "--gl=swangle",
           f"--concurrency={conc}", "--codec=h264", "--crf=16", "--x264-preset=medium", "--pixel-format=yuv420p", "--log=warn", "--timeout=240000"]
    if film.get("frames"):
        cmd.append(f"--frames={film['frames']}")
    log("$ " + " ".join(cmd)[:300])
    # stream progress (Remotion prints "Rendered n/N" with --log=info), keep the tail for errors
    cmd[cmd.index("--log=warn")] = "--log=info"
    p = subprocess.Popen(cmd, cwd=web, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    tail, last = [], -1
    for line in p.stdout:
        line = line.rstrip()
        tail = (tail + [line])[-60:]
        if "Rendered" in line or "Encoded" in line:
            try:
                n, tot = [int(x) for x in line.split("Rendered")[-1].split(",")[0].strip().split("/")[:2]]
                pct = int(100 * n / max(1, tot))
                if pct // 10 != last // 10:
                    last = pct
                    log(f"render {n}/{tot} frames")
            except Exception:
                pass
        elif any(k in line.lower() for k in ("error", "warn")):
            log(line[:300])
    p.wait(timeout=5 * 3600)
    if p.returncode:
        raise RuntimeError("remotion render failed: " + "\n".join(tail)[-2500:])
    return str(out)
