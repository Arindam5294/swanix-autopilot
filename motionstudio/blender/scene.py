"""Blender headless engine (opt-in, CPU, slow). Builds a scene from the FX brief and renders PNG frames
with Cycles on the CPU. Bullet rigid-body physics does the shatter / collapse / crates.

    blender -b --factory-startup -P motionstudio/blender/scene.py -- spec.json out_dir/

spec.json is the same FX JSON fx_run.py writes (aspect/size, duration, fps, physics, camera, background,
blender: {samples, scale}). Blender is GPL; this script only drives it as a separate program."""
import json, math, random, sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
spec = json.load(open(argv[0]))
out = argv[1].rstrip("/") + "/"
bl = spec.get("blender", {})
fps = int(bl.get("fps", 24))
W, H = spec.get("size", [1080, 1920])
scale = float(bl.get("scale", 0.5))
frames = max(1, int(round(min(spec.get("duration", 3), bl.get("max_seconds", 3)) * fps)))
rnd = random.Random(spec.get("seed", 7))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = int(bl.get("samples", 24))
sc.cycles.use_denoising = False
for attr, v in (("max_bounces", 4), ("diffuse_bounces", 2), ("glossy_bounces", 2), ("transmission_bounces", 4)):
    setattr(sc.cycles, attr, v)
sc.render.resolution_x, sc.render.resolution_y = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
sc.render.resolution_percentage = 100
sc.render.fps = fps
sc.frame_start, sc.frame_end = 1, frames
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = out + "f_"
sc.view_settings.view_transform = "Filmic" if "Filmic" in [i.identifier for i in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "AgX"

def hexcol(h, a=1.0):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x ** 2.2 for x in c] + [a]

def material(name, color, rough=0.6, emit=0.0, glass=False):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = hexcol(color)
    b.inputs["Roughness"].default_value = rough
    if glass:
        b.inputs["Transmission Weight" if "Transmission Weight" in b.inputs else "Transmission"].default_value = 0.9
        b.inputs["Roughness"].default_value = 0.05
    if emit:
        b.inputs["Emission Color" if "Emission Color" in b.inputs else "Emission"].default_value = hexcol(color)
        b.inputs["Emission Strength"].default_value = emit
    return m

# world: two-colour gradient sky from the brief background colours
bgc = (spec.get("background") or {}).get("colors") or ["#050816", "#1fb6ff", "#b4ff6b"]
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
nt = world.node_tree; bgn = nt.nodes["Background"]
grad = nt.nodes.new("ShaderNodeTexGradient"); ramp = nt.nodes.new("ShaderNodeValToRGB"); coord = nt.nodes.new("ShaderNodeTexCoord")
mapn = nt.nodes.new("ShaderNodeMapping"); mapn.inputs["Rotation"].default_value = (0, -math.pi / 2, 0)
nt.links.new(coord.outputs["Generated"], mapn.inputs["Vector"]); nt.links.new(mapn.outputs["Vector"], grad.inputs["Vector"])
nt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"]); nt.links.new(ramp.outputs["Color"], bgn.inputs["Color"])
ramp.color_ramp.elements[0].color = hexcol(bgc[0]); ramp.color_ramp.elements[1].color = hexcol(bgc[1])
bgn.inputs["Strength"].default_value = 0.8

# floor (passive rigid body)
bpy.ops.mesh.primitive_plane_add(size=60)
floor = bpy.context.object; floor.data.materials.append(material("floor", spec.get("floorColor", "#15161c"), 0.5))
bpy.ops.rigidbody.object_add(); floor.rigid_body.type = "PASSIVE"

# lights
bpy.ops.object.light_add(type="AREA", location=(5, -6, 9)); key = bpy.context.object
key.data.energy = 1800; key.data.size = 5; key.rotation_euler = (math.radians(50), 0, math.radians(35))
bpy.ops.object.light_add(type="POINT", location=(-4, 4, 4)); rim = bpy.context.object
rim.data.energy = 900; rim.data.color = hexcol(spec.get("rimColor", "#ff4fd8"))[:3]

sc.rigidbody_world.point_cache.frame_start, sc.rigidbody_world.point_cache.frame_end = 1, frames
sc.rigidbody_world.substeps_per_frame = 10 if hasattr(sc.rigidbody_world, "substeps_per_frame") else 10

# three.js is Y-up, Blender is Z-up: (x, y, z) -> (x, -z, y)
yup = lambda p: (p[0], -p[2], p[1])

def box(size, loc, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object; o.scale = size; o.data.materials.append(mat)
    bpy.ops.object.transform_apply(scale=True)
    bpy.ops.rigidbody.object_add(); o.rigid_body.collision_shape = "BOX"; o.rigid_body.friction = 0.7
    return o

def kinematic_until(o, frame, impulse=None):
    """Hold the body (animated kinematic) until `frame`, then hand it to the simulation with a push."""
    o.rigid_body.kinematic = True; o.keyframe_insert("rigid_body.kinematic", frame=1)
    o.keyframe_insert("rigid_body.kinematic", frame=max(1, frame - 1))
    if impulse:  # nudge: move along the impulse in the last kinematic frame so Bullet inherits the velocity
        o.keyframe_insert("location", frame=max(1, frame - 2))
        o.location = (o.location[0] + impulse[0] / fps, o.location[1] + impulse[1] / fps, o.location[2] + impulse[2] / fps)
        o.keyframe_insert("location", frame=max(1, frame - 1))
    o.rigid_body.kinematic = False; o.keyframe_insert("rigid_body.kinematic", frame=frame)

for ps in spec.get("physics", []):
    P = ps.get("pos", [0, 0, 0]); at = int(round(ps.get("at", 1) * fps)) + 1
    if ps["type"] == "shatter":
        w, h, d = ps.get("size", [3, 4, 0.2]); nx, ny = ps.get("pieces", [6, 8])
        m = material("glass", ps.get("color", "#9fd8ff"), glass=True, emit=0.4)
        for i in range(nx):
            for j in range(ny):
                sx, sy = w / nx, h / ny
                loc = yup([P[0] - w / 2 + (i + 0.5) * sx, P[1] + (j + 0.5) * sy, P[2]])
                o = box((sx * 0.96, d, sy * 0.96), loc, m)
                dx, dz = loc[0] - P[0], loc[2] - (P[1] + h * 0.55)
                f = ps.get("force", 6) / (math.hypot(dx, dz) + 0.4)
                kinematic_until(o, at, (dx * f * 0.4 + rnd.uniform(-1, 1), f * (0.8 + rnd.random() * 0.6) * ps.get("dir", 1), dz * f * 0.3 + rnd.random()))
    elif ps["type"] in ("collapse", "crates"):
        m = material("crate", ps.get("color", "#b07a3c"), 0.85)
        s = ps.get("crate", 0.8)
        if ps["type"] == "collapse":
            cols, rows = ps.get("grid", [3, 5])
            for r in range(rows):
                for c in range(cols):
                    o = box((s, s, s), yup([P[0] + (c - (cols - 1) / 2) * s * 1.02, P[1] + s / 2 + r * s * 1.001, P[2]]), m)
                    if r <= 1:
                        kinematic_until(o, at, (ps.get("dir", 1) * ps.get("force", 7) * 0.8, 0, 0.5))
        else:
            for i in range(ps.get("count", 8)):
                o = box((s, s, s), yup([P[0] + rnd.uniform(-1.2, 1.2), P[1] + 5 + i * 0.9, P[2] + rnd.uniform(-1.2, 1.2)]), m,
                        (rnd.random() * 3, rnd.random() * 3, rnd.random() * 3))
                kinematic_until(o, at + int(i * ps.get("every", 0.18) * fps))

# camera: first and last key of the brief camera path
cams = spec.get("camera") or [{"t": 0, "pos": [0, 2, 9], "target": [0, 1.5, 0]}]
bpy.ops.object.empty_add(location=yup(cams[0].get("target", [0, 1.5, 0]))); tgt = bpy.context.object
bpy.ops.object.camera_add(location=yup(cams[0]["pos"])); cam = bpy.context.object; sc.camera = cam
cam.data.lens = 35
con = cam.constraints.new("TRACK_TO"); con.target = tgt; con.track_axis = "TRACK_NEGATIVE_Z"; con.up_axis = "UP_Y"
for k in cams:
    f = int(round(k["t"] * fps)) + 1
    if f > frames + 1:
        f = frames
    cam.location = yup(k["pos"]); cam.keyframe_insert("location", frame=f)
    tgt.location = yup(k.get("target", [0, 1.5, 0])); tgt.keyframe_insert("location", frame=f)

bpy.ops.ptcache.bake_all(bake=True)
bpy.ops.render.render(animation=True)
print("BLENDER_DONE", frames, "frames", sc.render.resolution_x, "x", sc.render.resolution_y)
