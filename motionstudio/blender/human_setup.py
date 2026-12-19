#!/usr/bin/env python3
"""Fetch the free data the opt-in realistic-human shot needs (nothing is vendored in this repo).

  * MakeHuman base mesh / targets / default skeleton + weights  CC0 1.0   (via setup_tools.py, pinned commit)
  * MakeHuman system assets pack (skins, eyes, brows, lashes, hair, clothes)  CC0 1.0
        https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html
        only the folders the brief names are extracted; each .mhclo/.mhmat must state CC0 or it is refused
  * CMU Graphics Lab Motion Capture Database, BVH conversion by B. Hahne (pinned GitHub mirror)
        "free for use in research and commercial projects worldwide" (mocap.cs.cmu.edu); B. Hahne adds no restrictions
  * Poly Haven HDRI + floor texture  CC0 1.0  https://polyhaven.com/license

    python human_setup.py brief.json   -> prints JSON {"makehuman", "system", "bvh", "hdri", "floor", "licences"}
Files are cached in $MS_CACHE (default ~/.cache/motionstudio). $MS_MH_ZIP may point at an already downloaded pack.
"""
import json, os, sys, urllib.request, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import setup_tools  # noqa: E402

MH_PACK = ["https://files.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip",
           "https://files2.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip"]
CMU = "https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/09a07f54f3bbb58797325f009282d0b2048a2871/"
PH = "https://dl.polyhaven.org/file/ph-assets/"
CMU_CREDIT = ("The data used in this project was obtained from mocap.cs.cmu.edu. "
              "The database was created with funding from NSF EIA-0196217. BVH conversion by B. Hahne (cgspeed).")


def _get(urls, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    last = None
    for u in ([urls] if isinstance(urls, str) else urls):
        try:
            return setup_tools.get(u, path)
        except Exception as e:  # try the next mirror
            last = e
    raise RuntimeError(f"download failed: {last}")


def main(brief_path):
    b = json.load(open(brief_path))
    h = b.get("human", {})
    cache = os.environ.get("MS_CACHE") or os.path.expanduser("~/.cache/motionstudio")
    out = {"licences": {}}
    mh = json.loads(json.dumps(setup_tools.main(["--character"])))  # prints its own JSON line too
    out["makehuman"] = mh["makehuman"]
    # extra CC0 macro targets for character variety (age / build / ethnicity), fetched only when the brief asks
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import human_variety
    for t in human_variety.macro_targets(h):
        p = os.path.join(mh["makehuman"], t[0])
        if not os.path.exists(p):
            setup_tools.get(setup_tools.MH + "targets/macrodetails/" + t[0], p)
            setup_tools.check_cc0(p)
    out["licences"]["MakeHuman base mesh, targets, default skeleton + weights"] = "CC0 1.0"

    sysd = os.path.join(cache, "mh_system")
    want = [f"skins/{h.get('skin') or human_variety.default_skin(h)}/", *([f"hair/{h.get('hair', 'short02')}/"] if h.get("hair", "short02") else []),
            f"eyebrows/{h.get('eyebrows', 'eyebrow001')}/", f"eyelashes/{h.get('eyelashes', 'eyelashes01')}/",
            "eyes/high-poly/", "eyes/materials/"] + [f"clothes/{c if isinstance(c, str) else (c.get('item') or c.get('name'))}/" for c in h.get("clothes", ["male_casualsuit06", "shoes05"])]
    missing = [w for w in want if not os.path.isdir(os.path.join(sysd, w))]
    if missing:
        z = os.environ.get("MS_MH_ZIP") or os.path.join(cache, "makehuman_system_assets_cc0.zip")
        _get(MH_PACK, z)
        with zipfile.ZipFile(z) as zf:
            for n in zf.namelist():
                if any(n.startswith(w) for w in missing) and not n.endswith((".thumb", "/")):
                    zf.extract(n, sysd)
        if not os.environ.get("MS_MH_ZIP") and os.environ.get("MS_KEEP_PACK") != "1":
            os.remove(z)  # 280 MB; only the few folders above are kept
    for w in want:
        d = os.path.join(sysd, w)
        for f in os.listdir(d):
            if f.endswith((".mhclo", ".mhmat")):
                head = open(os.path.join(d, f), "rb").read(4000).decode("utf-8", "replace")
                if "CC0" not in head:
                    raise RuntimeError(f"{w}{f} does not declare CC0; not using it")
        out["licences"][f"MakeHuman system asset {w.rstrip('/')}"] = "CC0 1.0"
    out["system"] = sysd

    clip = b.get("mocap", {}).get("clip", "39_11")
    subj = clip.split("_")[0].zfill(3)
    out["bvh"] = _get(CMU + f"data/{subj}/{clip}.bvh", os.path.join(cache, "cmu", f"{clip}.bvh"))
    out["licences"][f"CMU mocap {clip}.bvh"] = "free for research and commercial use (mocap.cs.cmu.edu); " + CMU_CREDIT

    import human_sets
    st = human_sets.resolve(b.get("set", {}))
    hdri = st.get("hdri", "studio_small_08"); res = human_sets.hdri_res(st)
    out["hdri"] = _get(PH + f"HDRIs/hdr/{res}/{hdri}_{res}.hdr", os.path.join(cache, "polyhaven", f"{hdri}_{res}.hdr"))
    out["licences"][f"Poly Haven HDRI {hdri}"] = "CC0 1.0"
    fl = st.get("floor", "concrete_floor_worn_001")
    out["floor"] = {}
    for m in ("diff", "rough", "nor_gl"):
        out["floor"][m] = _get(PH + f"Textures/jpg/2k/{fl}/{fl}_{m}_2k.jpg", os.path.join(cache, "polyhaven", f"{fl}_{m}_2k.jpg"))
    out["licences"][f"Poly Haven texture {fl}"] = "CC0 1.0"
    print(json.dumps(out))
    return out


if __name__ == "__main__":
    main(sys.argv[1])
