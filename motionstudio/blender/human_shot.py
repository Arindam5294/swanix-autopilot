"""Opt-in realistic-human shot (runs inside Blender):  blender -b -P human_shot.py -- brief.json assets.json OUT_DIR [options]

  --range A-B        frames to render (1-based, inclusive); default all
  --stage cycles     cycles (final) | eevee (light/material preview) | workbench (layout/camera preview)
  --scale 0.5        resolution scale for this run
  --samples N        Cycles samples override
  --still F --cam closeup-elbow|closeup-knee|closeup-hand|closeup-hand-back|closeup-face   one inspection still instead of the shot
                     (closeup-hand-back looks at the back of the right hand, square to it, to judge finger spread)
  --report out.json  write what was built (assets, licences, clip, settings)
  --every N          render every Nth frame of the range (quick contact sheets)

Frames are written as OUT_DIR/f_####.png. The stylised hero (character.py / scene.py) is untouched.
"""
import json, math, os, random, sys, time

import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import human  # noqa: E402
import human_sets  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
BRIEF, ASSETS, OUT = argv[0], argv[1], argv[2]
opt = {"--range": None, "--stage": "cycles", "--scale": None, "--samples": None, "--still": None, "--cam": None, "--report": None, "--every": "1", "--measure": None}
i = 3
while i < len(argv):
    opt[argv[i]] = argv[i + 1]; i += 2
B = json.load(open(BRIEF)); A = json.load(open(ASSETS))
H = B.get("human", {}); MOC = B.get("mocap", {}); SET = human_sets.resolve(B.get("set", {})); RIG = human_sets.rig(SET); CAM = B.get("camera", {}); R = B.get("render", {})
FPS = int(B.get("fps", 24)); SECS = float(B.get("seconds", 5.0)); NF = int(round(SECS * FPS))
W, Hh = B.get("size", [1920, 1080])
t0 = time.time()

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = NF

# ---------------------------------------------------------------- human + mocap
rig, meshes, REP = human.build(H, A)
path = human.retarget(rig, A["bvh"], float(MOC.get("start", 1.5)), SECS, FPS, finger_curl=float(MOC.get("finger_curl", 18)), look_up=float(MOC.get("look_up", 0)), arms_in=float(MOC.get("arms_in", 0)),
                      arms_out=float(MOC.get("arms_out", 0)), cycle=MOC.get("cycle"), tpose_ref=bool(MOC.get("tpose_ref", True)),
                      hand_pose=str(MOC.get("hand_pose", "relaxed")), hand_seed=json.dumps(H, sort_keys=True),
                      finger_close=MOC.get("finger_close"))
if MOC.get("blink"):  # opt-in for single shots ({"blink": true} or {"blink": {"first_s": 1.0}})
    bo = MOC["blink"] if isinstance(MOC["blink"], dict) else {}
    REP["blinks"] = human.add_blinks(rig, NF, FPS, seed=7, first_s=bo.get("first_s"))
rig.rotation_euler = (0, 0, math.radians(float(MOC.get("heading", 0))))
rig.location = Vector(MOC.get("offset", [0, 0, 0]))

# ground the feet: lowest shoe/body point over the clip sits on the floor (10th percentile of per-frame minima)
dg = bpy.context.evaluated_depsgraph_get()
feet = [m for m in meshes if "shoes" in m.name] or [meshes[0]]
mins, feet_xy = [], []
for f in range(1, NF + 1, 2):
    sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
    zs = []
    for m in feet:
        e = m.evaluated_get(dg); mw = e.matrix_world
        zs += [(mw @ v.co).z for v in e.data.vertices]
    mins.append(min(zs))
mins.sort()
ground = mins[len(mins) // 10]
rig.location.z -= ground
REP["ground_fix_m"] = round(-ground, 4)

REP["foot_lock"] = human.foot_lock(rig, NF, FPS) if MOC.get("foot_lock", True) else "off"

# world-space hips path (for camera + lights)
M = Matrix.Translation(rig.location) @ Euler(rig.rotation_euler).to_matrix().to_4x4()
P = [M @ p for p in path]


def hips(f):
    return P[max(0, min(len(P) - 1, f))]


# ---------------------------------------------------------------- set: cyclorama studio, concrete floor, HDRI fill
world = bpy.data.worlds.new("world"); sc.world = world; world.use_nodes = True
wn = world.node_tree.nodes; wl = world.node_tree.links
env = wn.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(A["hdri"])
bg = wn["Background"]; bg.inputs["Strength"].default_value = float(SET.get("hdri_strength", 0.35)) * RIG["hdri"]
wl.new(env.outputs["Color"], bg.inputs["Color"])
mp = wn.new("ShaderNodeMapping"); tc = wn.new("ShaderNodeTexCoord"); wl.new(tc.outputs["Generated"], mp.inputs["Vector"]); wl.new(mp.outputs[0], env.inputs["Vector"])
mp.inputs["Rotation"].default_value[2] = math.radians(float(SET.get("hdri_rotate", 40)))

# set: "studio" = cyclorama (floor bends up into a back wall, no horizon line); "hdri" = the HDRI is the backdrop and a
# textured ground disc fades out into it (radial alpha), so there is no visible floor edge
import bmesh  # noqa: E402
HDRI_MODE = SET.get("mode") == "hdri"
if not HDRI_MODE:
    bm = bmesh.new()
    pts = [(-40.0, 0.0)] + [(16.0 + 3.0 * math.sin(math.radians(90 * k / 12)), 3.0 - 3.0 * math.cos(math.radians(90 * k / 12))) for k in range(13)] + [(19.0, 12.0)]
    rows = []
    for xs in (-30.0, 30.0):
        rows.append([bm.verts.new((xs, y, z)) for y, z in pts])
    for j in range(len(pts) - 1):
        bm.faces.new((rows[0][j], rows[1][j], rows[1][j + 1], rows[0][j + 1]))
    me = bpy.data.meshes.new("cyc"); bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    cyc = bpy.data.objects.new("cyc", me); sc.collection.objects.link(cyc)
    cyc.rotation_euler.z = math.radians(float(SET.get("cyc_rotate", 0)))

else:
    bm = bmesh.new()
    rad = float(SET.get("ground_radius", 9.0)) ; ring = [bm.verts.new((0, 0, 0))]
    c0 = (P[0] + P[-1]) * 0.5 if P else Vector()
    seg = 96
    outer = [bm.verts.new((c0.x + rad * 2.2 * math.cos(2 * math.pi * k / seg), c0.y + rad * 2.2 * math.sin(2 * math.pi * k / seg), 0)) for k in range(seg)]
    ring[0].co = (c0.x, c0.y, 0)
    for k in range(seg):
        bm.faces.new((ring[0], outer[k], outer[(k + 1) % seg]))
    me = bpy.data.meshes.new("ground"); bm.to_mesh(me); bm.free()
    cyc = bpy.data.objects.new("ground", me); sc.collection.objects.link(cyc)
    GROUND_C, GROUND_R = c0, rad
mat = bpy.data.materials.new("concrete"); mat.use_nodes = True
N, L = mat.node_tree.nodes, mat.node_tree.links; bs = N["Principled BSDF"]
tco = N.new("ShaderNodeTexCoord"); mpn = N.new("ShaderNodeMapping"); fs = float(SET.get("floor_scale", 0.33)); mpn.inputs["Scale"].default_value = (fs, fs, fs)
L.new(tco.outputs["Object"], mpn.inputs["Vector"])
def ftex(key, nc=False):
    t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(A["floor"][key])
    if nc:
        t.image.colorspace_settings.name = "Non-Color"
    t.projection = "BOX"; t.projection_blend = 0.3
    L.new(mpn.outputs[0], t.inputs["Vector"]); return t
d = ftex("diff"); r = ftex("rough", True); n = ftex("nor_gl", True)
tint = N.new("ShaderNodeMix"); tint.data_type = "RGBA"; tint.blend_type = "MULTIPLY"; tint.inputs["Factor"].default_value = 1.0
L.new(d.outputs["Color"], tint.inputs[6]); tint.inputs[7].default_value = (*SET.get("floor_tint", [0.55, 0.55, 0.57]), 1)
L.new(tint.outputs[2], bs.inputs["Base Color"])
rr = N.new("ShaderNodeMapRange"); rr.inputs["To Min"].default_value = 0.35; rr.inputs["To Max"].default_value = 0.85
L.new(r.outputs["Color"], rr.inputs["Value"]); L.new(rr.outputs[0], bs.inputs["Roughness"])
nm = N.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.6; L.new(n.outputs["Color"], nm.inputs["Color"]); L.new(nm.outputs[0], bs.inputs["Normal"])
if HDRI_MODE:
    # radial fade: opaque floor near the action, transparent (HDRI ground shows) beyond GROUND_R .. 2.2 x GROUND_R
    tcw = N.new("ShaderNodeNewGeometry"); sub = N.new("ShaderNodeVectorMath"); sub.operation = "DISTANCE"
    L.new(tcw.outputs["Position"], sub.inputs[0]); sub.inputs[1].default_value = (GROUND_C.x, GROUND_C.y, 0.0)
    fade = N.new("ShaderNodeMapRange"); fade.inputs["From Min"].default_value = GROUND_R; fade.inputs["From Max"].default_value = GROUND_R * 2.0
    fade.inputs["To Min"].default_value = 1.0; fade.inputs["To Max"].default_value = 0.0
    L.new(sub.outputs["Value"], fade.inputs["Value"])
    L.new(fade.outputs[0], bs.inputs["Alpha"])
    if hasattr(mat, "blend_method"):
        mat.blend_method = "HASHED"
    tint.inputs[7].default_value = (*SET.get("floor_tint", [0.85, 0.85, 0.85]), 1)
me.materials.append(mat)

# ---------------------------------------------------------------- water: simulated ocean (Ocean modifier), rising flood,
# optional tsunami wave front rolling in toward the action. Set by human_sets "water" (beach, storm_coast, tsunami, flood_street)
WATER = SET.get("water") or {}


def _water():
    c0 = P[0]
    def ocean(name, size, wave, loc):
        bpy.ops.mesh.primitive_plane_add(size=2, location=loc)
        ob = bpy.context.active_object; ob.name = name
        m = ob.modifiers.new("ocean", "OCEAN")
        m.geometry_mode = "GENERATE"; m.size = size / 10.0; m.spatial_size = int(size); m.resolution = 12
        m.wave_scale = float(wave); m.choppiness = 1.2; m.wind_velocity = 8 + 6 * float(wave)
        m.use_foam = True; m.foam_layer_name = "foam"
        m.time = 0.0; m.keyframe_insert("time", frame=1); m.time = NF / FPS; m.keyframe_insert("time", frame=NF)
        return ob
    wmat = bpy.data.materials.new("water"); wmat.use_nodes = True; wn2 = wmat.node_tree.nodes; wb = wn2["Principled BSDF"]
    wb.inputs["Base Color"].default_value = (0.02, 0.07, 0.08, 1); wb.inputs["Roughness"].default_value = 0.04
    for k in ("Transmission Weight", "Transmission"):
        if k in wb.inputs:
            wb.inputs[k].default_value = 0.6; break
    wb.inputs["IOR"].default_value = 1.333
    off = float(WATER.get("offset", 0.0))
    sea = ocean("sea", 80, WATER.get("wave", 1.0), (c0.x, c0.y + off, float(WATER.get("level_from", -0.3))))
    sea.data.materials.append(wmat)
    sea.keyframe_insert("location", frame=1)
    sea.location.z = float(WATER.get("level_to", WATER.get("level_from", -0.3))); sea.keyframe_insert("location", frame=NF)
    if WATER.get("wall"):
        # the wave front: a steep, high swell far behind the action that rolls in and rises over the shot
        wall = ocean("wave_front", 60, max(6.0, float(WATER.get("wave", 4.0)) * 2), (c0.x, c0.y + float(WATER["wall"]), -2.0))
        wall.scale = (1.0, 0.35, 1.0); wall.data.materials.append(wmat)
        wall.keyframe_insert("location", frame=1)
        wall.location = (c0.x, c0.y + float(WATER["wall"]) * 0.35, float(WATER.get("wall_height", 8.0)) * 0.6)
        wall.keyframe_insert("location", frame=NF)
    REP["water"] = {k: WATER[k] for k in WATER}


if WATER:
    try:
        _water()
    except Exception as e:  # water is a layer on top of the set; a failure never stops the shot
        REP["water"] = f"failed: {str(e)[:200]}"
        print("water layer failed:", e)

# ---------------------------------------------------------------- 3-point lighting following the subject (smoothed)
mid = sum((hips(f) for f in range(NF)), Vector()) / NF
follow = bpy.data.objects.new("follow", None); sc.collection.objects.link(follow)
for f in range(0, NF + 2):
    a = sum((hips(g) for g in range(max(0, f - 12), min(len(P), f + 13))), Vector()) / len(range(max(0, f - 12), min(len(P), f + 13)))
    follow.location = (a.x, a.y, 0); follow.keyframe_insert("location", frame=f)


def area(name, loc, energy, size, color, target_z=1.2):
    ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
    ld.shape = "DISK" if size < 1.5 else "RECTANGLE"
    if ld.shape == "RECTANGLE":
        ld.size_y = size * 1.4
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.parent = follow
    ob.location = loc
    tgt = bpy.data.objects.new(name + "_t", None); sc.collection.objects.link(tgt); tgt.parent = follow; tgt.location = (0, 0, target_z)
    c = ob.constraints.new("TRACK_TO"); c.target = tgt; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
    return ob


LS = float(R.get("light_scale", 1.0))
area("key", (-2.6, -2.8, 3.0), 900 * LS * RIG["key"][0], 1.6, RIG["key"][1])
area("fill", (3.2, -2.2, 1.8), 220 * LS * RIG["fill"][0], 3.0, RIG["fill"][1])
area("rim", (1.6, 3.2, 3.2), 1100 * LS * RIG["rim"][0], 1.0, RIG["rim"][1], target_z=1.5)

# ---------------------------------------------------------------- camera: slow push + subtle handheld, DOF on the subject
cd = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
cd.lens = float(CAM.get("lens", 50)); cd.sensor_width = 36
cd.dof.use_dof = True; cd.dof.aperture_fstop = float(CAM.get("fstop", 2.8))
aim = bpy.data.objects.new("aim", None); sc.collection.objects.link(aim)
cd.dof.focus_object = aim
az = math.radians(float(CAM.get("azimuth", -25)))  # 0 = straight down the -Y axis toward the subject's start
dist0, dist1 = float(CAM.get("distance", 6.0)), float(CAM.get("distance_end", 5.2))
hgt = float(CAM.get("height", 1.45))
rnd = random.Random(int(CAM.get("seed", 7)))
ph = [rnd.uniform(0, 6.283) for _ in range(9)]


def hand(t, k):
    """smooth pseudo-random handheld drift (sum of incommensurate sines), unitless ~[-1,1]."""
    return (math.sin(1.3 * t + ph[k]) * 0.55 + math.sin(2.9 * t + ph[k + 3]) * 0.3 + math.sin(6.1 * t + ph[k + 6]) * 0.15)


hand_amt = float(CAM.get("handheld", 1.0))
for f in range(0, NF + 2):
    t = f / FPS; u = min(1.0, max(0.0, (f - 1) / max(1, NF - 1)))
    e = u * u * (3 - 2 * u)
    sc.frame_set(f)
    c = follow.matrix_world.translation.copy()
    look = Vector((c.x, c.y, float(CAM.get("aim_height", 1.0))))
    dist = dist0 + (dist1 - dist0) * e
    base = Vector((c.x + dist * math.sin(az), c.y - dist * math.cos(az), hgt))
    cam.location = base + Vector((hand(t, 0) * 0.012, hand(t, 1) * 0.008, hand(t, 2) * 0.01)) * hand_amt
    dirv = (look - cam.location).normalized()
    rot = dirv.to_track_quat("-Z", "Y").to_euler()
    rot.x += math.radians(0.25 * hand(t, 1) * hand_amt); rot.y += math.radians(0.35 * hand(t, 2) * hand_amt); rot.z += math.radians(0.25 * hand(t, 0) * hand_amt)
    cam.rotation_euler = rot
    cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_euler", frame=f)
    aim.location = (hips(f).x, hips(f).y, 1.35); aim.keyframe_insert("location", frame=f)

# inspection still cameras
if opt["--cam"]:
    f = int(opt["--still"] or NF // 3)
    sc.frame_set(f)
    bn = {"closeup-elbow": "lowerarm01.R", "closeup-knee": "lowerleg01.L", "closeup-hand": "wrist.R", "closeup-hand-back": "wrist.R",
          "closeup-face": "head"}[opt["--cam"]]
    pb = rig.pose.bones[bn]
    jp = rig.matrix_world @ pb.head
    cam.animation_data_clear()
    side = {"closeup-elbow": Vector((1.0, -1.2, 0.15)), "closeup-knee": Vector((-0.9, -1.3, 0.1)),
            "closeup-hand": Vector((0.8, -1.0, 0.2)), "closeup-hand-back": Vector((0.8, -1.0, 0.2)), "closeup-face": Vector((0.25, -1.0, 0.0))}[opt["--cam"]]
    ref = rig.pose.bones["head" if opt["--cam"] == "closeup-face" else "root"]
    turn = rig.matrix_world.to_3x3() @ ref.matrix.to_3x3() @ ref.bone.matrix_local.to_3x3().inverted()
    side = turn @ side
    side.z = abs(side.z) * 0.5 + (0.0 if opt["--cam"] == "closeup-face" else 0.05)
    if opt["--cam"] == "closeup-face":
        jp = rig.matrix_world @ (pb.head + (pb.tail - pb.head) * 0.3)
    cam.location = jp + side.normalized() * (0.75 if opt["--cam"] in ("closeup-hand", "closeup-face") else 1.3)
    cam.rotation_euler = (jp - cam.location).to_track_quat("-Z", "Y").to_euler()
    cd.lens = 70; cd.dof.use_dof = False
    if opt["--cam"] == "closeup-hand-back":
        # square to the back of the right hand: palm normal from the posed knuckles, flipped away from the body midline
        P = lambda n: rig.matrix_world @ rig.pose.bones[n].head
        k2, k5, k3 = P("finger2-1.R"), P("finger5-1.R"), P("finger3-1.R")
        fwd = (rig.matrix_world @ rig.pose.bones["finger3-1.R"].tail) - k3
        nrm = fwd.cross(k2 - k5).normalized()
        mid = rig.matrix_world @ rig.pose.bones["root"].head
        if nrm.dot(Vector((mid.x - k3.x, mid.y - k3.y, 0.0))) > 0:
            nrm = -nrm
        tip = rig.matrix_world @ rig.pose.bones["finger3-3.R"].tail
        jp = (k3 + tip) * 0.5 * 0.6 + k3 * 0.4
        cam.location = jp + nrm * 0.42 + Vector((0, 0, 0.03))
        cam.rotation_euler = (jp - cam.location).to_track_quat("-Z", "Y").to_euler()

# ---------------------------------------------------------------- QA: foot slide + framing (--measure 1: report, no render)
def measure():
    from bpy_extras.object_utils import world_to_camera_view
    shoes = [m for m in meshes if "shoes" in m.name]
    q = {"foot_slide_cm": {}, "frame_min_y": 1.0, "frame_max_y": 0.0, "frame_min_x": 1.0, "frame_max_x": 0.0}
    side0 = [v.co.x for v in shoes[0].data.vertices] if shoes else []
    prev = None; sl = {1: [], -1: []}
    for f in range(1, NF + 1):
        sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        if shoes:
            e = shoes[0].evaluated_get(dg); mw = e.matrix_world; cur = [mw @ v.co for v in e.data.vertices]
            if prev:
                for sg in (1, -1):
                    pl = [i for i, x in enumerate(side0) if x * sg > 0 and prev[i].z < 0.012 and cur[i].z < 0.012]
                    if pl:
                        sl[sg].append(min(math.hypot(cur[i].x - prev[i].x, cur[i].y - prev[i].y) for i in pl))
                        if os.environ.get("MS_QA_DEBUG") and sl[sg][-1] > 0.008:
                            print("SLIDE", f, "L" if sg > 0 else "R", round(100 * sl[sg][-1], 2), len(pl))
            prev = cur
        for m in meshes[:1] + shoes:
            e = m.evaluated_get(dg); mw = e.matrix_world
            vs = e.data.vertices
            for vi in range(0, len(vs), 25):
                c = world_to_camera_view(sc, cam, mw @ vs[vi].co)
                q["frame_min_y"] = min(q["frame_min_y"], c.y); q["frame_max_y"] = max(q["frame_max_y"], c.y)
                q["frame_min_x"] = min(q["frame_min_x"], c.x); q["frame_max_x"] = max(q["frame_max_x"], c.x)
    q["camera_safety"] = camera_safety()
    for sg, k in ((1, "L"), (-1, "R")):
        v = sorted(sl[sg])
        q["foot_slide_cm"][k] = {"planted_frames": len(v), "median": round(100 * v[len(v) // 2], 2) if v else None,
                                 "p90": round(100 * v[int(len(v) * 0.9)], 2) if v else None, "max": round(100 * v[-1], 2) if v else None}
    for k in ("frame_min_y", "frame_max_y", "frame_min_x", "frame_max_x"):
        q[k] = round(q[k], 3)
    return q


def camera_safety(min_head=0.35):
    """Per frame: camera distance to the head bone and an inside-mesh test (ray parity on every character mesh).
    Flags frames where the camera is closer than min_head to a head, or inside a body/cloth mesh."""
    flags, dmin = [], 9e9
    for f in range(1, NF + 1):
        sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        cpos = cam.matrix_world.translation
        hd = (rig.matrix_world @ rig.pose.bones["head"].head - cpos).length
        dmin = min(dmin, hd)
        inside = []
        for m in meshes:
            e = m.evaluated_get(dg); inv = e.matrix_world.inverted(); o = inv @ cpos; hits, start = 0, o.copy()
            for _ in range(64):
                ok, loc, nrm, idx = e.ray_cast(start, Vector((0, 0, 1)))
                if not ok:
                    break
                hits += 1; start = loc + Vector((0, 0, 1e-4))
            if hits % 2 == 1:
                inside.append(m.name)
        if hd < min_head or inside:
            flags.append({"frame": f, "head_m": round(hd, 3), "inside": inside})
    return {"min_head_m": round(dmin, 3), "flagged": flags[:20], "ok": not flags}


if opt["--measure"]:
    REP["qa"] = measure(); REP["cycle"] = rig.get("cycle")
    print("HUMAN_QA", json.dumps(REP["qa"]), REP["cycle"], REP["foot_lock"])
    sys.exit(0)

# ---------------------------------------------------------------- render settings
scale = float(opt["--scale"] or R.get("scale", 1.0))
sc.render.resolution_x, sc.render.resolution_y = W, Hh
sc.render.resolution_percentage = int(round(scale * 100))
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGB"
sc.view_settings.view_transform = "AgX" if "AgX" in [x.identifier for x in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
try:
    sc.view_settings.look = R.get("look", "AgX - Medium High Contrast")
except Exception:
    pass
sc.view_settings.exposure = float(R.get("exposure", 0.0)) + RIG.get("exposure", 0.0)
stage = opt["--stage"]
if stage == "workbench":
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"; sc.display.shading.color_type = "MATERIAL"
    sc.display.shading.show_shadows = True; sc.display.shading.show_cavity = True
    sc.view_settings.view_transform = "Standard"
elif stage == "eevee":
    sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE"
    ee = sc.eevee
    ee.taa_render_samples = int(R.get("eevee_samples", 32))
    for k, v in (("use_shadows", True), ("use_raytracing", True), ("use_gtao", True)):
        if hasattr(ee, k):
            setattr(ee, k, v)
    sc.render.use_motion_blur = True
else:
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    cy.samples = int(opt["--samples"] or R.get("samples", 96))
    cy.use_adaptive_sampling = True; cy.adaptive_threshold = float(R.get("noise_threshold", 0.02))
    cy.max_bounces = 8; cy.diffuse_bounces = 3; cy.glossy_bounces = 3; cy.transmission_bounces = 4
    cy.transparent_max_bounces = 24
    cy.caustics_reflective = False; cy.caustics_refractive = False
    cy.blur_glossy = 1.0
    import _cycles
    REP["oidn"] = bool(getattr(_cycles, "with_openimagedenoise", False))
    cy.use_denoising = REP["oidn"]
    if REP["oidn"]:
        cy.denoiser = "OPENIMAGEDENOISE"; cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        if hasattr(cy, "denoising_prefilter"):
            cy.denoising_prefilter = "ACCURATE"
    sc.render.use_motion_blur = not opt["--cam"]
    sc.render.motion_blur_shutter = float(R.get("shutter", 0.5))
    sc.render.use_persistent_data = True
    cy.film_exposure = 1.0
sc.render.film_transparent = False

REP.update({"clip": MOC.get("clip"), "start_s": MOC.get("start"), "fps": FPS, "frames": NF, "stage": stage,
            "size": [int(W * scale), int(Hh * scale)], "samples": getattr(sc.cycles, "samples", None) if stage == "cycles" else None,
            "build_s": round(time.time() - t0, 1)})
os.makedirs(OUT, exist_ok=True)

if opt["--cam"]:
    sc.render.filepath = os.path.join(OUT, f"{opt['--cam']}.png")
    bpy.ops.render.render(write_still=True)
else:
    a, b = 1, NF
    if opt["--range"]:
        a, b = [int(x) for x in opt["--range"].split("-")]
    for f in range(a, b + 1, int(opt["--every"])):
        sc.frame_set(f)
        sc.render.filepath = os.path.join(OUT, f"f_{f:04d}.png")
        bpy.ops.render.render(write_still=True)
REP["render_s"] = round(time.time() - t0 - REP["build_s"], 1)
if opt["--report"]:
    json.dump(REP, open(opt["--report"], "w"), indent=1)
print("HUMAN_SHOT", json.dumps(REP))
