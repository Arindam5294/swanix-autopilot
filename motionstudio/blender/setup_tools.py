#!/usr/bin/env python3
"""Fetch the Blender engine's free third-party data at run time (nothing GPL/AGPL is vendored in this repo).

  * Camera Shakify shake captures - shake_data.py, CC0 1.0 (the add-on code is GPL-3.0 and is NOT used)
  * MakeHuman CC0 1.0 assets - base mesh, macro targets, default skeleton + weights
    (MakeHuman/MPFB code is AGPL and is NOT used; only bundled CC0 assets, no community assets)
  * checks for PyMeshFix / PyMeshLab / SciPy (GPL-3.0 / GPL-3.0 / BSD), pip-installed by the workflow

Pinned to commits so renders are reproducible. Files are cached in $MS_CACHE (default ~/.cache/motionstudio).

    python setup_tools.py [--character] [--fracture]  -> prints JSON {"shakify": path, "makehuman": dir, ...}
"""
import json, os, sys, urllib.request

SHAKIFY = ("https://raw.githubusercontent.com/EatTheFuture/camera_shakify/"
           "a59d9f91dd899dd5e8539dec1e7d5d2c69516920/shake_data.py")
MH = "https://raw.githubusercontent.com/makehumancommunity/makehuman/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/data/"
MH_FILES = ["3dobjs/base.obj", "rigs/default.mhskel", "rigs/default_weights.mhw"]
MH_TARGETS = [f"targets/macrodetails/caucasian-{g}-young.target" for g in ("male", "female")] + [
    f"targets/macrodetails/universal-{g}-young-{m}-{w}.target" for g in ("male", "female")
    for m, w in (("maxmuscle", "minweight"), ("maxmuscle", "maxweight"), ("averagemuscle", "minweight"), ("averagemuscle", "averageweight"))]


def get(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "motionstudio"})
    with urllib.request.urlopen(req, timeout=120) as r, open(path + ".part", "wb") as f:
        f.write(r.read())
    os.replace(path + ".part", path)
    return path


def check_cc0(path):
    """MakeHuman marks each CC0 asset in its header/licence field; refuse anything that is not."""
    if path.endswith((".mhskel", ".mhw")):
        head = str(json.load(open(path)).get("license", ""))
    else:
        head = open(path, "rb").read(4000).decode("utf-8", "replace")
    if "CC0" not in head:
        raise RuntimeError(f"{os.path.basename(path)} does not declare CC0; not using it")


def main(argv):
    cache = os.environ.get("MS_CACHE") or os.path.expanduser("~/.cache/motionstudio")
    out = {"licences": {}}
    try:
        out["shakify"] = get(SHAKIFY, os.path.join(cache, "camera_shakify", "shake_data.py"))
        out["licences"]["camera_shakify shake data"] = "CC0 1.0 (code GPL-3.0, not used)"
    except Exception as e:
        out["shakify_error"] = str(e)[:200]
    if "--character" in argv:
        d = os.path.join(cache, "makehuman")
        for f in MH_FILES + MH_TARGETS:
            p = get(MH + f, os.path.join(d, os.path.basename(f)))
            check_cc0(p)
        out["makehuman"] = d
        out["licences"]["MakeHuman assets"] = "CC0 1.0 (code AGPL, not used)"
    if "--fracture" in argv:
        mods = {}
        for m in ("scipy", "pymeshfix", "pymeshlab"):
            try:
                __import__(m); mods[m] = "ok"
            except Exception as e:
                mods[m] = f"missing ({e.__class__.__name__})"
        out["fracture_libs"] = mods
    print(json.dumps(out))
    return out


if __name__ == "__main__":
    main(sys.argv[1:])
