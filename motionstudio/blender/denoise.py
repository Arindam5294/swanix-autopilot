#!/usr/bin/env python3
"""Denoise rendered frames with Intel Open Image Denoise (Apache-2.0) when the Blender build has none.

scene.py saves alb_####.png (albedo) and nrm_####.png (normal, remapped to 0..1) next to f_####.png.
This runs the oidnDenoise CLI (path in $MS_OIDN or on PATH) with albedo + normal per frame, in place.
Frames without aux files, or no oidnDenoise at all, are left untouched (fx_run.py then uses ffmpeg hqdn3d).

    python denoise.py frames_dir/
"""
import os, shutil, struct, subprocess, sys

import numpy as np
from PIL import Image


def to_pfm(arr, path):
    h, w, _ = arr.shape
    with open(path, "wb") as f:
        f.write(b"PF\n%d %d\n-1.0\n" % (w, h))
        f.write(np.ascontiguousarray(arr[::-1], dtype="<f4").tobytes())


def from_pfm(path):
    with open(path, "rb") as f:
        assert f.readline().strip() == b"PF"
        w, h = map(int, f.readline().split()); scale = float(f.readline())
        data = np.frombuffer(f.read(), dtype="<f4" if scale < 0 else ">f4").reshape(h, w, 3)
    return data[::-1]


def load(path):
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float32) / 255.0


def main(d):
    exe = os.environ.get("MS_OIDN") or shutil.which("oidnDenoise")
    if not exe or not os.path.exists(exe):
        print("DENOISE skipped: oidnDenoise not found"); return 0
    aux = os.path.join(d, "aux")
    frames = sorted(f for f in os.listdir(d) if f.startswith("f_") and f.endswith(".png"))
    n = 0
    tmp = os.path.join(d, "_pfm"); os.makedirs(tmp, exist_ok=True)
    for f in frames:
        num = f[2:-4]
        a, nm = os.path.join(aux, f"alb_{num}.png"), os.path.join(aux, f"nrm_{num}.png")
        if not (os.path.exists(a) and os.path.exists(nm)):
            continue
        c = load(os.path.join(d, f))
        to_pfm(c, f"{tmp}/c.pfm"); to_pfm(load(a), f"{tmp}/a.pfm"); to_pfm(load(nm) * 2 - 1, f"{tmp}/n.pfm")
        p = subprocess.run([exe, "--ldr", f"{tmp}/c.pfm", "--alb", f"{tmp}/a.pfm", "--nrm", f"{tmp}/n.pfm", "-q", "high", "-o", f"{tmp}/o.pfm"],
                           capture_output=True, text=True)
        if p.returncode:
            print("DENOISE failed on", f, p.stderr[-300:]); continue
        o = np.clip(from_pfm(f"{tmp}/o.pfm"), 0, 1)
        Image.fromarray((o * 255 + 0.5).astype(np.uint8)).save(os.path.join(d, f))
        n += 1
    shutil.rmtree(tmp, ignore_errors=True)
    print("DENOISE", n, "frames with OIDN")
    return n


if __name__ == "__main__":
    main(sys.argv[1])
