"""Realistic MakeHuman human + CMU mocap retarget for the Blender engine (runs inside Blender).

Opt-in only (used by human_shot.py / the "Motion Human" workflow); the stylised hero in character.py is unchanged.

Assets (fetched at run time by human_setup.py, never vendored):
  * MakeHuman base mesh, macro targets, default skeleton + weights          CC0 1.0
  * MakeHuman system assets: skin, eyes, eyebrows, eyelashes, hair, clothes CC0 1.0
  * CMU Graphics Lab Motion Capture Database, BVH conversion by B. Hahne    free for research and commercial use
No MakeHuman/MPFB code (AGPL) is copied or imported: the .obj/.mhclo/.mhw/.mhskel/.target readers below are our own.

    rig, meshes = build(spec, assets)
    retarget(rig, bvh_path, start_s, seconds, fps)   -> per-frame root positions
"""
import json, math, os

import bpy
import bmesh
from mathutils import Matrix, Quaternion, Vector

S = 0.1  # MakeHuman units are decimetres


# ---------------------------------------------------------------- readers (MakeHuman file formats, CC0 data)
def read_obj(path, group=None):
    """-> verts, faces [[vi..]], face_uvs [[(u,v)..]]; group=None keeps every face."""
    V, VT, F, FT = [], [], [], []
    g = None
    for line in open(path, encoding="utf-8", errors="replace"):
        if line.startswith("v "):
            V.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("vt "):
            VT.append([float(x) for x in line.split()[1:3]])
        elif line.startswith("g "):
            g = line.split()[1] if len(line.split()) > 1 else None
        elif line.startswith("f ") and (group is None or g == group):
            vi, ti = [], []
            for t in line.split()[1:]:
                p = t.split("/")
                vi.append(int(p[0]) - 1)
                ti.append(int(p[1]) - 1 if len(p) > 1 and p[1] else -1)
            F.append(vi); FT.append(ti)
    uvs = [[tuple(VT[t]) if t >= 0 and VT else (0.0, 0.0) for t in ft] for ft in FT]
    return V, F, uvs


def add_target(V, path, w):
    if not w or not os.path.exists(path):
        return
    for line in open(path):
        if line[:1].isdigit():
            p = line.split(); i = int(p[0])
            V[i][0] += w * float(p[1]); V[i][1] += w * float(p[2]); V[i][2] += w * float(p[3])


def read_mhclo(path):
    """MakeHuman proxy/clothes fitting file -> dict(obj, material, refs, scales, delete)."""
    d = {"refs": [], "scales": {}, "delete": set(), "material": None, "obj": None, "z_depth": 50}
    mode = None
    for raw in open(path, encoding="utf-8", errors="replace"):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        p = line.split()
        k = p[0]
        if k == "verts":
            mode = "verts"; continue
        if k == "delete_verts":
            mode = "delete"; continue
        if k in ("x_scale", "y_scale", "z_scale"):
            d["scales"][k[0]] = (int(p[1]), int(p[2]), float(p[3])); mode = None; continue
        if k == "obj_file":
            d["obj"] = p[1]; continue
        if k == "material":
            d["material"] = p[1]; continue
        if k == "z_depth":
            d["z_depth"] = int(p[1]); continue
        if mode == "verts" and p[0].lstrip("-").replace(".", "", 1).isdigit():
            if len(p) >= 9:
                d["refs"].append(([int(x) for x in p[:3]], [float(x) for x in p[3:6]], [float(x) for x in p[6:9]]))
                continue
            if len(p) == 1:
                d["refs"].append(([int(p[0])], [1.0], [0.0, 0.0, 0.0])); continue
        if mode == "delete":
            toks = line.replace("-", " - ").split(); i = 0
            while i < len(toks):
                if i + 2 < len(toks) and toks[i + 1] == "-":
                    d["delete"].update(range(int(toks[i]), int(toks[i + 2]) + 1)); i += 3
                else:
                    d["delete"].add(int(toks[i])); i += 1
            continue
        mode = None if k.isalpha() else mode
    return d


def read_mhmat(path):
    m = {}
    for raw in open(path, encoding="utf-8", errors="replace"):
        line = raw.split("#", 1)[0].strip()
        if line:
            p = line.split(None, 1)
            m[p[0]] = p[1] if len(p) > 1 else ""
    return m


def licence_ok(path):
    """Every MakeHuman file we load must state CC0 in its header (or 'license' field for JSON)."""
    if path.endswith((".mhskel", ".mhw")):
        return "CC0" in str(json.load(open(path)).get("license", ""))
    return "CC0" in open(path, "rb").read(4000).decode("utf-8", "replace")


# ---------------------------------------------------------------- materials
def _img(path, non_color=False):
    im = bpy.data.images.load(path, check_existing=True)
    if non_color:
        im.colorspace_settings.name = "Non-Color"
    return im


def _tex(nt, path, non_color=False, alpha=False):
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = _img(path, non_color)
    t.interpolation = "Cubic" if not non_color else "Linear"
    if alpha:
        t.image.alpha_mode = "STRAIGHT"
    return t


def skin_material(diffuse, tone=(1.0, 1.0, 1.0)):
    """Principled skin: MakeHuman diffuse texture, random-walk subsurface, micro pore bump, sheen-free."""
    m = bpy.data.materials.new("skin"); m.use_nodes = True
    nt = m.node_tree; N, L = nt.nodes, nt.links
    b = N["Principled BSDF"]
    t = _tex(nt, diffuse)
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 1.0
    L.new(t.outputs["Color"], mix.inputs[6]); mix.inputs[7].default_value = (*tone, 1)
    L.new(mix.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.48
    if "Subsurface Weight" in b.inputs:
        b.inputs["Subsurface Weight"].default_value = 0.55
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.18)
        b.inputs["Subsurface Scale"].default_value = 0.012
        b.subsurface_method = "RANDOM_WALK_SKIN" if hasattr(b, "subsurface_method") else None
    if "Specular IOR Level" in b.inputs:
        b.inputs["Specular IOR Level"].default_value = 0.42
    # pores / micro detail: tiny noise bump + roughness breakup
    tc = N.new("ShaderNodeTexCoord")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 900.0; nz.inputs["Detail"].default_value = 4.0
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08; bump.inputs["Distance"].default_value = 0.0004
    L.new(nz.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs[0], b.inputs["Normal"])
    rr = N.new("ShaderNodeMapRange"); rr.inputs["To Min"].default_value = 0.40; rr.inputs["To Max"].default_value = 0.56
    nz2 = N.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 60.0
    L.new(tc.outputs["Object"], nz2.inputs["Vector"]); L.new(nz2.outputs["Fac"], rr.inputs["Value"]); L.new(rr.outputs[0], b.inputs["Roughness"])
    return m


def cloth_material(name, mat, folder, rough=0.8, sheen=0.3):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N, L = nt.nodes, nt.links; b = N["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    if "Sheen Weight" in b.inputs:
        b.inputs["Sheen Weight"].default_value = sheen
    if "Specular IOR Level" in b.inputs:
        b.inputs["Specular IOR Level"].default_value = 0.3
    dif = mat.get("diffuseTexture")
    col = None
    if dif and os.path.exists(os.path.join(folder, os.path.basename(dif))):
        t = _tex(nt, os.path.join(folder, os.path.basename(dif))); col = t.outputs["Color"]
    ao = mat.get("aomapTexture")
    if col is not None and ao and os.path.exists(os.path.join(folder, os.path.basename(ao))):
        a = _tex(nt, os.path.join(folder, os.path.basename(ao)), non_color=True)
        mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 0.8
        L.new(col, mix.inputs[6]); L.new(a.outputs["Color"], mix.inputs[7]); col = mix.outputs[2]
    if col is not None:
        L.new(col, b.inputs["Base Color"])
    nm = mat.get("normalmapTexture")
    if nm and os.path.exists(os.path.join(folder, os.path.basename(nm))):
        n = _tex(nt, os.path.join(folder, os.path.basename(nm)), non_color=True)
        nmap = N.new("ShaderNodeNormalMap"); nmap.inputs["Strength"].default_value = 0.8
        L.new(n.outputs["Color"], nmap.inputs["Color"]); L.new(nmap.outputs[0], b.inputs["Normal"])
    return m


# ---------------------------------------------------------------- outfit colour override
def garment(c):
    """A clothes entry is a MakeHuman folder name or {"item": name, "colour_hex": "#rrggbb", "top_hex": .., "bottom_hex": ..}."""
    if isinstance(c, dict):
        return c.get("item") or c.get("name"), c
    return c, {}


def _lin(hexs):
    h = hexs.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in srgb)


def _tinted(base_mat, name, rgb, mean_lum):
    """Copy of a cloth material whose base colour is the target colour, modulated by the texture's own luminance
    (normalised to its mean over that part) so weave, seams, folds and the AO stay; normal map untouched."""
    m = base_mat.copy(); m.name = name
    nt = m.node_tree; N, L = nt.nodes, nt.links; b = N["Principled BSDF"]
    src = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].links else None
    if src is None:
        b.inputs["Base Color"].default_value = (*rgb, 1); return m
    # if AO was multiplied in, read luminance after it (keeps the occlusion in the folds)
    bw = N.new("ShaderNodeRGBToBW"); L.new(src, bw.inputs[0])
    k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = 1.0 / max(mean_lum, 0.03)
    L.new(bw.outputs[0], k.inputs[0])
    soft = N.new("ShaderNodeMapRange"); soft.clamp = True
    soft.inputs["From Min"].default_value = 0.0; soft.inputs["From Max"].default_value = 1.8
    soft.inputs["To Min"].default_value = 0.28; soft.inputs["To Max"].default_value = 1.45
    L.new(k.outputs[0], soft.inputs["Value"])
    mul = N.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 1.0
    mul.inputs[6].default_value = (*rgb, 1)
    comb = N.new("ShaderNodeCombineColor")
    for i in range(3):
        L.new(soft.outputs[0], comb.inputs[i])
    L.new(comb.outputs[0], mul.inputs[7])
    L.new(mul.outputs[2], b.inputs["Base Color"])
    return m


def _mean_lum(img, uvs):
    """Mean linear luminance of the texture sampled at the given UVs (nearest pixel)."""
    import numpy as np
    if img is None or not uvs:
        return 0.3
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32); img.pixels.foreach_get(px); px = px.reshape(h, w, 4)
    uv = np.array(uvs, dtype=np.float32) % 1.0
    xs = np.clip((uv[:, 0] * w).astype(int), 0, w - 1); ys = np.clip((uv[:, 1] * h).astype(int), 0, h - 1)
    c = px[ys, xs, :3]
    return float(np.mean(c @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)))


def recolour(ob, opts, height):
    """Garment colour override. colour_hex tints the whole garment; top_hex / bottom_hex tint its upper or lower pieces
    (MakeHuman suits are ONE mesh: shirt/jacket + trousers/skirt as separate connected pieces; a piece whose mean height
    is above 0.5 x body height is 'top'). Returns {"top": n_faces, "bottom": n_faces} recoloured."""
    top_hex = opts.get("top_hex") or opts.get("colour_hex"); bot_hex = opts.get("bottom_hex") or opts.get("colour_hex")
    if not (top_hex or bot_hex) or not ob.data.materials:
        return {}
    me = ob.data; base = me.materials[0]
    # connected pieces (union-find over shared vertices)
    par = list(range(len(me.vertices)))

    def f(i):
        while par[i] != i:
            par[i] = par[par[i]]; i = par[i]
        return i
    for p in me.polygons:
        vs = list(p.vertices)
        for v in vs[1:]:
            a, c = f(vs[0]), f(v)
            if a != c:
                par[a] = c
    zsum, n = {}, {}
    for v in me.vertices:
        r = f(v.index); zsum[r] = zsum.get(r, 0.0) + v.co.z; n[r] = n.get(r, 0) + 1
    part = {r: ("top" if zsum[r] / n[r] > 0.5 * height else "bottom") for r in zsum}
    img = None
    b = base.node_tree.nodes.get("Principled BSDF")
    for nd in base.node_tree.nodes:
        if nd.type == "TEX_IMAGE" and nd.image and nd.image.colorspace_settings.name != "Non-Color":
            img = nd.image; break
    uvl = me.uv_layers.active
    uvs = {"top": [], "bottom": []}
    for p in me.polygons:
        k = part[f(p.vertices[0])]
        if uvl:
            uvs[k].extend(tuple(uvl.data[li].uv) for li in p.loop_indices)
    out = {}
    slot = {}
    for k, hx in (("top", top_hex), ("bottom", bot_hex)):
        if hx and uvs[k] is not None:
            me.materials.append(_tinted(base, f"{base.name}_{k}", _lin(hx), _mean_lum(img, uvs[k]) if img else 0.3))
            slot[k] = len(me.materials) - 1
    for p in me.polygons:
        k = part[f(p.vertices[0])]
        if k in slot:
            p.material_index = slot[k]; out[k] = out.get(k, 0) + 1
    return out


def alpha_material(name, tex_path, base=None, rough=0.45, coat=0.0, aniso=0.0, darken=1.0):
    """Cards (hair, eyebrows, lashes): texture colour + its alpha; Cycles traces the transparency."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N, L = nt.nodes, nt.links; b = N["Principled BSDF"]
    t = _tex(nt, tex_path, alpha=True)
    if base is not None:
        b.inputs["Base Color"].default_value = (*base, 1)
        mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 1.0
        L.new(t.outputs["Color"], mix.inputs[6]); mix.inputs[7].default_value = (*base, 1); L.new(mix.outputs[2], b.inputs["Base Color"])
    else:
        mul = N.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 1.0
        L.new(t.outputs["Color"], mul.inputs[6]); mul.inputs[7].default_value = (darken, darken, darken, 1)
        L.new(mul.outputs[2], b.inputs["Base Color"])
    L.new(t.outputs["Alpha"], b.inputs["Alpha"])
    b.inputs["Roughness"].default_value = rough
    if aniso and "Anisotropic" in b.inputs:
        b.inputs["Anisotropic"].default_value = aniso
    if coat and "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = coat
    m.blend_method = "HASHED" if hasattr(m, "blend_method") else None
    return m


def eye_material(tex_path):
    m = bpy.data.materials.new("eyes"); m.use_nodes = True
    nt = m.node_tree; N, L = nt.nodes, nt.links; b = N["Principled BSDF"]
    t = _tex(nt, tex_path); L.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.35
    if "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = 1.0; b.inputs["Coat Roughness"].default_value = 0.02
    if "Subsurface Weight" in b.inputs:
        b.inputs["Subsurface Weight"].default_value = 0.15; b.inputs["Subsurface Scale"].default_value = 0.003
    return m


# ---------------------------------------------------------------- build
def _mesh(name, verts, faces, uvs, mat=None, smooth=True):
    me = bpy.data.meshes.new(name + "_mesh")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if uvs:
        uvl = me.uv_layers.new(name="UVMap")
        k = 0
        for poly, fuv in zip(me.polygons, uvs):
            for li, uv in zip(poly.loop_indices, fuv):
                uvl.data[li].uv = uv
            k += 1
    me.update()
    for p in me.polygons:
        p.use_smooth = smooth
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    if mat:
        me.materials.append(mat)
    return ob


def _weights_groups(ob, vweights):
    """vweights: list per vertex of {bone: w}."""
    groups = {}
    for vi, wd in enumerate(vweights):
        for bn, w in wd.items():
            if w < 1e-4:
                continue
            if bn not in groups:
                groups[bn] = ob.vertex_groups.new(name=bn)
            groups[bn].add([vi], w, "REPLACE")


# character variety (age / build / ethnicity / default skin): pure-Python helpers shared with human_setup.py
from human_variety import AGES, BUILDS, ETHNIC, macro_targets, default_skin  # noqa: E402,F401


def build(spec, A, name="human"):
    """spec: {"body": "male", "skin": "young_caucasian_male2", "tone": [r,g,b], "hair": "short02", "eyes": "brown",
              "clothes": ["male_casualsuit06", "shoes05"], "muscle": 0.3}
    A: asset paths from human_setup.py {"makehuman": dir, "system": dir}."""
    mh, sysd = A["makehuman"], A["system"]
    REPORT = {"assets": []}
    V, F, FUV = read_obj(os.path.join(mh, "base.obj"), group="body")
    g = "female" if spec.get("body", "male") == "female" else "male"
    tw = macro_targets(spec)
    for t, w in tw:
        add_target(V, os.path.join(mh, t), w)
    REPORT["macro"] = [[t, round(w, 3)] for t, w in tw]
    skel = json.load(open(os.path.join(mh, "default.mhskel")))
    mhw = json.load(open(os.path.join(mh, "default_weights.mhw")))["weights"]
    for p in ("default.mhskel", "default_weights.mhw", "base.obj"):
        assert licence_ok(os.path.join(mh, p)), p + " is not CC0"
    used = sorted({i for f in F for i in f})
    zmin = min(V[i][1] for i in used)
    to_b = lambda v: (v[0] * S, -v[2] * S, (v[1] - zmin) * S)
    VB = [to_b(v) for v in V]
    vw = [dict() for _ in V]
    for bn, lst in mhw.items():
        for i, w in lst:
            vw[i][bn] = vw[i].get(bn, 0.0) + w

    # ---- proxies (fitted on the shaped base mesh, weights interpolated from the body like MakeHuman does)
    proxies = []
    delete = set()

    def fit(kind, item, mat_fn):
        folder = os.path.join(sysd, kind, item)
        clo = [f for f in os.listdir(folder) if f.endswith(".mhclo")][0]
        cp = os.path.join(folder, clo)
        if not licence_ok(cp):
            raise RuntimeError(f"{kind}/{item} does not declare CC0")
        d = read_mhclo(cp)
        pv, pf, puv = read_obj(os.path.join(folder, d["obj"]))
        sc = {}
        for ax, idx in (("x", 0), ("y", 1), ("z", 2)):
            if ax in d["scales"]:
                a, b, den = d["scales"][ax]; sc[idx] = abs(V[a][idx] - V[b][idx]) / den
            else:
                sc[idx] = 1.0
        out, ow = [], []
        for refs, ws, off in d["refs"]:
            p = [sum(w * V[r][k] for r, w in zip(refs, ws)) + off[k] * sc[k] for k in range(3)]
            out.append(to_b(p))
            wd = {}
            for r, w in zip(refs, ws):
                for bn, x in vw[r].items():
                    wd[bn] = wd.get(bn, 0.0) + w * x
            ow.append(wd)
        n = min(len(out), len(pv))
        pf = [f for f in pf if max(f) < n]
        mat = read_mhmat(os.path.join(folder, d["material"])) if d["material"] and os.path.exists(os.path.join(folder, d["material"])) else {}
        ob = _mesh(f"{name}_{item}", out[:n], pf, puv[:len(pf)], mat_fn(folder, mat))
        _weights_groups(ob, ow[:n])
        delete.update(d["delete"])
        REPORT["assets"].append(f"{kind}/{item} (MakeHuman system assets, CC0 1.0)")
        proxies.append(ob)
        return ob

    height = max(v[2] for v in VB)
    for entry in spec.get("clothes", []):
        item, gopts = garment(entry)
        kind = "clothes"
        ob = fit(kind, item, lambda folder, mat, item=item: cloth_material(item, mat, folder,
                                                                            rough=0.55 if item.startswith("shoes") else 0.85,
                                                                            sheen=0.0 if item.startswith("shoes") else 0.35))
        rc = recolour(ob, gopts, height)
        if rc:
            REPORT.setdefault("recolour", {})[item] = {"faces": rc, **{k: gopts[k] for k in ("colour_hex", "top_hex", "bottom_hex") if gopts.get(k)}}
        if item.startswith("shoes"):  # hide the feet inside the shoes (no poke-through)
            for i, wd in enumerate(vw):
                fw = sum(w for bn, w in wd.items() if bn.startswith(("foot", "toe")))
                if fw > 0.5:
                    delete.add(i)
    if spec.get("hair"):
        hair_tone = spec.get("hair_tone", 0.55)
        hb = _lin(spec["hair_hex"]) if spec.get("hair_hex") else None
        fit("hair", spec["hair"], lambda folder, mat: alpha_material("hair", os.path.join(folder, os.path.basename(mat.get("diffuseTexture", spec["hair"] + "_diffuse.png"))),
                                                                       base=hb, rough=0.6, aniso=0.3, darken=hair_tone))
    for kind, item in (("eyebrows", spec.get("eyebrows", "eyebrow001")), ("eyelashes", spec.get("eyelashes", "eyelashes01"))):
        if item:
            fit(kind, item, lambda folder, mat: alpha_material(kind, os.path.join(folder, os.path.basename(mat.get("diffuseTexture", item + ".png"))),
                                                               rough=0.6, darken=0.7))
    eye_col = spec.get("eyes", "brown")
    fit("eyes", "high-poly", lambda folder, mat: eye_material(os.path.join(sysd, "eyes", "materials", f"{eye_col}_eye.png")))

    # ---- body
    keepF, keepUV = [], []
    for f, uv in zip(F, FUV):
        if not any(i in delete for i in f):
            keepF.append(f); keepUV.append(uv)
    skin_name = spec.get("skin") or default_skin(spec)
    skin_dir = os.path.join(sysd, "skins", skin_name)
    skin_mat = read_mhmat([os.path.join(skin_dir, f) for f in os.listdir(skin_dir) if f.endswith(".mhmat")][0])
    assert licence_ok([os.path.join(skin_dir, f) for f in os.listdir(skin_dir) if f.endswith(".mhmat")][0])
    REPORT["assets"].append(f"skins/{skin_name} (MakeHuman system assets, CC0 1.0)")
    body = _mesh(name, VB, keepF, keepUV, skin_material(os.path.join(skin_dir, os.path.basename(skin_mat["diffuseTexture"])),
                                                          tuple(spec.get("tone", (1.0, 1.0, 1.0)))))
    _weights_groups(body, vw)
    bm = bmesh.new(); bm.from_mesh(body.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(body.data); bm.free()

    # ---- rig from the CC0 default skeleton
    def joint(nm):
        ids = skel["joints"][nm]
        p = [sum(V[i][k] for i in ids) / len(ids) for k in range(3)]
        return Vector(to_b(p))
    arm = bpy.data.armatures.new(name + "_rig"); rig = bpy.data.objects.new(name + "_rig", arm)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
    for bn, b in skel["bones"].items():
        eb = arm.edit_bones.new(bn)
        eb.head = joint(b["head"]); eb.tail = joint(b["tail"])
        if (eb.tail - eb.head).length < 1e-3:
            eb.tail = eb.head + Vector((0, 0, 0.01))
    for bn, b in skel["bones"].items():
        if b.get("parent"):
            arm.edit_bones[bn].parent = arm.edit_bones[b["parent"]]
    bpy.ops.object.mode_set(mode="OBJECT")
    meshes = [body] + proxies
    for ob in meshes:
        ob.parent = rig
        mod = ob.modifiers.new("rig", "ARMATURE"); mod.object = rig; mod.use_deform_preserve_volume = True
    sub = body.modifiers.new("smooth", "SUBSURF"); sub.levels = 0; sub.render_levels = int(spec.get("subdiv", 1))
    for ob in proxies:
        if "casualsuit" in ob.name or "suit" in ob.name:
            s2 = ob.modifiers.new("smooth", "SUBSURF"); s2.levels = 0; s2.render_levels = 1
    rig["report"] = json.dumps(REPORT)
    return rig, meshes, REPORT


# ---------------------------------------------------------------- CMU BVH -> MakeHuman default rig
def parse_bvh(path):
    toks = open(path).read().split(); i = 0
    J, stack = [], []
    while True:
        t = toks[i]
        if t in ("ROOT", "JOINT"):
            J.append({"name": toks[i + 1], "parent": stack[-1] if stack else -1, "ch": []}); i += 2
        elif t == "End":
            J.append({"name": "_end_" + J[stack[-1]]["name"], "parent": stack[-1], "ch": []}); i += 2
        elif t == "{":
            stack.append(len(J) - 1); i += 1
        elif t == "}":
            stack.pop(); i += 1
        elif t == "OFFSET":
            J[stack[-1]]["off"] = Vector([float(x) for x in toks[i + 1:i + 4]]); i += 4
        elif t == "CHANNELS":
            n = int(toks[i + 1]); J[stack[-1]]["ch"] = toks[i + 2:i + 2 + n]; i += 2 + n
        elif t == "MOTION":
            break
        else:
            i += 1
    nf = int(toks[i + 2]); ft = float(toks[i + 5]); vals = toks[i + 6:]
    nch = sum(len(j["ch"]) for j in J)
    rows = [[float(x) for x in vals[k * nch:(k + 1) * nch]] for k in range(nf)]
    return J, ft, rows


C = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))  # BVH Y-up, faces +Z  ->  Blender Z-up, faces -Y
CT = C.transposed()


def bvh_fk(J, row):
    """world rotations (Blender space, 3x3) and positions (Blender space, BVH units)."""
    R, P = [None] * len(J), [None] * len(J); k = 0
    for j, jt in enumerate(J):
        loc = jt["off"].copy(); r = Matrix.Identity(3)
        for c in jt["ch"]:
            v = row[k] if row is not None else 0.0; k += 1
            if c.endswith("position"):
                if row is not None:
                    loc["XYZ".index(c[0])] = v
            else:
                r = r @ Matrix.Rotation(math.radians(v), 3, c[0])
        if jt["parent"] < 0:
            R[j], P[j] = r, loc
        else:
            p = jt["parent"]; P[j] = P[p] + R[p] @ loc; R[j] = R[p] @ r
    return [C @ r @ CT for r in R], [C @ p for p in P]


# target bone <- (source joint, source child used for the rest direction or None = no swing alignment)
MAP = {"root": ("Hips", None), "spine05": ("LowerBack", None), "spine04": ("LowerBack", None),
       "spine03": ("Spine", None), "spine02": ("Spine", None), "spine01": ("Spine1", None),
       "neck01": ("Neck", None), "neck02": ("Neck1", None), "neck03": ("Neck1", None), "head": ("Head", None)}
for s, side in (("L", "Left"), ("R", "Right")):
    MAP.update({
        f"pelvis.{s}": (f"{s[0]}HipJoint", None),
        f"upperleg01.{s}": (f"{side}UpLeg", f"{side}Leg"), f"lowerleg01.{s}": (f"{side}Leg", f"{side}Foot"),
        f"foot.{s}": (f"{side}Foot", f"{side}ToeBase"),
        f"clavicle.{s}": (f"{side}Shoulder", None), f"shoulder01.{s}": (f"{side}Shoulder", None),
        f"upperarm01.{s}": (f"{side}Arm", f"{side}ForeArm"), f"lowerarm01.{s}": (f"{side}ForeArm", f"{side}Hand"),
    })
# wrist.L/R are deliberately NOT driven by the mocap: CMU hand orientation comes from very few markers and reads as
# bent-back "jazz hands" on a skinned hand. The hand follows the forearm (incl. its twist) in MakeHuman's relaxed rest.
# twist helpers: (upper, helper, lower): half the lower joint's twist moves onto the helper (no candy-wrapping)
TWIST = [(f"{a}.{s}", f"{b}.{s}", f"{c}.{s}") for s in "LR" for a, b, c in
         (("upperarm01", "upperarm02", "lowerarm01"), ("lowerarm01", "lowerarm02", "wrist"),
          ("upperleg01", "upperleg02", "lowerleg01"), ("lowerleg01", "lowerleg02", "foot"))]


SEG_END = {"upperleg01": "lowerleg01", "lowerleg01": "foot", "upperarm01": "lowerarm01", "lowerarm01": "wrist"}


def _swing(a, b):
    return a.normalized().rotation_difference(b.normalized()).to_matrix()


# CMU mocap has no finger channels, so MakeHuman's fingers/thumb would sit in their flat rest pose (open hand, thumb
# splayed). hand_pose="relaxed" gives every frame a natural resting hand: fingers curl progressively (proximal ~20,
# middle ~30, distal ~20 deg; pinky curls a little more than index), the thumb swings in toward the index finger and
# flexes slightly; small deterministic per-character/per-side variation. hand_pose="none" keeps the legacy uniform
# finger_curl (thumb untouched).
RELAXED = {1: 20.0, 2: 30.0, 3: 20.0}
FINGER_GAIN = {2: 0.92, 3: 1.0, 4: 1.08, 5: 1.18}
# MakeHuman's rest hand is fanned out (index/ring/pinky splay away from the middle finger). A relaxed hand rests with the
# fingers nearly together, so the relaxed pose also adducts each finger's base toward the middle finger, in the palm
# plane, by FINGER_CLOSE of its rest splay angle (capped at FINGER_CLOSE_MAX deg; the pinky keeps a little more gap).
FINGER_CLOSE = 0.9
FINGER_CLOSE_MAX = 14.0
FINGER_CLOSE_GAIN = {2: 1.0, 4: 1.0, 5: 0.85}


def _axis_angle_compose(first, then):
    """(axis, angle) of rotating by `first` and then by `then` (both in the same bone-rest space)."""
    q = Matrix.Rotation(then[1], 3, then[0]).to_quaternion() @ Matrix.Rotation(first[1], 3, first[0]).to_quaternion()
    ax, ang = q.to_axis_angle()
    return (Vector(ax), ang)


def hand_curl(bones, Rrest, hand_pose="none", finger_curl=18.0, seed=0, finger_close=None):
    import random
    curl = {}
    for s in "LR":
        if not (f"finger2-1.{s}" in bones and f"finger5-1.{s}" in bones):
            continue
        lat = bones[f"finger2-1.{s}"].head_local - bones[f"finger5-1.{s}"].head_local
        fwd = bones[f"finger3-1.{s}"].tail_local - bones[f"finger3-1.{s}"].head_local
        pn = fwd.cross(lat).normalized()
        if hand_pose != "relaxed":
            if pn.z > 0:
                pn = -pn  # palms face down/in in MakeHuman's rest pose
            for b in bones:
                if b.name.startswith("finger") and b.name.endswith("." + s) and not b.name.startswith("finger1"):
                    d = (b.tail_local - b.head_local).normalized()
                    ax_world = d.cross(pn).normalized()
                    j = int(b.name.split("-")[1][0])
                    curl[b.name] = (Rrest[b.name].inverted() @ ax_world, -math.radians(finger_curl * (0.8 + 0.35 * (j - 1))))
            continue
        # palm side = the side facing the body's midline in the rest pose (hands hang beside the thighs)
        wr = bones[f"wrist.{s}"].head_local
        if pn.dot(Vector((-wr.x, 0.0, 0.0))) < 0:
            pn = -pn
        rnd = random.Random(f"{seed}:{s}")
        g_all = rnd.uniform(0.9, 1.1)

        def bend(name, target, deg):
            b = bones[name]
            d = (b.tail_local - b.head_local).normalized()
            ax = d.cross(target.normalized())
            if ax.length < 1e-6:
                return
            curl[name] = (Rrest[name].inverted() @ ax.normalized(), math.radians(deg))
        for f in (2, 3, 4, 5):
            g = g_all * FINGER_GAIN[f] * rnd.uniform(0.93, 1.07)
            for j in (1, 2, 3):
                if f"finger{f}-{j}.{s}" in bones:
                    bend(f"finger{f}-{j}.{s}", pn, RELAXED[j] * g)
        # close the sideways spread: swing each base bone toward the middle finger's direction in the palm plane
        fc = FINGER_CLOSE if finger_close is None else float(finger_close)
        if fc > 0 and f"finger3-1.{s}" in bones:
            def flat(v):
                return (v - pn * v.dot(pn)).normalized()
            ref = flat(bones[f"finger3-1.{s}"].tail_local - bones[f"finger3-1.{s}"].head_local)
            for f in (2, 4, 5):
                nm = f"finger{f}-1.{s}"
                if nm not in bones:
                    continue
                d = flat(bones[nm].tail_local - bones[nm].head_local)
                ax = d.cross(ref)
                if ax.length < 1e-6:
                    continue
                ang = min(math.degrees(d.angle(ref)) * fc * FINGER_CLOSE_GAIN[f], FINGER_CLOSE_MAX) * rnd.uniform(0.9, 1.1)
                add = (Rrest[nm].inverted() @ ax.normalized(), math.radians(ang))
                curl[nm] = _axis_angle_compose(add, curl[nm]) if nm in curl else add
        if f"finger1-1.{s}" in bones:
            t1 = bones[f"finger1-1.{s}"].head_local
            to_index = bones[f"finger2-2.{s}"].head_local - t1
            bend(f"finger1-1.{s}", to_index.normalized() + 0.35 * pn, 24.0 * rnd.uniform(0.85, 1.15))
            for j, deg in ((2, 14.0), (3, 18.0)):
                if f"finger1-{j}.{s}" in bones:
                    bend(f"finger1-{j}.{s}", to_index.normalized() + pn, deg * rnd.uniform(0.85, 1.15))
    return curl


def clip_facing(bvh_path, t_s):
    """Yaw (deg, Blender world, 0 = +X) the actor faces at t_s seconds into a BVH: perpendicular to the hip line."""
    J, ft, rows = parse_bvh(bvh_path)
    idx = {j["name"]: i for i, j in enumerate(J)}
    f = max(1, min(len(rows) - 1, int(round(t_s / ft))))
    _, Ps = bvh_fk(J, rows[f])
    lat = Ps[idx["LeftUpLeg"]] - Ps[idx["RightUpLeg"]]
    fwd = Vector((lat.x, lat.y, 0)).cross(Vector((0, 0, 1)))
    return math.degrees(math.atan2(fwd.y, fwd.x))


def retarget(rig, bvh_path, start_s, seconds, fps, finger_curl=18.0, look_up=0.0, arms_in=0.0, tpose_ref=True, cycle=None, arms_out=0.0,
             hand_pose="none", hand_seed=0, finger_close=None, yaw_deg=0.0):
    J, ft, rows = parse_bvh(bvh_path)
    idx = {j["name"]: i for i, j in enumerate(J)}
    R0, P0 = bvh_fk(J, None)
    RT, _ = bvh_fk(J, rows[0])  # frame 0 of the Hahne BVH release = added reference T-pose
    bones = rig.data.bones
    Rrest = {b.name: b.matrix_local.to_3x3() for b in bones}
    # reference: each mapped target bone, swung so it points like the source bone in the source zero pose
    Rref = {}
    for tb, (sj, child) in MAP.items():
        if tb not in bones:
            continue
        if child:
            # aim the whole limb segment (joint -> next mapped joint), not just this bone: MakeHuman splits thigh and
            # upper arm into a short bone + a long twist helper that are NOT collinear, so aiming the short bone alone
            # splayed the femur ~17 deg outward (wide, bow-legged stance) and the upper arm ~6 deg.
            nxt = SEG_END.get(tb.split(".")[0])
            end = bones[f"{nxt}.{tb.split('.')[1]}"].head_local if nxt and "." in tb else bones[tb].tail_local
            dT = end - bones[tb].head_local
            dS = P0[idx[child]] - P0[idx[sj]]
            Rref[tb] = _swing(dT, dS) @ Rrest[tb]
        elif tpose_ref:
            # spine/neck/head have no aim direction: take their rotation relative to the BVH frame-0 T-pose
            # (B. Hahne's 2010 release sets Neck -16 / Neck1 +21 / Head +11 deg there so the actor looks straight
            # ahead). Relative to the raw zero pose the head hung ~13 deg forward (chin down, "looking at the floor").
            Rref[tb] = RT[idx[sj]].inverted() @ Rrest[tb]
        else:
            Rref[tb] = Rrest[tb]
    # finger relaxed curl axes (rest space): bend each finger toward its palm
    curl = hand_curl(bones, Rrest, hand_pose, finger_curl, hand_seed, finger_close)
    hip = idx["Hips"]
    k_scale = (bones["root"].head_local.z) / (P0[hip].z - min(p.z for p in P0))
    src_fps = 1.0 / ft
    n = int(round(seconds * fps))
    order = [b.name for b in bones if b.parent is None]
    i = 0
    while i < len(order):
        order += [c.name for c in bones[order[i]].children]; i += 1
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="POSE")
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    nch = len(rows[0])
    rot_ch = list(range(3, nch))  # everything but the root position

    def lerp_row(x):
        a = max(1, min(len(rows) - 2, int(math.floor(x)))); w = x - math.floor(x)
        return [(1 - w) * u + w * v for u, v in zip(rows[a], rows[a + 1])]

    sample = lerp_row
    REPORT_CYCLE = None
    need = (start_s + (n + 1) / fps) * src_fps
    if cycle or need > len(rows) - 2:
        # loop one gait cycle (2 steps) so a short clean walk covers any shot length without pops:
        # find frames a < b one stride apart whose poses match best, wrap there, carry the root forward by the
        # stride, and cross-fade the last 0.15 s into the matching frames of the next lap.
        s0 = max(1, int(start_s * src_fps))
        best = None
        for a in range(s0, min(len(rows) - 2, s0 + int(0.5 * src_fps)), 2):
            for b in range(a + int(0.8 * src_fps), min(len(rows) - 2, a + int(1.5 * src_fps)), 2):
                d = sum(min(abs(rows[a][c] - rows[b][c]), 360 - abs(rows[a][c] - rows[b][c])) for c in rot_ch if c != 4)  # ignore heading (Y-up yaw)
                d += 4.0 * abs(rows[a][1] - rows[b][1])
                if best is None or d < best[0]:
                    best = (d, a, b)
        _, ca, cb = best
        per = cb - ca
        dx, dz = rows[cb][0] - rows[ca][0], rows[cb][2] - rows[ca][2]
        fade = 0.15 * src_fps
        REPORT_CYCLE = {"a": ca, "b": cb, "seconds": round(per / src_fps, 3), "pose_err": round(best[0] / len(rot_ch), 2)}

        def sample(x):
            if x < cb:
                return lerp_row(x)
            k = int((x - ca) // per); xl = ca + (x - ca) - k * per
            r = lerp_row(xl)
            r[0] += k * dx; r[2] += k * dz
            if xl > cb - fade:  # blend toward the next lap's start
                w = (xl - (cb - fade)) / fade; w = w * w * (3 - 2 * w)
                nx = lerp_row(xl - per); nx[0] += (k + 1) * dx; nx[2] += (k + 1) * dz
                for c in range(nch):
                    dv = nx[c] - r[c]
                    if c >= 3:
                        dv = (dv + 180) % 360 - 180
                    r[c] += w * dv
            return r
    rig["cycle"] = json.dumps(REPORT_CYCLE)
    prevq = {}
    root_path = []
    first = None
    twist_of = {h: (u, l) for u, h, l in TWIST}
    for f in range(n + 2):  # one extra frame either side for motion blur
        st = start_s + (f - 1) / fps
        x = st * src_fps
        row = sample(x)
        Rs, Ps = bvh_fk(J, row)
        if yaw_deg:  # turn the whole take about the vertical (used to keep facing continuous across blended segments)
            Ry = Matrix.Rotation(math.radians(yaw_deg), 3, "Z")
            Rs = [Ry @ r for r in Rs]; Ps = [Ry @ q for q in Ps]
        W = {}
        for tb in order:
            pb = bones[tb]
            if tb in Rref:
                W[tb] = Rs[idx[MAP[tb][0]]] @ Rref[tb]
            elif pb.parent:
                W[tb] = W[pb.parent.name] @ (Rrest[pb.parent.name].inverted() @ Rrest[tb])
            else:
                W[tb] = Rrest[tb]
        if look_up:  # small head/neck lift (CMU subjects often watch the floor); split over neck03 + head
            lat = Rs[hip] @ Vector((1, 0, 0))
            for tb, part in (("neck03", 0.4), ("head", 1.0)):
                if tb in W:
                    W[tb] = Matrix.Rotation(-math.radians(look_up * part), 3, lat) @ W[tb]
        if arms_in:  # MakeHuman's chest is broader than the CMU actor's: bring the arms a little closer to the body
            fwd = Rs[idx["Spine1"]] @ Vector((0, -1, 0))
            for s_ in "LR":
                u, l = f"upperarm01.{s_}", f"lowerarm01.{s_}"
                if u not in W:
                    continue
                d = W[u] @ Vector((0, 1, 0))
                best = None
                for sg in (1, -1):
                    Rm = Matrix.Rotation(sg * math.radians(arms_in), 3, fwd)
                    side = abs((Rm @ d).dot(Rs[hip] @ Vector((1, 0, 0))))
                    if best is None or side < best[0]:
                        best = (side, Rm)
                for tb in (u, l):
                    W[tb] = best[1] @ W[tb]
        if arms_out:  # MakeHuman's shoulders sit ~2 cm narrower and its thighs are fuller than the CMU actors': abduct
            # the arm slightly (about the chest's forward axis) so the forward swing passes beside the thigh, not across it
            fwd = Rs[idx["Spine1"]] @ Vector((0, -1, 0)); latw = Rs[hip] @ Vector((1, 0, 0))
            for s_, sg_side in (("L", 1), ("R", -1)):
                u, l = f"upperarm01.{s_}", f"lowerarm01.{s_}"
                if u not in W:
                    continue
                d = W[u] @ Vector((0, 1, 0))
                Rm = max((Matrix.Rotation(sg * math.radians(arms_out), 3, fwd) for sg in (1, -1)),
                         key=lambda Rm: (Rm @ d).dot(latw) * sg_side)
                for tb in (u, l):
                    W[tb] = Rm @ W[tb]
        # twist distribution on the helper bones
        basis = {}
        for u, h, l in TWIST:
            if not all(b in W for b in (u, h, l)):
                continue
            Wh0 = W[u] @ (Rrest[u].inverted() @ Rrest[h])
            Lq = (Rrest[l].inverted() @ Rrest[h] @ Wh0.inverted() @ W[l]).to_quaternion()
            tw = Quaternion((Lq.w, 0.0, Lq.y, 0.0)).normalized()
            ang = 2 * math.atan2(tw.y, tw.w)
            Bh = Quaternion((0, 1, 0), ang * 0.5).to_matrix()
            W[h] = Wh0 @ Bh
            basis[h] = Bh
        for tb in order:
            pb = bones[tb]
            p = pb.parent.name if pb.parent else None
            if p is None:
                M = Rrest[tb].inverted() @ W[tb]
            elif tb in basis:
                M = basis[tb]
            elif tb in Rref:
                M = Rrest[tb].inverted() @ Rrest[p] @ W[p].inverted() @ W[tb]
            else:  # unmapped bones follow their parent (+ relaxed finger curl)
                M = Matrix.Rotation(curl[tb][1], 3, curl[tb][0]) if tb in curl else Matrix.Identity(3)
                W[tb] = W[p] @ (Rrest[p].inverted() @ Rrest[tb]) @ M
            q = M.to_quaternion()
            if tb in prevq and prevq[tb].dot(q) < 0:
                q = -q
            prevq[tb] = q
            rp = rig.pose.bones[tb]
            rp.rotation_quaternion = q
            rp.keyframe_insert("rotation_quaternion", frame=f)
        pos = Ps[hip] * k_scale
        if first is None:
            first = Vector((pos.x, pos.y, 0))
        pos = pos - first
        rp = rig.pose.bones["root"]
        rp.location = Rrest["root"].inverted() @ (pos - bones["root"].head_local)
        rp.keyframe_insert("location", frame=f)
        root_path.append(pos.copy())
    bpy.ops.object.mode_set(mode="OBJECT")
    return root_path


# ---------------------------------------------------------------- eye blinks (upper/lower lid bones of the CC0 rig)
def add_blinks(rig, frames, fps, seed=0, first_s=None, every=(2.4, 4.6), upper_deg=30.0, lower_deg=9.0):
    """Natural blinks on the default skeleton's lid bones (orbicularis03 = upper, orbicularis04 = lower): 2 frames to
    close, 1 closed, 3 to open (~0.25 s at 24 fps), every 2.4-4.6 s (seeded). Writes over the retarget's keys in each
    blink window only. Returns the frames where the lids are fully closed."""
    import random
    rnd = random.Random(seed)
    bones = rig.data.bones
    axes = {}
    for side in "LR":
        for nm, deg, down in ((f"orbicularis03.{side}", upper_deg, True), (f"orbicularis04.{side}", lower_deg, False)):
            if nm not in bones:
                continue
            b = bones[nm]; d = b.tail_local - b.head_local
            ax_local = Vector((1, 0, 0))  # bone-local X = the hinge across the eye
            ax_arm = b.matrix_local.to_3x3() @ ax_local
            # pick the sign that moves the lid tip down (upper) or up (lower)
            sgn = 1.0
            dz = (Matrix.Rotation(math.radians(deg), 3, ax_arm) @ d).z - d.z
            if (dz > 0) == down:
                sgn = -1.0
            axes[nm] = (ax_local, sgn * math.radians(deg))
    if not axes:
        return []
    shape = [0.0, 0.55, 1.0, 1.0, 0.7, 0.35, 0.1, 0.0]  # per frame from blink start
    t = first_s if first_s is not None else rnd.uniform(0.6, 1.8)
    closed = []
    while True:
        f0 = int(round(t * fps))
        if f0 + len(shape) > frames + 1:
            break
        for k, w in enumerate(shape):
            f = f0 + k
            for nm, (ax, ang) in axes.items():
                pb = rig.pose.bones[nm]
                pb.rotation_mode = "QUATERNION"
                pb.rotation_quaternion = Quaternion(ax, ang * w)
                pb.keyframe_insert("rotation_quaternion", frame=f)
        closed.append(f0 + 2)
        t += rnd.uniform(*every)
    return closed


# ---------------------------------------------------------------- several actions in one shot (0.3 s blends)
def retarget_sequence(rig, segs, bvh_paths, fps, blend_s=0.3, **kw):
    """segs: [{"clip", "start", "seconds", "cycle", "arms_out", "finger_curl", ...}] played back to back on one rig.
    Each segment after the first starts blend_s early and cross-fades in (smoothstep, quaternion nlerp); its root path
    continues from where the previous one was at that frame (XY), so the character never jumps. Returns the root path
    (one Vector per frame 0..N+1) like retarget()."""
    if len(segs) == 1:
        sg = segs[0]
        return retarget(rig, bvh_paths[sg["clip"]], float(sg.get("start", 0.5)), float(sg["seconds"]), fps,
                        cycle=sg.get("cycle"), arms_out=float(sg.get("arms_out", 0)), finger_curl=float(sg.get("finger_curl", 18)), **kw)
    B = max(1, int(round(blend_s * fps)))
    rig.animation_data_create()
    Rroot = rig.data.bones["root"].matrix_local.to_3x3()
    final = {}  # (data_path, index) -> list of values per frame
    path = []
    t0 = 0
    yaw_prev = None  # facing (deg) the previous segment ends on, in the rig's frame
    for k, sg in enumerate(segs):
        n_k = int(round(float(sg["seconds"]) * fps))
        lead = B if k else 0
        st = float(sg.get("start", 0.5))
        yaw = 0.0
        if k and not sg.get("cycle"):
            # turn this take so the actor starts facing where the previous one was facing (no spin during the blend)
            yaw = yaw_prev - clip_facing(bvh_paths[sg["clip"]], st)
            yaw = (yaw + 180) % 360 - 180
        prev_seg = segs[k - 1] if k else None
        act = bpy.data.actions.new(f"{rig.name}_seg{k}"); rig.animation_data.action = act
        p = retarget(rig, bvh_paths[sg["clip"]], st, (n_k + lead) / fps, fps,
                     cycle=sg.get("cycle"), arms_out=float(sg.get("arms_out", 0)), finger_curl=float(sg.get("finger_curl", 18)),
                     yaw_deg=yaw, **kw)
        yaw_prev = clip_facing(bvh_paths[sg["clip"]], st + (n_k + lead - (B if k + 1 < len(segs) else 0)) / fps) + yaw
        off_frame = t0 - lead  # global frame of this segment's local frame 0
        # XY continuity: shift the segment so its first root position sits on the running path
        shift = Vector((0, 0, 0))
        if path:
            g = max(0, min(len(path) - 1, off_frame))
            shift = Vector((path[g].x - p[0].x, path[g].y - p[0].y, 0))
        dloc = Rroot.inverted() @ shift
        seg = {}
        for fc in act.fcurves:
            vals = [fc.evaluate(f) for f in range(len(p))]
            if fc.data_path.endswith('"root"].location'):
                vals = [v + dloc[fc.array_index] for v in vals]
            seg[(fc.data_path, fc.array_index)] = vals
        # keep quaternion hemispheres consistent with what is already written (no flip through zero in the blend)
        for (dp, ix) in list(seg):
            if dp.endswith("rotation_quaternion") and ix == 0 and k and off_frame >= 0:
                keys = [(dp, i) for i in range(4)]
                if all(kk in final and kk in seg and off_frame < len(final[kk]) for kk in keys):
                    dot = sum(final[kk][off_frame] * seg[kk][0] for kk in keys)
                    if dot < 0:
                        for kk in keys:
                            seg[kk] = [-v for v in seg[kk]]
        for key, vals in seg.items():
            arr = final.setdefault(key, [])
            for lf, v in enumerate(vals):
                gf = off_frame + lf
                if gf < 0:
                    continue
                if gf < len(arr) and k and lf < lead + 1:
                    w = lf / float(lead); w = w * w * (3 - 2 * w)
                    arr[gf] = (1 - w) * arr[gf] + w * v
                elif gf < len(arr):
                    arr[gf] = v
                else:
                    arr.extend([arr[-1] if arr else v] * (gf - len(arr))); arr.append(v)
        for lf, q in enumerate(p):
            gf = off_frame + lf
            if gf < 0:
                continue
            v = q + shift
            if gf < len(path):
                if k and lf < lead + 1:
                    w = lf / float(lead); w = w * w * (3 - 2 * w); path[gf] = path[gf].lerp(v, w)
                else:
                    path[gf] = v
            else:
                path.append(v)
        t0 += n_k
    # write the composite into one action (quaternions re-normalised after the blend)
    out = bpy.data.actions.new(f"{rig.name}_shot"); rig.animation_data.action = out
    groups = {}
    for (dp, ix), vals in final.items():
        groups.setdefault(dp, {})[ix] = vals
    for dp, comps in groups.items():
        if dp.endswith("rotation_quaternion") and len(comps) == 4:
            n = min(len(v) for v in comps.values())
            for f in range(n):
                q = Quaternion([comps[i][f] for i in range(4)]).normalized()
                for i in range(4):
                    comps[i][f] = q[i]
        for ix, vals in comps.items():
            fc = out.fcurves.new(dp, index=ix)
            fc.keyframe_points.add(len(vals))
            co = []
            for f, v in enumerate(vals):
                co += [f, v]
            fc.keyframe_points.foreach_set("co", co)
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
            fc.update()
    for k in range(len(segs)):
        a = bpy.data.actions.get(f"{rig.name}_seg{k}")
        if a:
            bpy.data.actions.remove(a)
    return path


# ---------------------------------------------------------------- foot locking (planted feet don't slide)
def foot_lock(rig, frames, fps, speed=0.6, lift=0.045, ramp=3):
    """Heel-then-ball contact locking. Per foot and frame the contact point is the heel (ankle) while it is low and
    slow, else the ball of the foot (toe joints) while that is low and slow. Each contact point is pinned to the floor
    position it had when it landed (the ball inherits the heel's correction at the hand-over, so the roll stays
    continuous); the FK foot rotation is kept, so heel-strike -> flat -> toe-off still rolls naturally. The ankle is
    moved by that correction with a 2-bone IK (thigh + shin incl. twist helpers), ramped in/out over `ramp` frames.
    Returns per-side counts of pinned frames."""
    sc = bpy.context.scene
    pb = rig.pose.bones
    A = {s: [] for s in "LR"}; T = {s: [] for s in "LR"}
    for f in range(0, frames + 2):
        sc.frame_set(f)
        for s in "LR":
            A[s].append((rig.matrix_world @ pb[f"foot.{s}"].head).copy())
            balls = [rig.matrix_world @ pb[f"toe{k}-1.{s}"].head for k in (1, 3, 5) if f"toe{k}-1.{s}" in pb]
            T[s].append(sum(balls, Vector()) / len(balls) if balls else A[s][-1].copy())
    out = {}
    n = frames + 2
    for s in "LR":
        def planted(P, f, z0):
            a, b = P[max(0, f - 1)], P[min(n - 1, f + 1)]
            v = math.hypot(b.x - a.x, b.y - a.y) / ((min(n - 1, f + 1) - max(0, f - 1)) / fps)
            return v < speed and P[f].z < z0 + lift
        za = min(p.z for p in A[s]); zt = min(p.z for p in T[s])
        kind = ["heel" if planted(A[s], f, za) else "ball" if planted(T[s], f, zt) else None for f in range(n)]
        # drop 1-2 frame blips
        f = 0
        while f < n:
            if kind[f]:
                g = f
                while g + 1 < n and kind[g + 1]:
                    g += 1
                if g - f < 2:
                    for k in range(f, g + 1):
                        kind[k] = None
                f = g + 1
            else:
                f += 1
        corr = [None] * n
        anchor, cur = None, None
        for f in range(n):
            k = kind[f]
            if k is None:
                anchor, cur = None, None
                continue
            P = A[s] if k == "heel" else T[s]
            if k != cur:
                prev = corr[f - 1] if f > 0 and corr[f - 1] is not None else Vector((0, 0, 0))
                anchor = Vector((P[f].x + prev.x, P[f].y + prev.y, 0)); cur = k
            corr[f] = Vector((anchor.x - P[f].x, anchor.y - P[f].y, 0))
        infl = [1.0 if c is not None else 0.0 for c in corr]
        cv = [c if c is not None else Vector((0, 0, 0)) for c in corr]
        for f in range(n):  # ramp the correction in/out around each pinned run
            if corr[f] is None:
                best = None
                for d in range(1, ramp + 1):
                    for g in (f - d, f + d):
                        if 0 <= g < n and corr[g] is not None and best is None:
                            best = (d, g)
                    if best:
                        break
                if best:
                    w = 1.0 - best[0] / (ramp + 1.0); w = w * w * (3 - 2 * w)
                    cv[f] = corr[best[1]] * w; infl[f] = w
        tgt = bpy.data.objects.new(f"footlock.{s}", None); sc.collection.objects.link(tgt)
        c = pb[f"lowerleg02.{s}"].constraints.new("IK"); c.target = tgt; c.chain_count = 4; c.use_tail = True
        c.use_stretch = False
        for f in range(n):
            tgt.location = A[s][f] + cv[f]; tgt.keyframe_insert("location", frame=f)
            c.influence = infl[f]; c.keyframe_insert("influence", frame=f)
        out[s] = sum(1 for x in corr if x is not None)
        if os.environ.get("MS_QA_DEBUG"):
            print("LOCK", s, "".join({None: '.', 'heel': 'h', 'ball': 'b'}[k] for k in kind))
    return out
