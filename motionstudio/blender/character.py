"""MakeHuman character for the Blender engine (runs inside Blender).

Only MakeHuman's bundled CC0 1.0 assets are used (base mesh, macro targets, default skeleton + weights).
They are fetched at run time by setup_tools.py; no MakeHuman/MPFB (AGPL) code is copied or imported.
This file builds the mesh, a deform rig from the CC0 skeleton, a stylised suit and procedural actions.

    rig, body = build(spec_character, assets_dir, story_times, fps)
"""
import json, math, os, random

import bpy
import bmesh
from mathutils import Matrix, Quaternion, Vector

S = 0.1  # MakeHuman units are decimetres


def _hex(h, a=1.0):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x ** 2.2 for x in c] + [a]


def _obj(path):
    V, F = [], []
    g = None
    for line in open(path):
        if line.startswith("v "):
            V.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("g "):
            g = line.split()[1]
        elif line.startswith("f ") and g == "body":
            F.append([int(t.split("/")[0]) - 1 for t in line.split()[1:]])
    return V, F


def _target(V, path, w):
    if not w or not os.path.exists(path):
        return
    for line in open(path):
        if line[:1].isdigit():
            p = line.split(); i = int(p[0])
            V[i][0] += w * float(p[1]); V[i][1] += w * float(p[2]); V[i][2] += w * float(p[3])


BUILDS = {  # (muscle, weight) MakeHuman macro target names
    "athletic": ("maxmuscle", "minweight"), "heavy": ("maxmuscle", "maxweight"),
    "slim": ("averagemuscle", "minweight"), "average": ("averagemuscle", "averageweight"),
}


def _materials(style, col, acc):
    """Bold looks only: the plain MakeHuman skin is never used."""
    m = bpy.data.materials.new("suit_" + style); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; L = nt.links
    bsdf = N["Principled BSDF"]; out = N["Material Output"]
    rest = N.new("ShaderNodeAttribute"); rest.attribute_name = "rest"; rest.attribute_type = "GEOMETRY"
    if style == "silhouette":
        bsdf.inputs["Base Color"].default_value = (0.004, 0.004, 0.006, 1); bsdf.inputs["Roughness"].default_value = 0.6
        lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.25
        ramp = N.new("ShaderNodeValToRGB"); ramp.color_ramp.elements[0].position = 0.55; ramp.color_ramp.elements[1].position = 0.9
        L.new(lw.outputs["Facing"], ramp.inputs["Fac"])
        em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = _hex(col); 
        mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 25
        L.new(ramp.outputs["Color"], mul.inputs[0]); L.new(mul.outputs[0], em.inputs["Strength"])
        add = N.new("ShaderNodeAddShader"); L.new(bsdf.outputs[0], add.inputs[0]); L.new(em.outputs[0], add.inputs[1])
        L.new(add.outputs[0], out.inputs["Surface"])
        return m
    if style == "toon":
        toon = N.new("ShaderNodeBsdfToon"); toon.inputs["Color"].default_value = _hex(col); toon.inputs["Size"].default_value = 0.55; toon.inputs["Smooth"].default_value = 0.02
        lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.2
        em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = _hex(acc)
        st = N.new("ShaderNodeMath"); st.operation = "GREATER_THAN"; st.inputs[1].default_value = 0.72
        mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 6
        L.new(lw.outputs["Facing"], st.inputs[0]); L.new(st.outputs[0], mul.inputs[0]); L.new(mul.outputs[0], em.inputs["Strength"])
        add = N.new("ShaderNodeAddShader"); L.new(toon.outputs[0], add.inputs[0]); L.new(em.outputs[0], add.inputs[1])
        L.new(add.outputs[0], out.inputs["Surface"])
        ink = bpy.data.materials.new("ink"); ink.use_nodes = True
        ib = ink.node_tree.nodes["Principled BSDF"]; ib.inputs["Base Color"].default_value = (0, 0, 0, 1); ib.inputs["Roughness"].default_value = 1
        ink.use_backface_culling = True
        return m, ink
    # neon (hero): dark armoured suit, carved panel seams, glowing energy lines, visor, fresnel rim
    bsdf.inputs["Base Color"].default_value = _hex("#0a0f1a"); bsdf.inputs["Metallic"].default_value = 0.85
    bsdf.inputs["Roughness"].default_value = 0.24
    for k in ("Coat Weight", "Clearcoat"):
        if k in bsdf.inputs:
            bsdf.inputs[k].default_value = 0.8
    sc = N.new("ShaderNodeMapping"); sc.inputs["Scale"].default_value = (1.0, 1.0, 1.0)
    L.new(rest.outputs["Vector"], sc.inputs["Vector"])
    vor = N.new("ShaderNodeTexVoronoi"); vor.feature = "DISTANCE_TO_EDGE"; vor.inputs["Scale"].default_value = 5.5
    L.new(sc.outputs[0], vor.inputs["Vector"])
    seam = N.new("ShaderNodeMapRange"); seam.inputs["From Min"].default_value = 0.0; seam.inputs["From Max"].default_value = 0.012
    seam.inputs["To Min"].default_value = 1.0; seam.inputs["To Max"].default_value = 0.0; seam.clamp = True
    L.new(vor.outputs["Distance"], seam.inputs["Value"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.6; bump.inputs["Distance"].default_value = 0.004
    inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    L.new(seam.outputs[0], inv.inputs[1]); L.new(inv.outputs[0], bump.inputs["Height"]); L.new(bump.outputs[0], bsdf.inputs["Normal"])
    # energy lines: rings around limbs (z bands) + side stripes (|x| near limb axis) + chest chevron
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(rest.outputs["Vector"], sep.inputs[0])
    def band(src, freq, width, phase=0.0):
        mm = N.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; mm.inputs[1].default_value = freq
        L.new(src, mm.inputs[0])
        ad = N.new("ShaderNodeMath"); ad.operation = "ADD"; ad.inputs[1].default_value = phase; L.new(mm.outputs[0], ad.inputs[0])
        fr = N.new("ShaderNodeMath"); fr.operation = "PINGPONG"; fr.inputs[1].default_value = 0.5; L.new(ad.outputs[0], fr.inputs[0])
        st = N.new("ShaderNodeMath"); st.operation = "LESS_THAN"; st.inputs[1].default_value = width; L.new(fr.outputs[0], st.inputs[0])
        return st.outputs[0]
    rings = band(sep.outputs["Z"], 3.2, 0.018)
    # restrict rings to limbs: |x| > 0.17 (arms) or z < 0.85 (legs)
    ax = N.new("ShaderNodeMath"); ax.operation = "ABSOLUTE"; L.new(sep.outputs["X"], ax.inputs[0])
    arm = N.new("ShaderNodeMath"); arm.operation = "GREATER_THAN"; arm.inputs[1].default_value = 0.24; L.new(ax.outputs[0], arm.inputs[0])
    leg = N.new("ShaderNodeMath"); leg.operation = "LESS_THAN"; leg.inputs[1].default_value = 0.86; L.new(sep.outputs["Z"], leg.inputs[0])
    limb = N.new("ShaderNodeMath"); limb.operation = "MAXIMUM"; L.new(arm.outputs[0], limb.inputs[0]); L.new(leg.outputs[0], limb.inputs[1])
    ringm = N.new("ShaderNodeMath"); ringm.operation = "MULTIPLY"; L.new(rings, ringm.inputs[0]); L.new(limb.outputs[0], ringm.inputs[1])
    # chevron on chest: |x|*k + z close to a line
    chev = N.new("ShaderNodeMath"); chev.operation = "MULTIPLY_ADD"; chev.inputs[1].default_value = 1.1
    L.new(ax.outputs[0], chev.inputs[0]); L.new(sep.outputs["Z"], chev.inputs[2])
    chevb = band(chev.outputs[0], 6.0, 0.03, 0.0)
    torso = N.new("ShaderNodeMath"); torso.operation = "COMPARE"; torso.inputs[1].default_value = 1.25; torso.inputs[2].default_value = 0.22
    L.new(sep.outputs["Z"], torso.inputs[0])
    front = N.new("ShaderNodeMath"); front.operation = "LESS_THAN"; front.inputs[1].default_value = 0.0; L.new(sep.outputs["Y"], front.inputs[0])
    c1 = N.new("ShaderNodeMath"); c1.operation = "MULTIPLY"; L.new(chevb, c1.inputs[0]); L.new(torso.outputs[0], c1.inputs[1])
    c2 = N.new("ShaderNodeMath"); c2.operation = "MULTIPLY"; L.new(c1.outputs[0], c2.inputs[0]); L.new(front.outputs[0], c2.inputs[1])
    # visor: eye band on the front of the head
    vis = N.new("ShaderNodeMath"); vis.operation = "COMPARE"; vis.inputs[1].default_value = 1.655; vis.inputs[2].default_value = 0.018
    L.new(sep.outputs["Z"], vis.inputs[0])
    vfront = N.new("ShaderNodeMath"); vfront.operation = "LESS_THAN"; vfront.inputs[1].default_value = -0.05; L.new(sep.outputs["Y"], vfront.inputs[0])
    v2 = N.new("ShaderNodeMath"); v2.operation = "MULTIPLY"; L.new(vis.outputs[0], v2.inputs[0]); L.new(vfront.outputs[0], v2.inputs[1])
    # seams glow faintly, lines glow hard
    sg = N.new("ShaderNodeMath"); sg.operation = "MULTIPLY"; sg.inputs[1].default_value = 0.07; L.new(seam.outputs[0], sg.inputs[0])
    tot = N.new("ShaderNodeMath"); tot.operation = "MAXIMUM"; L.new(ringm.outputs[0], tot.inputs[0]); L.new(c2.outputs[0], tot.inputs[1])
    tot2 = N.new("ShaderNodeMath"); tot2.operation = "MAXIMUM"; L.new(tot.outputs[0], tot2.inputs[0]); L.new(v2.outputs[0], tot2.inputs[1])
    tot3 = N.new("ShaderNodeMath"); tot3.operation = "MAXIMUM"; L.new(tot2.outputs[0], tot3.inputs[0]); L.new(sg.outputs[0], tot3.inputs[1])
    gain = N.new("ShaderNodeMath"); gain.operation = "MULTIPLY"; gain.inputs[1].default_value = 28.0
    L.new(tot3.outputs[0], gain.inputs[0])
    em_col = "Emission Color" if "Emission Color" in bsdf.inputs else "Emission"
    bsdf.inputs[em_col].default_value = _hex(col)
    # fresnel rim adds an accent glow on silhouettes
    lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.12
    rim = N.new("ShaderNodeMath"); rim.operation = "POWER"; rim.inputs[1].default_value = 3.0; L.new(lw.outputs["Facing"], rim.inputs[0])
    rimg = N.new("ShaderNodeMath"); rimg.operation = "MULTIPLY"; rimg.inputs[1].default_value = 1.6; L.new(rim.outputs[0], rimg.inputs[0])
    allg = N.new("ShaderNodeMath"); allg.operation = "ADD"; L.new(gain.outputs[0], allg.inputs[0]); L.new(rimg.outputs[0], allg.inputs[1])
    L.new(allg.outputs[0], bsdf.inputs["Emission Strength"])
    return m


def _joint(V, d, name):
    ids = d["joints"][name]
    p = [sum(V[i][k] for i in ids) / len(ids) for k in range(3)]
    return Vector((p[0] * S, -p[2] * S, p[1] * S))


def build(ch, assets, name="hero"):
    body_kind = ch.get("body", "male"); build_kind = ch.get("build", "athletic"); style = ch.get("style", "neon")
    V, F = _obj(os.path.join(assets, "base.obj"))
    mus, wt = BUILDS.get(build_kind, BUILDS["athletic"])
    g = "female" if body_kind == "female" else "male"
    _target(V, os.path.join(assets, f"caucasian-{g}-young.target"), 1.0)
    _target(V, os.path.join(assets, f"universal-{g}-young-{mus}-{wt}.target"), 1.0)
    for extra, w in (ch.get("targets") or {}).items():  # optional extra CC0 targets already fetched
        _target(V, os.path.join(assets, extra), w)
    skel = json.load(open(os.path.join(assets, "default.mhskel")))
    weights = json.load(open(os.path.join(assets, "default_weights.mhw")))["weights"]
    used = sorted({i for f in F for i in f})
    zmin = min(V[i][1] for i in used) * S
    W = [Vector((v[0] * S, -v[2] * S, v[1] * S - zmin)) for v in V]

    me = bpy.data.meshes.new(name + "_mesh")
    me.from_pydata([tuple(w) for w in W], [], F)
    me.update()
    body = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(body)
    attr = me.attributes.new("rest", "FLOAT_VECTOR", "POINT")
    attr.data.foreach_set("vector", [c for w in W for c in w])
    for p in me.polygons:
        p.use_smooth = True

    # rig from the CC0 default skeleton
    arm = bpy.data.armatures.new(name + "_rig"); rig = bpy.data.objects.new(name + "_rig", arm)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
    lift = Vector((0, 0, -zmin))
    for bn, b in skel["bones"].items():
        eb = arm.edit_bones.new(bn)
        eb.head = _joint(V, skel, b["head"]) + lift
        eb.tail = _joint(V, skel, b["tail"]) + lift
        if (eb.tail - eb.head).length < 1e-3:
            eb.tail = eb.head + Vector((0, 0, 0.01))
    for bn, b in skel["bones"].items():
        if b.get("parent"):
            arm.edit_bones[bn].parent = arm.edit_bones[b["parent"]]
    bpy.ops.object.mode_set(mode="OBJECT")
    for bn, vw in weights.items():
        if bn not in arm.bones:
            continue
        vg = body.vertex_groups.new(name=bn)
        for i, w in vw:
            vg.add([i], w, "REPLACE")
    # drop helper/joint vertices that are not part of the body faces (vertex groups are kept)
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(me); bm.free()
    body.parent = rig
    mod = body.modifiers.new("rig", "ARMATURE"); mod.object = rig
    sub = body.modifiers.new("smooth", "SUBSURF"); sub.levels = 1; sub.render_levels = int(ch.get("subdiv", 1))

    col = ch.get("color", "#22e6ff"); acc = ch.get("accent", "#ff7a1a")
    mats = _materials(style, col, acc)
    if isinstance(mats, tuple):
        body.data.materials.append(mats[0])
        ink = mats[1]; body.data.materials.append(ink)
        sol = body.modifiers.new("outline", "SOLIDIFY"); sol.thickness = -0.012; sol.use_flip_normals = True
        sol.material_offset = 1; sol.use_rim = False
    else:
        body.data.materials.append(mats)
    return rig, body


# ---------------------------------------------------------------- procedural actions
def action_fcurves(action):
    """Blender <= 4.3: action.fcurves. Blender 4.4+/5.x layered actions: layers -> strips -> channelbags."""
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    out = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for cb in getattr(strip, "channelbags", []):
                out += list(cb.fcurves)
    return out

def _axis(rig, bone, world_axis):
    m = rig.data.bones[bone].matrix_local.to_3x3().inverted()
    return (m @ Vector(world_axis)).normalized()


def _rot(rig, bone, *pairs):
    q = Quaternion()
    for axis, deg in pairs:
        q = q @ Quaternion(_axis(rig, bone, axis), math.radians(deg))
    return q


X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


def pose_at(action, ph, amt=1.0):
    """Joint angles (degrees) for a phase in [0,1). Character faces -Y; +X is its left.
    Negative X rotation swings a limb forward. Adopts anticipation/overlap ideas from the
    blender-procedural-animation-skill (MIT): the head counter-rotates and the spine lags the hips."""
    s = math.sin(2 * math.pi * ph); c = math.cos(2 * math.pi * ph)
    P = {}
    if action in ("run", "walk"):
        run = action == "run"
        hipA, kneeA, armA, lean = (55, 115, 62, 16) if run else (28, 55, 30, 4)
        for side, off in (("L", 0.0), ("R", 0.5)):
            p = (ph + off) % 1.0
            ss = math.sin(2 * math.pi * p)
            hip = -hipA * ss - (12 if run else 2)
            swing = 0.5 + 0.5 * math.cos(2 * math.pi * (p - 0.06))
            knee = 8 + kneeA * swing ** 1.6
            ankle = 18 * ss + (10 if run else 0)
            P[f"upperleg01.{side}"] = [(X, hip * amt)]
            P[f"lowerleg01.{side}"] = [(X, knee * amt)]
            P[f"foot.{side}"] = [(X, ankle * amt)]
            # opposite arm
            sgn = 1 if side == "L" else -1
            P[f"upperarm01.{'R' if side == 'L' else 'L'}"] = [(Y, (48 if run else 38) * sgn * (-1)), (X, (armA * ss + (10 if run else 0)) * amt)]
            P[f"lowerarm01.{'R' if side == 'L' else 'L'}"] = [(X, (-(88 if run else 25) - 18 * ss) * amt)]
        P["spine05"] = [(X, lean * 0.4), (Z, 9 * s * amt)]
        P["spine03"] = [(X, lean * 0.6), (Z, -14 * s * amt)]
        P["spine01"] = [(X, lean * 0.3), (Z, -6 * s * amt)]
        P["neck01"] = [(X, -lean * 0.8), (Z, 10 * s * amt)]
        P["head"] = [(X, -lean * 0.4)]
        bob = (0.055 if run else 0.025) * abs(math.cos(2 * math.pi * ph)) - (0.06 if run else 0.0)
        return P, bob
    if action == "point":
        P["upperarm01.R"] = [(Y, -15), (X, -80)]; P["lowerarm01.R"] = [(X, -8)]
        P["upperarm01.L"] = [(Y, 42)]; P["lowerarm01.L"] = [(X, -20)]
        P["spine03"] = [(Z, 10)]; P["head"] = [(Z, 6 + 2 * s)]
        return P, 0.0
    # idle: breathing + weight shift, arms relaxed
    P["upperarm01.L"] = [(Y, 40), (X, 3 * s)]; P["upperarm01.R"] = [(Y, -40), (X, -3 * s)]
    P["lowerarm01.L"] = [(X, -12)]; P["lowerarm01.R"] = [(X, -12)]
    P["spine03"] = [(X, 1.5 * s)]; P["head"] = [(Z, 3 * math.sin(2 * math.pi * ph * 0.5))]
    return P, 0.004 * s


def animate(rig, ch, story, fps, start=(0.0, 0.0)):
    """Key the rig for every output frame. story[i] is the story time (seconds) of frame i+1,
    so slow motion just slows the story clock. Returns the root path [(x, y, z)] per frame."""
    action = ch.get("action", "run")
    speed = float(ch.get("speed", 5.5 if action == "run" else 1.4 if action == "walk" else 0.0))
    period = float(ch.get("cycle", 0.64 if action == "run" else 1.05 if action == "walk" else 3.0))
    rig.rotation_mode = "XYZ"; rig.rotation_euler = (0, 0, math.radians(ch.get("heading", 0)))
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="POSE")
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    path = []
    fwd = Matrix.Rotation(math.radians(ch.get("heading", 0)), 3, "Z") @ Vector((0, -1, 0))
    for i, t in enumerate(story):
        f = i + 1
        ramp = min(1.0, t / max(0.001, ch.get("ease_in", 0.0))) if ch.get("ease_in") else 1.0
        P, bob = pose_at(action, (t / period + ch.get("phase", 0.0)) % 1.0, ramp)
        for pb in rig.pose.bones:
            if pb.name in P:
                pb.rotation_quaternion = _rot(rig, pb.name, *P[pb.name])
                pb.keyframe_insert("rotation_quaternion", frame=f)
            elif i == 0:
                pb.rotation_quaternion = Quaternion(); pb.keyframe_insert("rotation_quaternion", frame=f)
        loc = Vector((start[0], start[1], 0)) + fwd * (speed * t)
        loc.z = bob
        rig.location = loc; rig.keyframe_insert("location", frame=f)
        path.append(tuple(loc))
    bpy.ops.object.mode_set(mode="OBJECT")
    if rig.animation_data and rig.animation_data.action:
        for fc in action_fcurves(rig.animation_data.action):
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"
    return path
