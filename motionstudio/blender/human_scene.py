"""One shot of a script-driven human scene (runs inside Blender): several characters, each acting its own actions.

    blender -b -P human_scene.py -- shot.json assets.json OUT_DIR [--range A-B] [--every N] [--measure 1]
                                                         [--samples N] [--scale S] [--report r.json]

shot.json (written by motionstudio/human/render_spec.py):
  {"id", "fps", "seconds", "size", "set": {"preset", "mood"}, "render": {...},
   "characters": [{"id", "human": {build spec}, "segments": [{"clip","start","seconds","cycle","arms_out"}],
                   "mark": [x, y], "direction": "toward|away|left|right|none", "face": [x, y] | null}],
   "camera": {"size": "wide|full|medium|close", "lens", "move", "angle", "subject", "azimuth", "min_m"}}
assets.json: {"makehuman", "system", "hdri", "floor", "bvh": {clip: path}, "licences"}

Camera framing comes from the shot size (wide/full = whole body with room, medium = waist up, close = head and
shoulders) and the lens; afterwards camera_safety() checks every frame (never inside a mesh, never closer than
max(0.35 m, the size's minimum) to any head, subject in frame) and pulls the camera back until it passes.
Frames: OUT_DIR/f_####.png. --measure 1 prints HUMAN_SCENE_QA and exits without rendering.
"""
import json, math, os, random, sys, time

import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import human  # noqa: E402
import human_sets  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
SHOT, ASSETS, OUT = argv[0], argv[1], argv[2]
opt = {"--range": None, "--every": "1", "--measure": None, "--samples": None, "--scale": None, "--report": None, "--stage": "cycles"}
i = 3
while i < len(argv):
    opt[argv[i]] = argv[i + 1]; i += 2
S = json.load(open(SHOT)); A = json.load(open(ASSETS))
FPS = int(S.get("fps", 24)); SECS = float(S["seconds"]); NF = int(round(SECS * FPS))
W, Hh = S.get("size", [1920, 1080]); R = S.get("render", {}); CAM = S.get("camera", {})
SET = human_sets.resolve(S.get("set", {})); RIG = human_sets.rig(SET)
t0 = time.time()
REP = {"shot": S.get("id"), "characters": []}

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = NF

HEADING = {"toward": 0.0, "right": 90.0, "away": 180.0, "left": -90.0}


def facing(rig, f=1):
    """Current horizontal facing (unit XY) of a posed rig: perpendicular to the hip line, pointing forward."""
    sc.frame_set(f)
    pb = rig.pose.bones
    l = rig.matrix_world @ pb["upperleg01.L"].head; r = rig.matrix_world @ pb["upperleg01.R"].head
    lat = Vector((l.x - r.x, l.y - r.y, 0)).normalized()
    fwd = lat.cross(Vector((0, 0, 1)))  # (character's left) x up = forward
    return Vector((fwd.x, fwd.y, 0)).normalized()


def angle_of(v):
    return math.degrees(math.atan2(v.y, v.x))


# ---------------------------------------------------------------- characters
chars = []
for k, c in enumerate(S["characters"]):
    rig, meshes, rep = human.build(c["human"], A, name=f"c{c['id']}")
    segs = c["segments"]
    path = human.retarget_sequence(rig, segs, A["bvh"], FPS, blend_s=0.3, hand_pose="relaxed",
                                   hand_seed=json.dumps(c["human"], sort_keys=True))
    blinks = human.add_blinks(rig, NF, FPS, seed=k + 1) if S.get("blink", True) else []
    mark = Vector((*c.get("mark", [0.0, 0.0]), 0.0))
    # orient: a travelling clip turns so its travel goes the asked direction; a standing clip turns its body
    disp = Vector((path[-1].x - path[0].x, path[-1].y - path[0].y, 0)) if path else Vector()
    rig.rotation_euler = (0, 0, 0); rig.location = (0, 0, 0)
    bpy.context.view_layer.update()
    cur = disp.normalized() if disp.length > 0.6 else facing(rig)
    d = c.get("direction", "none")
    if c.get("face"):
        want = Vector((c["face"][0] - mark.x, c["face"][1] - mark.y, 0)).normalized()
        target = angle_of(want)
    elif d in HEADING:
        target = -90.0 + HEADING[d]  # 'toward' = facing -Y (the camera side)
    else:
        target = -90.0 + float(c.get("heading", 0.0))
    rot = math.radians(target - angle_of(cur))
    rig.rotation_euler = (0, 0, rot)
    # a travelling character's mark is where it is in the middle of the shot
    Mz = Matrix.Rotation(rot, 4, "Z")
    pm = Mz @ path[len(path) // 2] if disp.length > 0.6 else Mz @ path[0]
    rig.location = Vector((mark.x - pm.x, mark.y - pm.y, 0))
    bpy.context.view_layer.update()
    # ground the feet (10th percentile of per-frame minima)
    feet = [m for m in meshes if "shoes" in m.name] or [meshes[0]]
    mins = []
    for f in range(1, NF + 1, 3):
        sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        zs = []
        for m in feet:
            e = m.evaluated_get(dg); mw = e.matrix_world
            vs = e.data.vertices; zs += [(mw @ vs[j].co).z for j in range(0, len(vs), 7)]
        mins.append(min(zs))
    mins.sort(); rig.location.z -= mins[len(mins) // 10]
    fl = human.foot_lock(rig, NF, FPS)
    M = Matrix.Translation(rig.location) @ Euler(rig.rotation_euler).to_matrix().to_4x4()
    P = [M @ p for p in path]
    chars.append({"id": c["id"], "rig": rig, "meshes": meshes, "P": P, "height": max(v.co.z for v in meshes[0].data.vertices)})
    REP["characters"].append({"id": c["id"], "segments": segs, "heading_deg": round(math.degrees(rot), 1), "foot_lock": fl,
                              "assets": rep.get("assets"), "recolour": rep.get("recolour"), "macro": rep.get("macro"), "blinks": blinks})

# a plain procedural seat under anyone who sits (sit / stand_up takes need one; no external prop asset)
for c, cs in zip(chars, S["characters"]):
    if not any(sg.get("seat") for sg in cs["segments"]):
        continue
    zs = []
    for f in range(1, NF + 1, 2):
        sc.frame_set(f); zs.append((c["rig"].matrix_world @ c["rig"].pose.bones["root"].head).copy())
    low = min(zs, key=lambda v: v.z)
    fwd = facing(c["rig"], zs.index(low) * 2 + 1)
    seat_h = max(0.38, low.z - 0.13)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(low.x - fwd.x * 0.08, low.y - fwd.y * 0.08, seat_h / 2))
    stool = bpy.context.active_object; stool.name = f"seat_{c['id']}"; stool.scale = (0.44, 0.44, seat_h)
    sm = bpy.data.materials.new("seat"); sm.use_nodes = True
    sm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.08, 0.07, 0.065, 1)
    sm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
    stool.data.materials.append(sm)
    bev = stool.modifiers.new("bevel", "BEVEL"); bev.width = 0.02; bev.segments = 3
    REP.setdefault("props", []).append({"seat": c["id"], "height_m": round(seat_h, 2)})

byid = {c["id"]: c for c in chars}
subj = byid.get(CAM.get("subject")) or chars[0]


def hips(c, f):
    return c["P"][max(0, min(len(c["P"]) - 1, f))]


def head(c, f=None):
    if f is not None:
        sc.frame_set(f)
    return c["rig"].matrix_world @ c["rig"].pose.bones["head"].head


# ---------------------------------------------------------------- set
world = bpy.data.worlds.new("world"); sc.world = world; world.use_nodes = True
wn = world.node_tree.nodes; wl = world.node_tree.links
env = wn.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(A["hdri"])
bg = wn["Background"]; bg.inputs["Strength"].default_value = float(SET.get("hdri_strength", 0.35)) * RIG["hdri"]
wl.new(env.outputs["Color"], bg.inputs["Color"])
mp = wn.new("ShaderNodeMapping"); tc = wn.new("ShaderNodeTexCoord"); wl.new(tc.outputs["Generated"], mp.inputs["Vector"]); wl.new(mp.outputs[0], env.inputs["Vector"])
mp.inputs["Rotation"].default_value[2] = math.radians(float(SET.get("hdri_rotate", 40)))
import bmesh  # noqa: E402
allP = [p for c in chars for p in c["P"]]
c0 = sum(allP, Vector()) / len(allP); c0.z = 0
if SET.get("mode") == "hdri":
    rad = float(SET.get("ground_radius", 9.0))
    bm = bmesh.new(); ctr = bm.verts.new((c0.x, c0.y, 0)); seg = 96
    outer = [bm.verts.new((c0.x + rad * 2.2 * math.cos(2 * math.pi * k / seg), c0.y + rad * 2.2 * math.sin(2 * math.pi * k / seg), 0)) for k in range(seg)]
    for k in range(seg):
        bm.faces.new((ctr, outer[k], outer[(k + 1) % seg]))
    me = bpy.data.meshes.new("ground"); bm.to_mesh(me); bm.free()
else:
    rad = 0
    bm = bmesh.new()
    pts = [(-40.0, 0.0)] + [(16.0 + 3.0 * math.sin(math.radians(90 * k / 12)), 3.0 - 3.0 * math.cos(math.radians(90 * k / 12))) for k in range(13)] + [(19.0, 12.0)]
    rows = [[bm.verts.new((c0.x + xs, c0.y + y, z)) for y, z in pts] for xs in (-30.0, 30.0)]
    for j in range(len(pts) - 1):
        bm.faces.new((rows[0][j], rows[1][j], rows[1][j + 1], rows[0][j + 1]))
    me = bpy.data.meshes.new("cyc"); bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
ground = bpy.data.objects.new("ground", me); sc.collection.objects.link(ground)
mat = bpy.data.materials.new("floor"); mat.use_nodes = True
N, L = mat.node_tree.nodes, mat.node_tree.links; bs = N["Principled BSDF"]
tco = N.new("ShaderNodeTexCoord"); mpn = N.new("ShaderNodeMapping"); fs = float(SET.get("floor_scale", 0.33)); mpn.inputs["Scale"].default_value = (fs, fs, fs)
L.new(tco.outputs["Object"], mpn.inputs["Vector"])


def ftex(key, nc=False):
    t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(A["floor"][key])
    if nc:
        t.image.colorspace_settings.name = "Non-Color"
    t.projection = "BOX"; t.projection_blend = 0.3
    L.new(mpn.outputs[0], t.inputs["Vector"]); return t


d_ = ftex("diff"); r_ = ftex("rough", True); n_ = ftex("nor_gl", True)
tint = N.new("ShaderNodeMix"); tint.data_type = "RGBA"; tint.blend_type = "MULTIPLY"; tint.inputs["Factor"].default_value = 1.0
L.new(d_.outputs["Color"], tint.inputs[6]); tint.inputs[7].default_value = (*SET.get("floor_tint", [0.85, 0.85, 0.85] if rad else [0.4, 0.4, 0.42]), 1)
L.new(tint.outputs[2], bs.inputs["Base Color"])
rr = N.new("ShaderNodeMapRange"); rr.inputs["To Min"].default_value = 0.35; rr.inputs["To Max"].default_value = 0.85
L.new(r_.outputs["Color"], rr.inputs["Value"]); L.new(rr.outputs[0], bs.inputs["Roughness"])
nm = N.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.6; L.new(n_.outputs["Color"], nm.inputs["Color"]); L.new(nm.outputs[0], bs.inputs["Normal"])
if rad:
    geo = N.new("ShaderNodeNewGeometry"); dist = N.new("ShaderNodeVectorMath"); dist.operation = "DISTANCE"
    L.new(geo.outputs["Position"], dist.inputs[0]); dist.inputs[1].default_value = (c0.x, c0.y, 0.0)
    fade = N.new("ShaderNodeMapRange"); fade.inputs["From Min"].default_value = rad; fade.inputs["From Max"].default_value = rad * 2.0
    fade.inputs["To Min"].default_value = 1.0; fade.inputs["To Max"].default_value = 0.0
    L.new(dist.outputs["Value"], fade.inputs["Value"]); L.new(fade.outputs[0], bs.inputs["Alpha"])
    if hasattr(mat, "blend_method"):
        mat.blend_method = "HASHED"
me.materials.append(mat)

# ---------------------------------------------------------------- lights follow the group centre (smoothed)
follow = bpy.data.objects.new("follow", None); sc.collection.objects.link(follow)
for f in range(0, NF + 2):
    pts_ = [hips(c, g) for c in chars for g in range(max(0, f - 12), f + 13)]
    a = sum(pts_, Vector()) / len(pts_)
    follow.location = (a.x, a.y, 0); follow.keyframe_insert("location", frame=f)


def area(name, loc, energy, size, color, target_z=1.2):
    ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
    ld.shape = "DISK" if size < 1.5 else "RECTANGLE"
    if ld.shape == "RECTANGLE":
        ld.size_y = size * 1.4
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.parent = follow; ob.location = loc
    tgt = bpy.data.objects.new(name + "_t", None); sc.collection.objects.link(tgt); tgt.parent = follow; tgt.location = (0, 0, target_z)
    cns = ob.constraints.new("TRACK_TO"); cns.target = tgt; cns.track_axis = "TRACK_NEGATIVE_Z"; cns.up_axis = "UP_Y"


LS = float(R.get("light_scale", 1.0)) * (1.0 + 0.25 * (len(chars) - 1))
area("key", (-2.6, -2.8, 3.0), 900 * LS * RIG["key"][0], 1.6, RIG["key"][1])
area("fill", (3.2, -2.2, 1.8), 220 * LS * RIG["fill"][0], 3.0, RIG["fill"][1])
area("rim", (1.6, 3.2, 3.2), 1100 * LS * RIG["rim"][0], 1.0, RIG["rim"][1], target_z=1.5)

# ---------------------------------------------------------------- camera from size / lens / move / angle
SIZE = CAM.get("size", "full")
VIEW_H = {"wide": 4.4, "full": 2.6, "medium": 1.15, "close": 0.5}   # metres of the subject visible top to bottom
AIM_FR = {"wide": 0.50, "full": 0.52, "medium": 0.80, "close": 0.93}  # aim point as a fraction of standing height
MIN_M = {"wide": 6.0, "full": 3.6, "medium": 1.8, "close": 0.9}
lens = float(CAM.get("lens", {"wide": 28, "full": 35, "medium": 50, "close": 70}[SIZE]))
cd = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
cd.lens = lens; cd.sensor_width = 36; cd.sensor_fit = "HORIZONTAL"
sens_h = 36.0 * Hh / W
vfov = 2 * math.atan(sens_h / 2 / lens)
Hs = subj["height"]
group = SIZE in ("wide", "full") or (SIZE == "medium" and len(chars) > 1)


def travel_extent():
    """horizontal spread the frame must hold: the subject's (or group's) path plus a body width."""
    pts_ = [p for c in (chars if group else [subj]) for p in c["P"]]
    xs = [p.x for p in pts_]; ys = [p.y for p in pts_]
    return max(max(xs) - min(xs), max(ys) - min(ys)) + 0.8


hfov = 2 * math.atan(18.0 / lens)
base_d = max(VIEW_H[SIZE] / 2 / math.tan(vfov / 2), (travel_extent() if SIZE in ("wide", "full") else 0) / 2 / math.tan(hfov / 2) * 1.1,
             float(CAM.get("min_m", MIN_M[SIZE])), 0.35 + 0.3)
az0 = math.radians(float(CAM.get("azimuth", -15)))
ang = CAM.get("angle", "eye")
move = CAM.get("move", "static")
rnd = random.Random(7)
aim = bpy.data.objects.new("aim", None); sc.collection.objects.link(aim)
cd.dof.use_dof = SIZE in ("medium", "close"); cd.dof.aperture_fstop = 2.8; cd.dof.focus_object = aim


def aim_point(f):
    if group:
        pts_ = [hips(c, g) for c in chars for g in range(max(0, f - 18), f + 19)]
    else:
        pts_ = [hips(subj, g) for g in range(max(0, f - 18), f + 19)]
    a = sum(pts_, Vector()) / len(pts_)
    return Vector((a.x, a.y, Hs * AIM_FR[SIZE]))


def place(dist_k):
    for f in range(0, NF + 2):
        t = f / max(1, NF)
        dd = base_d * dist_k
        az = az0; hgt_off = 0.0
        if move == "push":
            dd *= 1.0 - 0.12 * t
        elif move == "dolly":
            az += math.radians(-10 + 20 * t)
        elif move == "orbit":
            az += math.radians(-20 + 40 * t)
        elif move == "crane":
            hgt_off = 0.9 * t
        a = aim_point(0 if move == "static" and not group else f) if move != "pan" else aim_point(f)
        if move == "static":
            a = aim_point(NF // 2)
        eye = a.z + {"eye": 0.0, "low": -0.6 * a.z, "high": 0.9}.get(ang, 0.0) + hgt_off
        loc = Vector((a.x + dd * math.sin(az), a.y - dd * math.cos(az), max(0.25, eye)))
        cam.location = loc
        cam.rotation_euler = (a - loc).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_euler", frame=f)
        aim.location = a; aim.keyframe_insert("location", frame=f)


def camera_safety(step=2):
    """Every `step` frames: camera not inside any character mesh (ray parity), >= max(0.35, min) m from every head,
    and the subject's head and (for wide/full) feet inside the frame. Returns a dict with ok + flagged frames."""
    from bpy_extras.object_utils import world_to_camera_view
    min_head = max(0.35, min(float(CAM.get("min_m", MIN_M[SIZE])), 0.9 if SIZE == "close" else 99) * 0.9)
    flags = []; dmin = 1e9
    meshes = [m for c in chars for m in c["meshes"]]
    for f in range(1, NF + 1, step):
        sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        cpos = cam.matrix_world.translation
        hd = min((cpos - head(c)).length for c in chars); dmin = min(dmin, hd)
        inside = []
        for m in meshes:
            e = m.evaluated_get(dg); o = e.matrix_world.inverted() @ cpos; hits, st = 0, o.copy()
            for _ in range(32):
                ok, loc, nrm, idx = e.ray_cast(st, Vector((0, 0, 1)))
                if not ok:
                    break
                hits += 1; st = loc + Vector((0, 0, 1e-4))
            if hits % 2 == 1:
                inside.append(m.name)
        out = []
        hp = world_to_camera_view(sc, cam, head(subj) + Vector((0, 0, 0.12)))
        if not (0.0 < hp.x < 1.0 and 0.0 < hp.y < 1.0 and hp.z > 0):
            out.append("head out of frame")
        if SIZE in ("wide", "full"):
            ft_ = world_to_camera_view(sc, cam, Vector((hips(subj, f).x, hips(subj, f).y, 0.0)))
            if not (0.0 < ft_.x < 1.0 and 0.0 < ft_.y < 1.0):
                out.append("feet out of frame")
        if hd < min_head or inside or out:
            flags.append({"frame": f, "head_m": round(hd, 3), "inside": inside, "frame_issues": out})
    return {"min_head_m": round(dmin, 3), "min_allowed_m": round(min_head, 3), "flagged": flags[:12], "ok": not flags}


kd = 1.0
for attempt in range(8):
    cam.animation_data_clear(); aim.animation_data_clear()
    place(kd)
    safe = camera_safety()
    if safe["ok"]:
        break
    kd *= 1.15
REP["camera"] = {"size": SIZE, "lens": lens, "move": move, "angle": ang, "distance_m": round(base_d * kd, 2), "pullbacks": attempt,
                 "safety": safe}

if opt["--measure"]:
    print("HUMAN_SCENE_QA", json.dumps(REP))
    sys.exit(0)

# ---------------------------------------------------------------- water (human_sets "water": beach, storm_coast, tsunami,
# flood_street): a simulated ocean (Ocean modifier) at the set's level, rising over the shot for a flood, and for a
# tsunami a high wave front placed BEHIND the action as the camera sees it, rolling in over the shot
WATER = SET.get("water") or {}


def _water():
    ctr = sum(allP, Vector()) / max(1, len(allP)); ctr.z = 0.0
    sc.frame_set(1); cpos = cam.matrix_world.translation.copy(); cpos.z = 0.0
    away = (ctr - cpos); away = away.normalized() if away.length > 1e-3 else Vector((0, 1, 0))

    def ocean(name, size, wave, loc):
        me_ = bpy.data.meshes.new(name); bm_ = bmesh.new(); bmesh.ops.create_grid(bm_, x_segments=1, y_segments=1, size=1.0)
        bm_.to_mesh(me_); bm_.free(); ob = bpy.data.objects.new(name, me_); sc.collection.objects.link(ob); ob.location = loc
        m = ob.modifiers.new("ocean", "OCEAN")
        m.geometry_mode = "GENERATE"; m.size = 1.0; m.spatial_size = int(size); m.resolution = 14
        m.wave_scale = float(wave); m.choppiness = 1.3; m.wind_velocity = 8 + 6 * float(wave)
        m.time = 0.0; ob.keyframe_insert('modifiers["ocean"].time', frame=1)
        m.time = NF / FPS; ob.keyframe_insert('modifiers["ocean"].time', frame=NF)
        return ob
    wmat = bpy.data.materials.new("water"); wmat.use_nodes = True; wb = wmat.node_tree.nodes["Principled BSDF"]
    wb.inputs["Base Color"].default_value = (0.03, 0.09, 0.10, 1); wb.inputs["Roughness"].default_value = 0.05
    for k in ("Transmission Weight", "Transmission"):
        if k in wb.inputs:
            wb.inputs[k].default_value = 0.5; break
    wb.inputs["IOR"].default_value = 1.333
    off = float(WATER.get("offset", 0.0))
    lo, hi = float(WATER.get("level_from", -0.3)), float(WATER.get("level_to", WATER.get("level_from", -0.3)))
    sea = ocean("sea", 120, WATER.get("wave", 1.0), (ctr + away * off).to_tuple()[:2] + (lo,))
    sea.data.materials.append(wmat)
    sea.keyframe_insert("location", frame=1); sea.location.z = hi; sea.keyframe_insert("location", frame=NF)
    if WATER.get("wall"):
        d0, h = float(WATER["wall"]), float(WATER.get("wall_height", 8.0))
        wall = ocean("wave_front", 80, max(8.0, float(WATER.get("wave", 4.0)) * 2.5), (ctr + away * d0).to_tuple()[:2] + (-1.0,))
        wall.data.materials.append(wmat)
        wall.keyframe_insert("location", frame=1)
        end = ctr + away * (d0 * 0.4); wall.location = (end.x, end.y, h * 0.5); wall.keyframe_insert("location", frame=NF)
    REP["water"] = dict(WATER)


if WATER:
    try:
        _water()
    except Exception as e:  # a layer on top of the set: a failure never stops the shot
        REP["water"] = f"failed: {str(e)[:200]}"
        print("water layer failed:", e)

# ---------------------------------------------------------------- render
scale = float(opt["--scale"] or R.get("scale", 1.0))
sc.render.resolution_x, sc.render.resolution_y = W, Hh
sc.render.resolution_percentage = int(round(scale * 100))
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGB"
sc.view_settings.view_transform = "AgX" if "AgX" in [x.identifier for x in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
try:
    sc.view_settings.look = R.get("look", "AgX - Medium High Contrast")
except Exception:
    pass
sc.view_settings.exposure = float(R.get("exposure", -0.4)) + RIG.get("exposure", 0.0)
sc.render.engine = "CYCLES"
cy = sc.cycles; cy.device = "CPU"
cy.samples = int(opt["--samples"] or R.get("samples", 48))
cy.use_adaptive_sampling = True; cy.adaptive_threshold = float(R.get("noise_threshold", 0.02))
cy.max_bounces = 8; cy.diffuse_bounces = 3; cy.glossy_bounces = 3; cy.transmission_bounces = 4; cy.transparent_max_bounces = 24
cy.caustics_reflective = False; cy.caustics_refractive = False; cy.blur_glossy = 1.0
import _cycles  # noqa: E402
REP["oidn"] = bool(getattr(_cycles, "with_openimagedenoise", False))
cy.use_denoising = REP["oidn"]
if REP["oidn"]:
    cy.denoiser = "OPENIMAGEDENOISE"; cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = float(R.get("shutter", 0.5))
sc.render.use_persistent_data = True
os.makedirs(OUT, exist_ok=True)
a_, b_ = 1, NF
if opt["--range"]:
    a_, b_ = [int(x) for x in opt["--range"].split("-")]
tr = time.time()
for f in range(a_, b_ + 1, int(opt["--every"])):
    sc.frame_set(f)
    sc.render.filepath = os.path.join(OUT, f"f_{f:04d}.png")
    bpy.ops.render.render(write_still=True)
REP["build_s"] = round(tr - t0, 1); REP["render_s"] = round(time.time() - tr, 1)
if opt["--report"]:
    json.dump(REP, open(opt["--report"], "w"), indent=1)
print("HUMAN_SCENE", json.dumps(REP))
