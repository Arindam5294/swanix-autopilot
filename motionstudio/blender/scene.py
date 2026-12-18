"""Blender headless engine (opt-in, CPU). Builds a scene from the FX brief and renders PNG frames with Cycles.

    blender -b --factory-startup -P motionstudio/blender/scene.py -- spec.json out_dir/

Two stages, picked from the brief:
  * "stage": "storm-road" (or any brief with "character" / "fx"): the hero stage. MakeHuman CC0 character,
    camera shake (Camera Shakify CC0 data), afterimage trail, lightning, footfall sparks, Voronoi glass shatter
    (cleaned with PyMeshFix + PyMeshLab), slow motion, wet road, haze + glow, AgX grade, motion blur.
  * otherwise the classic physics stage (shatter / collapse / crates with Bullet), now slower, cleaner and
    with Voronoi shards when fracture pieces are available. A shatter with "engine": "physika" uses a take
    baked by Physika outside Blender (physika_bake.py, opt-in); if that bake is missing it falls back to Bullet.
Run-time assets (CC0 MakeHuman data, Camera Shakify shake data, fracture pieces) are prepared by
setup_tools.py / fracture.py and passed in spec["_assets"]. Blender is GPL; this script only drives it."""
import json, math, os, random, sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fxlib as fx  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
spec = json.load(open(argv[0]))
out = argv[1].rstrip("/") + "/"
bl = spec.get("blender", {})
fps = int(bl.get("fps", 24))
W, H = spec.get("size", [1080, 1920])
frames = max(1, int(round(min(spec.get("duration", 3), bl.get("max_seconds", 6)) * fps)))
rnd = random.Random(spec.get("seed", 7))
A = spec.get("_assets", {})
REPORT = {}

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = fps
sc.frame_start, sc.frame_end = 1, frames
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = out + "f_"
oidn = fx.quality(sc, bl, W, H)
REPORT["blender"] = bpy.app.version_string
REPORT["denoiser"] = "OpenImageDenoise" if sc.cycles.use_denoising else "none in this Blender build (external OIDN / ffmpeg pass)"
AUX = (out + "aux/") if (not sc.cycles.use_denoising and bl.get("denoise", True) and bl.get("external_denoise", True)) else None
story = fx.story_clock(frames, fps, spec.get("slowmo"))
fxo = spec.get("fx") or {}
coll = bpy.data.collections.new("fx"); sc.collection.children.link(coll)


def story_at(out_s):
    return story[min(len(story) - 1, max(0, int(round(out_s * fps))))]


def track_camera(cam, tgt, keys, anchor):
    """keys: [{"t": out_s, "off": [x,y,z], "aim": [x,y,z], "lens": mm}] relative to anchor(frame) -> Vector.
    Catmull-Rom between keys, keyed every frame so the camera rides with the hero."""
    def interp(t, field, default):
        ks = keys
        if t <= ks[0]["t"]:
            return Vector(ks[0].get(field, default))
        for a, b in zip(ks, ks[1:]):
            if a["t"] <= t <= b["t"]:
                u = fx.smooth(a["t"], b["t"], t)
                return Vector(a.get(field, default)).lerp(Vector(b.get(field, default)), u)
        return Vector(ks[-1].get(field, default))
    for i in range(frames):
        f = i + 1; t = i / fps; base = anchor(f)
        cam.location = base + interp(t, "off", (2, -5, 0.5)); cam.keyframe_insert("location", frame=f)
        tgt.location = base + interp(t, "aim", (0, 0, 1.2)); tgt.keyframe_insert("location", frame=f)
        lens = None
        for a, b in zip(keys, keys[1:]):
            if a["t"] <= t <= b["t"]:
                lens = a.get("lens", 30) + (b.get("lens", 30) - a.get("lens", 30)) * fx.smooth(a["t"], b["t"], t)
        cam.data.lens = lens or keys[-1].get("lens", 30); cam.data.keyframe_insert("lens", frame=f)


def hero():
    import character
    bg = fx.stage_storm_road(sc, spec.get("set", {}))
    ch = spec.get("character")
    rig = body = None
    path = [(0, 0, 0)] * frames
    if ch:
        if not A.get("makehuman"):
            raise RuntimeError("character asked for but MakeHuman CC0 assets were not fetched (setup_tools.py)")
        rig, body = character.build(ch, A["makehuman"])
        path = character.animate(rig, ch, story, fps, start=tuple(ch.get("start", (0, 6))))
        REPORT["character"] = f"MakeHuman CC0 base mesh + {ch.get('body', 'male')}/{ch.get('build', 'athletic')} targets, style {ch.get('style', 'neon')}, action {ch.get('action', 'run')}"
    follow = bpy.data.objects.new("follow", None); sc.collection.objects.link(follow)
    for i, p in enumerate(path):
        follow.location = (p[0], p[1], 0); follow.keyframe_insert("location", frame=i + 1)
    fx.rig_lights(sc, follow, spec.get("lights", {}))
    anchor = lambda f: Vector((path[f - 1][0], path[f - 1][1], 0))

    # camera (low-angle hero track), depth of field on the hero
    tgt = bpy.data.objects.new("aim", None); sc.collection.objects.link(tgt)
    bpy.ops.object.camera_add(); cam = bpy.context.object; sc.camera = cam
    cam.data.sensor_width = 36
    con = cam.constraints.new("TRACK_TO"); con.target = tgt; con.track_axis = "TRACK_NEGATIVE_Z"; con.up_axis = "UP_Y"
    keys = spec.get("camera_track") or [
        {"t": 0.0, "off": [1.5, -3.4, 0.32], "aim": [0, 0, 1.15], "lens": 35},
        {"t": 2.0, "off": [1.25, -2.9, 0.28], "aim": [0, 0, 1.1], "lens": 35},
        {"t": 3.3, "off": [-1.35, -2.7, 0.4], "aim": [0, -0.2, 1.1], "lens": 32},
        {"t": 5.0, "off": [-0.75, -2.0, 0.25], "aim": [0, -0.2, 1.25], "lens": 28}]
    track_camera(cam, tgt, keys, anchor)
    dof = spec.get("dof", {"fstop": 2.2})
    if dof:
        foc = bpy.data.objects.new("focus", None); sc.collection.objects.link(foc); foc.parent = follow; foc.location = (0, -0.1, 1.2)
        cam.data.dof.use_dof = True; cam.data.dof.focus_object = foc; cam.data.dof.aperture_fstop = dof.get("fstop", 2.2)

    kicks = []
    # glass shatter
    for ps in spec.get("physics", []):
        if ps.get("type") != "shatter":
            continue
        at = ps.get("at", 2.4); ts = story_at(at)
        if ch:  # place the pane where the hero is at impact
            p = Vector(path[min(frames - 1, int(at * fps))])
            origin = Vector((p.x - ps.get("size", [3.2, 3.0, 0.03])[0] * 0, p.y - 0.45, 0))
        else:
            origin = Vector(ps.get("pos", [0, 0, 0]))
        if A.get("fracture") and os.path.exists(os.path.join(A["fracture"], "pieces.json")):
            push = ps.get("push", [0, -(ch or {}).get("speed", 5.5) * 0.45, 0.4])
            fx.shards(A["fracture"], {"impact": ps.get("impact", [0, 1.3])}, origin, ts, story, fps, coll, rnd,
                      {"push": push, "tint": ps.get("color", "#d6f3ff")})
            REPORT["shatter"] = f"Voronoi pieces from fracture.py ({json.load(open(os.path.join(A['fracture'], 'pieces.json')))['tools']})"
        kicks.append((at, 1.0))
        fx.burst("sparks", ts, origin + Vector((0, -0.1, 1.3)), story, fps, coll, rnd, n=26, color="#bff6ff", up=2.0, spread=3.0, forward=(0, -2.5, 0))

    # afterimage trail
    if fxo.get("afterimage") and body:
        o = fxo["afterimage"] if isinstance(fxo["afterimage"], dict) else {}
        REPORT["afterimage"] = f"{fx.afterimage(body, frames, o, coll)} ghosts"

    # footfall sparks + dust (from the foot bones' lowest points)
    pts_per_frame, foot_z = {}, {"L": [], "R": []}
    if rig:
        dg = bpy.context.evaluated_depsgraph_get()
        joints = ["lowerarm01.L", "lowerarm01.R", "wrist.L", "wrist.R", "upperarm01.L", "upperarm01.R", "lowerleg01.L", "lowerleg01.R", "spine03", "neck01"]
        for f in range(1, frames + 1):
            sc.frame_set(f)
            mw = rig.matrix_world
            pts_per_frame[f] = [mw @ rig.pose.bones[j].head for j in joints]
            for s in "LR":
                foot_z[s].append((mw @ rig.pose.bones[f"foot.{s}"].tail).z)
        sc.frame_set(1)
    sp = fxo.get("sparks")
    if sp and rig:
        sp = sp if isinstance(sp, dict) else {}
        n = 0
        for s in "LR":
            z = foot_z[s]
            for i in range(1, frames - 1):
                if z[i] <= z[i - 1] and z[i] < z[i + 1] and z[i] < 0.12:
                    sc.frame_set(i + 1); p = rig.matrix_world @ rig.pose.bones[f"foot.{s}"].tail; p.z = 0.02
                    fx.burst("sparks", story[i], p, story, fps, coll, rnd, n=sp.get("count", 12), color=sp.get("color", "#ffb347"), up=1.6, spread=1.6, forward=(0, 1.5, 0))
                    n += 1
        sc.frame_set(1)
        REPORT["sparks"] = f"{n} footfalls"

    # lightning
    lt = fxo.get("lightning")
    if lt:
        lt = lt if isinstance(lt, dict) else {}
        strikes = lt.get("strikes", [0.7, 2.4, 4.1])
        for k, t in enumerate(strikes):
            f = fx.frame_of(t, fps)
            p = anchor(min(frames, f))
            target = p + Vector((rnd.choice([-1, 1]) * rnd.uniform(1.6, 3.2), rnd.uniform(1.5, 5.0), 0))
            fx.bolt(f, target, frames, coll, rnd, color=lt.get("color", "#cfe8ff"), world_node=bg, base_world=spec.get("set", {}).get("sky_strength", 0.6))
            fx.burst("debris", story_at(t), target + Vector((0, 0, 0.05)), story, fps, coll, rnd, n=14, up=3.5, spread=2.2)
            fx.burst("sparks", story_at(t), target + Vector((0, 0, 0.05)), story, fps, coll, rnd, n=20, color="#d8f4ff", up=3.0, spread=3.0)
            kicks.append((t, 0.7))
        if lt.get("arcs", True) and pts_per_frame:
            REPORT["arcs"] = fx.arcs(pts_per_frame, frames, coll, rnd, color=lt.get("arc_color", "#9ff3ff"), every=1, per=lt.get("arcs_per_frame", 2))
        REPORT["lightning"] = f"{len(strikes)} strikes"

    REPORT["shake"] = fx.shake(cam, story, fps, spec.get("shake", "run"), A.get("shakify"), kicks)
    try:
        fx.compositor(sc, spec.get("post", {}), AUX)
    except Exception as e:  # Blender 5 moved the compositor to node groups; render without it rather than fail
        REPORT["compositor"] = f"skipped ({e.__class__.__name__}: {str(e)[:80]})"


def classic():
    """Original physics stage (kept for old briefs), with the v1 issues fixed: slower shatter, Voronoi shards,
    more samples, motion blur, readable glass, smaller lighter floor."""
    bgc = (spec.get("background") or {}).get("colors") or ["#050816", "#1fb6ff", "#b4ff6b"]
    world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
    nt = world.node_tree; bgn = nt.nodes["Background"]
    grad = nt.nodes.new("ShaderNodeTexGradient"); ramp = nt.nodes.new("ShaderNodeValToRGB"); coord = nt.nodes.new("ShaderNodeTexCoord")
    mapn = nt.nodes.new("ShaderNodeMapping"); mapn.inputs["Rotation"].default_value = (0, -math.pi / 2, 0)
    nt.links.new(coord.outputs["Generated"], mapn.inputs["Vector"]); nt.links.new(mapn.outputs["Vector"], grad.inputs["Vector"])
    nt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"]); nt.links.new(ramp.outputs["Color"], bgn.inputs["Color"])
    ramp.color_ramp.elements[0].color = fx.hexcol(bgc[0]); ramp.color_ramp.elements[1].color = fx.hexcol(bgc[1])
    bgn.inputs["Strength"].default_value = 1.0
    bpy.ops.mesh.primitive_plane_add(size=14)
    floor = bpy.context.object
    fm = bpy.data.materials.new("floor"); fm.use_nodes = True; fb = fm.node_tree.nodes["Principled BSDF"]
    fb.inputs["Base Color"].default_value = fx.hexcol(spec.get("floorColor", "#2a2e3a")); fb.inputs["Roughness"].default_value = 0.18
    floor.data.materials.append(fm)
    bpy.ops.rigidbody.object_add(); floor.rigid_body.type = "PASSIVE"
    bpy.ops.object.light_add(type="AREA", location=(5, -6, 9)); key = bpy.context.object
    key.data.energy = 2200; key.data.size = 5; key.rotation_euler = (math.radians(50), 0, math.radians(35))
    bpy.ops.object.light_add(type="AREA", location=(-3, 5, 4)); rim = bpy.context.object
    rim.data.energy = 1600; rim.data.size = 3; rim.data.color = fx.hexcol(spec.get("rimColor", "#ff4fd8"))[:3]
    rim.rotation_euler = (math.radians(-60), 0, math.radians(200))
    # light strip behind the glass so it has something to refract
    neon = [fx.emission("tube_a", "#22e6ff", 9), fx.emission("tube_b", "#ff7a1a", 7)]
    for k, x in enumerate((-3.6, -2.0, -0.6, 0.9, 2.4, 3.8)):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.035, depth=3.6, location=(x, 4.5 + (k % 2) * 1.5, 1.9))
        bpy.context.object.data.materials.append(neon[k % 2])
    rbw = sc.rigidbody_world
    rbw.point_cache.frame_start, rbw.point_cache.frame_end = 1, frames
    if hasattr(rbw, "substeps_per_frame"):
        rbw.substeps_per_frame = 10
    rbw.time_scale = float(spec.get("physics_speed", 0.55))  # slower, readable shatter
    yup = lambda p: (p[0], -p[2], p[1])

    def box(size, loc, mat, rot=(0, 0, 0)):
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
        o = bpy.context.object; o.scale = size; o.data.materials.append(mat)
        bpy.ops.object.transform_apply(scale=True)
        bpy.ops.rigidbody.object_add(); o.rigid_body.collision_shape = "BOX"; o.rigid_body.friction = 0.7
        return o

    def kinematic_until(o, frame, impulse=None):
        o.rigid_body.kinematic = True; o.keyframe_insert("rigid_body.kinematic", frame=1)
        o.keyframe_insert("rigid_body.kinematic", frame=max(1, frame - 1))
        if impulse:
            o.keyframe_insert("location", frame=max(1, frame - 2))
            o.location = (o.location[0] + impulse[0] / fps, o.location[1] + impulse[1] / fps, o.location[2] + impulse[2] / fps)
            o.keyframe_insert("location", frame=max(1, frame - 1))
        o.rigid_body.kinematic = False; o.keyframe_insert("rigid_body.kinematic", frame=frame)

    for ps in spec.get("physics", []):
        P = ps.get("pos", [0, 0, 0]); at = int(round(ps.get("at", 1) * fps)) + 1
        if ps["type"] == "shatter" and ps.get("engine") == "physika" and A.get("physika"):
            # opt-in: shards + chips baked by Physika outside Blender (physika_bake.py), keyed here; no Bullet bake
            info = fx.physika_take(A["physika"], (0, 0, 0), frames, coll,
                                   {"tint": ps.get("color", "#d6f3ff"), "show_striker": ps.get("show_striker", False),
                                    "chip_scale": ps.get("chip_scale", 2.0)})
            REPORT["shatter"] = "physika " + json.dumps(info)
        elif ps["type"] == "shatter":
            if ps.get("engine") == "physika":
                REPORT["shatter_fallback"] = "physika take unavailable -> Blender (Bullet) bake"
            w, h, d = ps.get("size", [3, 4, 0.2]); m = fx.glass("glass", ps.get("color", "#d6f3ff"))
            force = ps.get("force", 6) * 0.35
            if A.get("fracture") and os.path.exists(os.path.join(A["fracture"], "pieces.json")):
                info = json.load(open(os.path.join(A["fracture"], "pieces.json")))
                for p in info["pieces"]:
                    V, F = [], []
                    for line in open(os.path.join(A["fracture"], p["file"])):
                        if line.startswith("v "):
                            V.append(tuple(float(x) for x in line.split()[1:4]))
                        elif line.startswith("f "):
                            F.append(tuple(int(x) - 1 for x in line.split()[1:4]))
                    me = bpy.data.meshes.new("shard"); me.from_pydata(V, [], F); me.materials.append(m)
                    o = bpy.data.objects.new("shard", me); sc.collection.objects.link(o)
                    c = p["center"]; o.location = (P[0] + c[0], -P[2] + c[1], P[1] + c[2])
                    bpy.context.view_layer.objects.active = o; o.select_set(True)
                    bpy.ops.rigidbody.object_add(); o.rigid_body.collision_shape = "CONVEX_HULL"; o.rigid_body.mass = 0.3
                    dx, dz = c[0], c[2] - h * 0.45
                    f = force / (math.hypot(dx, dz) + 0.6)
                    kinematic_until(o, at, (dx * f * 0.5 + rnd.uniform(-.3, .3), -f * (0.7 + rnd.random() * 0.5) * ps.get("dir", 1), dz * f * 0.4 + rnd.random() * 0.4))
                    o.select_set(False)
                REPORT["shatter"] = f"Voronoi ({info['tools']})"
            else:
                nx, ny = ps.get("pieces", [6, 8])
                for i in range(nx):
                    for j in range(ny):
                        sx, sy = w / nx, h / ny
                        loc = yup([P[0] - w / 2 + (i + 0.5) * sx, P[1] + (j + 0.5) * sy, P[2]])
                        o = box((sx * 0.96, d, sy * 0.96), loc, m)
                        dx, dz = loc[0] - P[0], loc[2] - (P[1] + h * 0.55)
                        f = force / (math.hypot(dx, dz) + 0.6)
                        kinematic_until(o, at, (dx * f * 0.4, f * 0.8 * ps.get("dir", 1), dz * f * 0.3))
                REPORT["shatter"] = "box grid (fracture pieces unavailable)"
        elif ps["type"] in ("collapse", "crates"):
            m = bpy.data.materials.new("crate"); m.use_nodes = True
            m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = fx.hexcol(ps.get("color", "#b07a3c"))
            s = ps.get("crate", 0.8)
            if ps["type"] == "collapse":
                cols, rows = ps.get("grid", [3, 5])
                for r in range(rows):
                    for c in range(cols):
                        o = box((s, s, s), yup([P[0] + (c - (cols - 1) / 2) * s * 1.02, P[1] + s / 2 + r * s * 1.001, P[2]]), m)
                        if r <= 1:
                            kinematic_until(o, at, (ps.get("dir", 1) * ps.get("force", 7) * 0.5, 0, 0.5))
            else:
                for i in range(ps.get("count", 8)):
                    o = box((s, s, s), yup([P[0] + rnd.uniform(-1.2, 1.2), P[1] + 5 + i * 0.9, P[2] + rnd.uniform(-1.2, 1.2)]), m,
                            (rnd.random() * 3, rnd.random() * 3, rnd.random() * 3))
                    kinematic_until(o, at + int(i * ps.get("every", 0.18) * fps))
    cams = spec.get("camera") or [{"t": 0, "pos": [0, 2, 9], "target": [0, 1.5, 0]}]
    bpy.ops.object.empty_add(location=yup(cams[0].get("target", [0, 1.5, 0]))); tgt = bpy.context.object
    bpy.ops.object.camera_add(location=yup(cams[0]["pos"])); cam = bpy.context.object; sc.camera = cam
    cam.data.lens = 35
    con = cam.constraints.new("TRACK_TO"); con.target = tgt; con.track_axis = "TRACK_NEGATIVE_Z"; con.up_axis = "UP_Y"
    for k in cams:
        f = min(frames, int(round(k["t"] * fps)) + 1)
        cam.location = yup(k["pos"]); cam.keyframe_insert("location", frame=f)
        tgt.location = yup(k.get("target", [0, 1.5, 0])); tgt.keyframe_insert("location", frame=f)
    REPORT["shake"] = fx.shake(cam, story, fps, spec.get("shake"), A.get("shakify"), [(p.get("at", 1), 0.8) for p in spec.get("physics", [])])
    t_bake = __import__("time").time()
    bpy.ops.ptcache.bake_all(bake=True)
    REPORT["blender_rigidbody_bake_s"] = round(__import__("time").time() - t_bake, 2)
    try:
        fx.compositor(sc, dict({"haze": 0.0, "glow": 0.6, "dispersion": 0.0}, **spec.get("post", {})), AUX)
    except Exception as e:
        REPORT["compositor"] = f"skipped ({e.__class__.__name__}: {str(e)[:80]})"


if spec.get("stage") == "storm-road" or spec.get("character") or spec.get("fx"):
    hero()
else:
    classic()

os.makedirs(out, exist_ok=True)
json.dump(REPORT, open(out + "blender_report.json", "w"), indent=1)
print("BLENDER_REPORT", json.dumps(REPORT))
if spec.get("_preview_frames"):
    for f in spec["_preview_frames"]:
        sc.frame_set(f); sc.render.filepath = out + f"preview_{f:04d}.png"; bpy.ops.render.render(write_still=True)
    print("BLENDER_DONE preview")
else:
    rng = str(bl.get("range") or "")  # "a-b" (1-based, inclusive): render one chunk; CI renders chunks in parallel
    if rng:
        a, b = (int(x) for x in rng.split("-"))
        sc.frame_start, sc.frame_end = max(1, a), min(frames, b)
    bpy.ops.render.render(animation=True)
    print("BLENDER_DONE", frames, "frames", sc.render.resolution_x, "x", sc.render.resolution_y)
