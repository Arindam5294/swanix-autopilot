"""Tempo and beat grid for cutting on the music.

Spectral-flux onset curve (three bands), autocorrelation tempo search over common subdivisions and a
circular-histogram pulse phase, adapted from Cinetic Studio's scripts/rhythm.py
(MIT, (c) 2026 Leonxlnx, https://github.com/Leonxlnx/cinetic). Needs only numpy + the ffmpeg CLI."""
import subprocess

import numpy as np

RATE, HOP = 16000, 64
HZ = RATE / HOP  # 250 flux frames per second


def decode(path, seconds=None, rate=RATE):
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path)]
    if seconds:
        cmd += ["-t", str(seconds)]
    raw = subprocess.run(cmd + ["-vn", "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<f4").astype(np.float32)


def flux(x):
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, (256, 256)), 512)[::HOP]
    win = np.hanning(512).astype("f")
    out, prev = [], np.zeros((2, 257), np.float32)
    for i in range(0, len(frames), 1024):
        seg = frames[i:i + 1024]
        mag = np.abs(np.fft.rfft(seg * win, axis=1))
        lg = np.log1p(2 * mag)
        fl = np.maximum(lg - np.concatenate([prev, lg])[:-2], 0)
        prev = lg[-2:]
        out.append(np.stack([fl[:, 1:6].sum(1), fl[:, 6:54].sum(1), fl[:, 54:].sum(1)]))
    low, mid, high = np.concatenate(out, axis=1)
    norm = lambda a: np.minimum(2, a / max(1e-10, np.percentile(a, 98.5)))
    onset = 0.44 * norm(low) + 0.36 * norm(mid) + 0.20 * norm(high)
    return np.r_[0.0, onset[:-1]]


def tempo(fl):
    x = fl - np.mean(fl)
    n = 2 ** (len(x) * 2 - 1).bit_length()
    r = np.fft.irfft(np.abs(np.fft.rfft(x, n)) ** 2, n)[:len(x)]
    bpms = np.arange(70.0, 180.0, 0.05)
    score = np.zeros(len(bpms))
    for k in range(1, 17):
        lag = k * (60 * HZ) / bpms
        score += ((1.5 if k in (1, 2, 4, 8) else 0.75) / (1 + 0.055 * k)) * np.interp(lag, np.arange(len(r)), r, right=0)
    return float(bpms[int(np.argmax(score))])


def phase(fl, bpm):
    period = 60 / bpm
    ph = np.rint((np.arange(len(fl)) / (HZ * period)) * 1024).astype("int64") % 1024
    hist = np.bincount(ph, weights=fl, minlength=1024)
    dist = np.minimum(np.arange(1024), 1024 - np.arange(1024)) * period / 1024
    smooth = np.fft.irfft(np.fft.rfft(hist) * np.fft.rfft(np.exp(-0.5 * (dist / 0.011) ** 2)))
    return period * int(smooth.argmax()) / 1024


def analyze(path, seconds=None):
    """-> {'bpm', 'zero' (first beat, s), 'beats': [s, ...]}; raises on silence / too short."""
    x = decode(path, seconds)
    if len(x) < RATE * 3 or float(np.max(np.abs(x))) < 1e-4:
        raise ValueError("music too short or silent for beat tracking")
    fl = flux(x)
    bpm = tempo(fl)
    zero = phase(fl, bpm)
    step = 60 / bpm
    dur = len(x) / RATE
    beats = [round(zero + k * step, 4) for k in range(int((dur - zero) / step) + 1)]
    return {"bpm": round(bpm, 2), "zero": round(zero, 4), "beats": beats}


def snap(t, beats, window=0.22):
    """Move a cut to the nearest beat if one is within `window` seconds."""
    if not beats:
        return t
    b = min(beats, key=lambda x: abs(x - t))
    return b if abs(b - t) <= window else t
