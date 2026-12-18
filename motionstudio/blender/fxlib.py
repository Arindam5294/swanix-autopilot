"""Blender FX library for Motion Studio (runs inside Blender; own code, no add-on is imported).

  story_clock   output frames -> story seconds (slow motion / speed ramps)
  shake         Camera Shakify capture data (CC0, fetched at run time) or a seeded fallback, + impact kicks
  afterimage    speed ghosts: snapshots of a deforming mesh that fade out behind it
  lightning     branching bolts (midpoint displacement) with flash lights + small body arcs
  sparks        ballistic emissive sparks / dark debris (footfalls, impacts), keyed per frame
  shards        Voronoi pieces from fracture.py thrown analytically (slow-mo safe, no fly-off)
  physika_take  opt-in: keyframes a Physika take (physika_bake.py JSON: glass shards + chips), no add-on needed
  stage         storm-road set (wet asphalt, light pylons, sky), lights, compositor haze + glow, quality
"""
import ast, math, os, random

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector


def hexcol(h, a=1.0):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x ** 2.2 for x in c] + [a]


def smooth(a, b, x):
    t = min(1.0, max(0.0, (x - a) / max(1e-6, b - a)))
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ time
def story_clock(frames, fps, slowmo):
    """slowmo: [{"from": s, "to": s, "rate": 0.3, "ramp": 0.25}] in OUTPUT seconds."""
    tau, t = [], 0.0
    for i in range(frames):
        to = i / fps
        r = 1.0
        for w in slowmo or []:
            ramp = w.get("ramp", 0.25)
            inside = smooth(w["from"] - ramp, w["from"], to) * (1 - smooth(w["to"], w["to"] + ramp, to))
            r = min(r, 1 - (1 - w.get("rate", 0.3)) * inside)
        tau.append(t); t += r / fps
    return tau


def frame_of(out_seconds, fps):
    return int(round(out_seconds * fps)) + 1


# ------------------------------------------------------------------ materials
def emission(name, color, strength, alpha_from_object=False):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links
    for n in list(N):
        if n.type != "OUTPUT_MATERIAL":
            N.remove(n)
    out = [n for n in N if n.type == "OUTPUT_MATERIAL"][0]
    em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = hexcol(color); em.inputs["Strength"].default_value = strength
    if alpha_from_object:
        info = N.new("ShaderNodeObjectInfo")
        mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = strength
        L.new(info.outputs["Alpha"], mul.inputs[0]); L.new(mul.outputs[0], em.inputs["Strength"])
        L.new(info.outputs["Color"], em.inputs["Color"])
        # edge-weighted: glowing outline with a faint core, so ghosts read as energy, not fog
        lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.35
        edge = N.new("ShaderNodeMapRange"); edge.inputs["From Min"].default_value = 0.0; edge.inputs["From Max"].default_value = 0.9
        edge.inputs["To Min"].default_value = 0.12; edge.inputs["To Max"].default_value = 1.0
        L.new(lw.outputs["Facing"], edge.inputs["Value"])
        fa = N.new("ShaderNodeMath"); fa.operation = "MULTIPLY"; L.new(info.outputs["Alpha"], fa.inputs[0]); L.new(edge.outputs[0], fa.inputs[1])
        L.new(fa.outputs[0], mul.inputs[0])
        tr = N.new("ShaderNodeBsdfTransparent"); mix = N.new("ShaderNodeMixShader")
        L.new(fa.outputs[0], mix.inputs["Fac"]); L.new(tr.outputs[0], mix.inputs[1]); L.new(em.outputs[0], mix.inputs[2])
        L.new(mix.outputs[0], out.inputs["Surface"])
    else:
        L.new(em.outputs[0], out.inputs["Surface"])
    return m


def glass(name, tint="#cfefff"):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = hexcol(tint)
    b.inputs["Roughness"].default_value = 0.02
    b.inputs["IOR"].default_value = 1.5
    b.inputs["Transmission Weight" if "Transmission Weight" in b.inputs else "Transmission"].default_value = 1.0
    for k in ("Coat Weight",):
        if k in b.inputs:
            b.inputs[k].default_value = 0.3
    return m


# ------------------------------------------------------------------ camera shake
SHAKES = {"handheld": "INVESTIGATION", "closeup": "THE_CLOSEUP", "subtle": "THE_WEDDING", "walk": "WALK_TO_THE_STORE",
          "run": "HANDYCAM_RUN", "car": "OUT_CAR_WINDOW"}


def load_shakify(path):
    """shake_data.py from Camera Shakify is a plain dict literal (CC0 data); parse it, never exec it."""
    try:
        src = open(path).read()
        node = ast.parse(src).body[0]
        return ast.literal_eval(node.value)
    except Exception:
        return None


def shake(cam, story, fps, opts, data_path, kicks=()):
    """Adds shake on top of the camera's keyed rotation/location (delta transforms, so the track stays)."""
    if not opts:
        return "off"
    if isinstance(opts, str):
        opts = {"style": opts}
    style = opts.get("style", "handheld"); amt = float(opts.get("amount", 1.0)); speed = float(opts.get("speed", 1.0))
    data = load_shakify(data_path) if data_path and os.path.exists(data_path) else None
    src = "camera_shakify:" + SHAKES.get(style, "INVESTIGATION") if data else "procedural"
    curves = None
    if data:
        _, sfps, chans = data[SHAKES.get(style, "INVESTIGATION")]
        curves = {}
        for (prop, idx), pts in chans.items():
            curves[(prop, idx)] = (sfps, [v for _, v in sorted(pts)])
    rnd = random.Random(opts.get("seed", 3))
    ph = [rnd.random() * 100 for _ in range(6)]
    for i in range(len(story)):
        f = i + 1; t = i / fps * speed
        loc = [0.0, 0.0, 0.0]; rot = [0.0, 0.0, 0.0]
        if curves:
            for (prop, idx), (sfps, vals) in curves.items():
                x = t * sfps; k = int(x) % (len(vals) - 1); fr = x - int(x)
                v = vals[k] * (1 - fr) + vals[k + 1] * fr
                (loc if prop == "location" else rot)[idx] += v * amt
        else:
            for k in range(3):
                rot[k] = amt * 0.012 * (math.sin(t * 1.7 + ph[k]) + 0.5 * math.sin(t * 4.3 + ph[k + 3]))
        for kt, ka in kicks:  # impact kick: sharp, decaying jolt
            dt = i / fps - kt
            if 0 <= dt < 0.6:
                e = ka * math.exp(-dt * 9) * math.sin(dt * 70)
                rot[0] += 0.05 * e; rot[2] += 0.035 * e; loc[2] += 0.04 * e
        cam.delta_location = loc; cam.delta_rotation_euler = rot
        cam.keyframe_insert("delta_location", frame=f); cam.keyframe_insert("delta_rotation_euler", frame=f)
    return src


# ------------------------------------------------------------------ afterimage
def afterimage(obj, frames, opts, coll):
    """Bake the evaluated (deformed) mesh every `every` frames; each ghost glows and fades for `count*every` frames."""
    every = int(opts.get("every", 2)); count = int(opts.get("count", 6))
    col = Vector(hexcol(opts.get("color", "#22e6ff"))[:3]); col2 = Vector(hexcol(opts.get("tail", "#3b4bff"))[:3])
    mat = emission("ghost", opts.get("color", "#22e6ff"), float(opts.get("strength", 3.0)), alpha_from_object=True)
    start = int(opts.get("start_frame", 1)); end = int(opts.get("end_frame", frames))
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get()
    subs = [m for m in obj.modifiers if m.type == "SUBSURF"]
    for m in subs:
        m.show_viewport = False
    life = count * every; made = 0
    for f in range(start, end + 1, every):
        sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=False, depsgraph=dg)
        me.materials.clear(); me.materials.append(mat)
        g = bpy.data.objects.new(f"ghost_{f:03d}", me); coll.objects.link(g)
        g.matrix_world = obj.matrix_world.copy()
        g.visible_shadow = False; g.visible_diffuse = False; g.visible_glossy = True
        # visible from f+1 .. f+life, fading
        g.hide_render = True; g.keyframe_insert("hide_render", frame=1)
        g.hide_render = True; g.keyframe_insert("hide_render", frame=f)
        g.hide_render = False; g.keyframe_insert("hide_render", frame=f + 1)
        g.hide_render = True; g.keyframe_insert("hide_render", frame=f + life + 1)
        for k in range(life + 1):
            a = (1 - k / life) ** 1.6
            c = col.lerp(col2, k / life)
            g.color = (c[0], c[1], c[2], float(opts.get("opacity", 0.6)) * a); g.keyframe_insert("color", frame=f + 1 + k)
        made += 1
    for m in subs:
        m.show_viewport = True
    sc.frame_set(1)
    return made


# ------------------------------------------------------------------ lightning
def _bolt_points(a, b, rnd, rough=0.22, depth=6):
    pts = [Vector(a), Vector(b)]
    off = (Vector(b) - Vector(a)).length * rough
    for _ in range(depth):
        new = [pts[0]]
        for p, q in zip(pts, pts[1:]):
            mid = (p + q) / 2
            d = (q - p).normalized()
            perp = d.cross(Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1)))).normalized()
            new += [mid + perp * rnd.uniform(-off, off), q]
        pts = new; off *= 0.52
    return pts


def _curve(name, pts, width, mat, coll):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = width; cu.bevel_resolution = 1
    sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p.x, p.y, p.z, 1)
        sp.points[i].radius = 1.0 - 0.7 * i / max(1, len(pts) - 1)
    ob = bpy.data.objects.new(name, cu); ob.data.materials.append(mat); coll.objects.link(ob)
    ob.visible_shadow = False
    return ob


def _show(ob, frames_on, total):
    ob.hide_render = True; ob.keyframe_insert("hide_render", frame=1)
    for f in sorted(set(frames_on)):
        if f < 1 or f > total:
            continue
        ob.hide_render = False; ob.keyframe_insert("hide_render", frame=f)
        ob.hide_render = True; ob.keyframe_insert("hide_render", frame=f + 1)


def bolt(at_frame, target, total, coll, rnd, color="#cfe8ff", sky=None, flash=None, world_node=None, base_world=0.25):
    """One strike: main channel + branches, flickers on frames f, f+1, f+3; flash light + sky flash."""
    mat = emission("bolt", color, 90.0)
    top = Vector(sky) if sky else Vector(target) + Vector((rnd.uniform(-6, 6), rnd.uniform(8, 18), 26))
    main = _bolt_points(top, target, rnd)
    obs = [_curve("bolt", main, 0.045, mat, coll)]
    for _ in range(rnd.randint(3, 6)):
        k = rnd.randint(4, len(main) - 8)
        a = main[k]; b = a + Vector((rnd.uniform(-4, 4), rnd.uniform(-3, 3), -rnd.uniform(2, 7)))
        obs.append(_curve("branch", _bolt_points(a, b, rnd, 0.3, 4), 0.018, mat, coll))
    on = [at_frame, at_frame + 1, at_frame + 3]
    for o in obs:
        _show(o, on, total)
    # Flash light sits high above the strike and peaks at a clamped energy: a ground-level 60 kW point light
    # blew the wet road out to pure white on strike frames. The bolt itself stays bright (emission 90).
    peak = min(float(flash or 12000), 20000.0)
    bpy.ops.object.light_add(type="POINT", location=Vector(target) + Vector((0, 0, 5.0)))
    L = bpy.context.object; L.data.color = hexcol(color)[:3]; L.data.shadow_soft_size = 1.5
    for f, e in ((at_frame - 1, 0), (at_frame, peak), (at_frame + 1, peak * 0.35), (at_frame + 2, 0),
                 (at_frame + 3, peak * 0.6), (at_frame + 5, 0)):
        L.data.energy = e; L.data.keyframe_insert("energy", frame=max(1, f))
    if world_node is not None:
        s = world_node.inputs["Strength"]
        for f, v in ((at_frame - 1, base_world), (at_frame, base_world * 2.2), (at_frame + 2, base_world), (at_frame + 3, base_world * 1.6), (at_frame + 5, base_world)):
            s.default_value = v; s.keyframe_insert("default_value", frame=max(1, f))
    return obs


def arcs(points_per_frame, total, coll, rnd, color="#9ff3ff", every=1, per=2, frames=None):
    """Small crackling arcs between body points: each lives one frame. points_per_frame[f] -> list of Vectors."""
    mat = emission("arc", color, 40.0)
    n = 0
    for f in (frames or range(1, total + 1, every)):
        pts = points_per_frame.get(f)
        if not pts:
            continue
        for _ in range(per):
            a, b = rnd.sample(pts, 2)
            if (a - b).length > 0.9:
                continue
            mid = (a + b) / 2 + Vector((rnd.uniform(-.12, .12), rnd.uniform(-.12, .12), rnd.uniform(-.06, .12)))
            p = _bolt_points(a, mid, rnd, 0.35, 3) + _bolt_points(mid, b, rnd, 0.35, 3)[1:]
            o = _curve("arc", p, 0.004, mat, coll); _show(o, [f], total); n += 1
    return n


# ------------------------------------------------------------------ ballistic particles
def ballistic(name, origin, velocity, t0, story, fps, mesh, mat, coll, spin=None, life=1.2, floor=0.0, bounce=0.35, g=9.8,
              scale=1.0, stretch=False):
    """Key one body per output frame from story time: p = p0 + v t + g t^2/2, one damped floor bounce."""
    ob = bpy.data.objects.new(name, mesh); coll.objects.link(ob); ob.data.materials.append(mat) if not mesh.materials else None
    ob.rotation_mode = "QUATERNION"; ob.scale = (scale,) * 3
    p0 = Vector(origin); v0 = Vector(velocity); w = Vector(spin or (0, 0, 0))
    total = len(story)
    shown = False
    ob.hide_render = True; ob.keyframe_insert("hide_render", frame=1)
    pos, vel, last = p0.copy(), v0.copy(), None
    for i, t in enumerate(story):
        f = i + 1
        if t < t0:
            continue
        dt = t - (last if last is not None else t0); last = t
        steps = max(1, int(dt / 0.004))
        for _ in range(steps):
            h = dt / steps
            vel.z -= g * h; pos += vel * h
            if pos.z < floor and vel.z < 0:
                pos.z = floor; vel.z = -vel.z * bounce; vel.x *= 0.6; vel.y *= 0.6; w *= 0.5
        age = t - t0
        if age > life:
            ob.hide_render = True; ob.keyframe_insert("hide_render", frame=f); break
        if not shown:
            ob.hide_render = False; ob.keyframe_insert("hide_render", frame=f); shown = True
        ob.location = pos; ob.keyframe_insert("location", frame=f)
        if stretch and vel.length > 0.1:
            ob.rotation_quaternion = vel.to_track_quat("Z", "Y")
            s = scale; ob.scale = (s, s, s * (1 + min(6, vel.length * 0.6)))
            ob.keyframe_insert("scale", frame=f)
        else:
            ob.rotation_quaternion = Quaternion(w.normalized() if w.length else (0, 0, 1), w.length * age)
        ob.keyframe_insert("rotation_quaternion", frame=f)
    return ob


def burst(kind, at_story, origin, story, fps, coll, rnd, n=14, color="#ffb347", up=3.0, spread=2.5, forward=(0, 0, 0)):
    if kind == "sparks":
        me = bpy.data.meshes.new("spark"); bpy_ico(me, 0.012)
        mat = emission("spark", color, 60.0)
        me.materials.append(mat)
        for k in range(n):
            a = rnd.random() * math.tau
            v = Vector((math.cos(a) * spread * rnd.random(), math.sin(a) * spread * rnd.random(), up * (0.4 + rnd.random()))) + Vector(forward)
            ballistic("spark", origin, v, at_story, story, fps, me, mat, coll, life=0.35 + rnd.random() * 0.3, bounce=0.5, stretch=True)
    else:  # debris
        mat = bpy.data.materials.new("debris"); mat.use_nodes = True
        b = mat.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (0.02, 0.02, 0.025, 1); b.inputs["Roughness"].default_value = 0.7
        for k in range(n):
            me = bpy.data.meshes.new("rock"); bpy_ico(me, 0.03 + rnd.random() * 0.05, jitter=rnd)
            me.materials.append(mat)
            a = rnd.random() * math.tau
            v = Vector((math.cos(a) * spread * rnd.random(), math.sin(a) * spread * rnd.random(), up * (0.5 + rnd.random())))
            ballistic("rock", origin, v, at_story, story, fps, me, mat, coll, spin=(rnd.uniform(-9, 9), rnd.uniform(-9, 9), rnd.uniform(-9, 9)), life=2.5)


def bpy_ico(me, r, jitter=None):
    import bmesh
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
    if jitter:
        for v in bm.verts:
            v.co *= 0.7 + jitter.random() * 0.6
    bm.to_mesh(me); bm.free()


# ------------------------------------------------------------------ shards
def shards(frac_dir, meta, pane_origin, at_story, story, fps, coll, rnd, opts):
    """Voronoi pieces (cleaned by PyMeshFix/PyMeshLab in fracture.py). They sit as an intact pane, then
    fly along `push` with radial spread; speeds are modest and slow motion slows them further."""
    import json
    info = json.load(open(os.path.join(frac_dir, "pieces.json")))
    mat = glass("glass", opts.get("tint", "#d6f3ff"))
    edge = emission("glass_edge", opts.get("edge", "#7fe9ff"), 2.0)
    push = Vector(opts.get("push", (0, -4.0, 0.6)))
    hit = Vector(pane_origin) + Vector((meta.get("impact", [0, 1.3])[0], 0, meta.get("impact", [0, 1.3])[1]))
    obs = []
    for p in info["pieces"]:
        V, F = [], []
        for line in open(os.path.join(frac_dir, p["file"])):
            if line.startswith("v "):
                V.append(tuple(float(x) for x in line.split()[1:4]))
            elif line.startswith("f "):
                F.append(tuple(int(x) - 1 for x in line.split()[1:4]))
        me = bpy.data.meshes.new("shard"); me.from_pydata(V, [], F); me.materials.append(mat)
        c = Vector(pane_origin) + Vector(p["center"])
        radial = (c - hit); radial.y = 0
        dist = radial.length
        v = push * (1.0 - min(0.6, dist * 0.25)) * rnd.uniform(0.7, 1.15) + radial.normalized() * (1.6 / (0.5 + dist)) * rnd.uniform(0.6, 1.3)
        v.z += rnd.uniform(-0.3, 1.2)
        spin = Vector((rnd.uniform(-6, 6), rnd.uniform(-6, 6), rnd.uniform(-6, 6)))
        ob = ballistic("shard", c, v, at_story, story, fps, me, mat, coll, spin=spin, life=99, floor=0.02, bounce=0.25)
        # intact before impact
        ob.location = c; ob.rotation_quaternion = Quaternion(); ob.hide_render = False
        ob.keyframe_insert("location", frame=1); ob.keyframe_insert("rotation_quaternion", frame=1); ob.keyframe_insert("hide_render", frame=1)
        hit_f = next((i + 1 for i, t in enumerate(story) if t >= at_story), len(story))
        ob.keyframe_insert("location", frame=max(1, hit_f - 1)); ob.keyframe_insert("rotation_quaternion", frame=max(1, hit_f - 1))
        obs.append(ob)
    return obs


# ------------------------------------------------------------------ physika
def physika_take(path, offset, frames, coll, opts):
    """Keyframe a take written by physika_bake.py (normal Python, Physika's MIT/Apache engine): every shard gets
    per-frame location + rotation and render visibility for its birth/retirement; chips become tiny glass
    slivers. Nothing from Physika's GPL Blender add-on is used, so this runs in Blender 4.3 and 5.x alike."""
    import json
    take = json.load(open(path))
    mat = glass("glass_physika", opts.get("tint", "#d6f3ff"))
    off = Vector(offset)
    n_obj = 0
    for o in take["objects"]:
        if o["kind"] == "striker" and not opts.get("show_striker"):
            continue
        me = bpy.data.meshes.new("pk_" + o["kind"])
        me.from_pydata([tuple(v) for v in o["v"]], [], [tuple(f) for f in o["f"]])
        me.validate(); me.update()
        if o["kind"] == "striker":
            m2 = bpy.data.materials.new("striker"); m2.use_nodes = True
            b = m2.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = hexcol("#2b2f36")
            b.inputs["Metallic"].default_value = 1.0; b.inputs["Roughness"].default_value = 0.25
            me.materials.append(m2)
        else:
            me.materials.append(mat)
            for poly in me.polygons:
                poly.use_smooth = False
        ob = bpy.data.objects.new("pk_" + o["name"], me); coll.objects.link(ob)
        ob.rotation_mode = "QUATERNION"
        for t in o["track"]:
            f = t[0]
            ob.location = off + Vector(t[1:4]); ob.rotation_quaternion = Quaternion((t[7], t[4], t[5], t[6]))
            ob.keyframe_insert("location", frame=f); ob.keyframe_insert("rotation_quaternion", frame=f)
        _visible_span(ob, o["born"], o["died"], frames)
        n_obj += 1
    # chips: shared sliver mesh, one object each, keyed per frame
    chip = bpy.data.meshes.new("pk_chip")
    chip.from_pydata([(0.5, 0, 0), (-0.5, 0.4, 0), (-0.4, -0.5, 0.05), (0, 0, 0.35)], [], [(0, 1, 2), (0, 1, 3), (1, 2, 3), (2, 0, 3)])
    chip.materials.append(mat)
    cs = float(opts.get("chip_scale", 2.0))  # chips are 3-25 mm; drawn 2x so they read at Shorts resolution
    for c in take.get("chips", []):
        tr = c["track"]
        if not tr:
            continue
        ob = bpy.data.objects.new("pk_chip", chip); coll.objects.link(ob)
        ob.rotation_mode = "XYZ"
        for t in tr:
            ob.location = off + Vector(t[1:4]); ob.rotation_euler = Euler(t[4:7]); ob.scale = (max(0.004, t[7]) * cs,) * 3
            for path in ("location", "rotation_euler", "scale"):
                ob.keyframe_insert(path, frame=t[0])
        _visible_span(ob, tr[0][0], frames, frames)
    return {"objects": n_obj, "chips": len(take.get("chips", [])), **take.get("summary", {})}


def _visible_span(ob, born, died, total):
    """Boolean keys step (constant), so this works with both the legacy and the layered (Blender 4.4+/5) actions."""
    for f, on in ((1, born <= 1), (born, True), (died + 1, died >= total)):
        if 1 <= f <= total + 1:
            ob.hide_render = not on
            ob.keyframe_insert("hide_render", frame=f)


# ------------------------------------------------------------------ stage
def stage_storm_road(sc, opts, length=140):
    """Wet asphalt road, rows of light pylons, distant towers, stormy sky. Returns the world Background node."""
    rnd = random.Random(opts.get("seed", 11))
    coll = bpy.data.collections.new("set"); sc.collection.children.link(coll)
    # sky
    world = bpy.data.worlds.new("sky"); sc.world = world; world.use_nodes = True
    nt = world.node_tree; bg = nt.nodes["Background"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    noise = nt.nodes.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 2.2; noise.inputs["Detail"].default_value = 6
    nt.links.new(tc.outputs["Generated"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = hexcol(opts.get("sky_low", "#0a1a2a")); ramp.color_ramp.elements[1].color = hexcol(opts.get("sky_high", "#02040a"))
    ramp.color_ramp.elements[0].position = 0.48; ramp.color_ramp.elements[1].position = 0.62
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 0.6
    nt.links.new(ramp.outputs["Color"], mix.inputs[6]); nt.links.new(noise.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = opts.get("sky_strength", 0.6)
    # road
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0)); road = bpy.context.object
    road.scale = (opts.get("road_width", 14), length, 1); bpy.ops.object.transform_apply(scale=True)
    m = bpy.data.materials.new("asphalt"); m.use_nodes = True; N = m.node_tree.nodes; L = m.node_tree.links
    b = N["Principled BSDF"]; b.inputs["Base Color"].default_value = hexcol("#0d0f14")
    tcm = N.new("ShaderNodeTexCoord")
    n1 = N.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 0.35; n1.inputs["Detail"].default_value = 4
    L.new(tcm.outputs["Object"], n1.inputs["Vector"])
    rr = N.new("ShaderNodeMapRange"); rr.inputs["From Min"].default_value = 0.47; rr.inputs["From Max"].default_value = 0.53
    rr.inputs["To Min"].default_value = 0.02; rr.inputs["To Max"].default_value = 0.55  # mirror puddles vs matte asphalt: less glossy noise
    L.new(n1.outputs["Fac"], rr.inputs["Value"]); L.new(rr.outputs[0], b.inputs["Roughness"])
    n2 = N.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 60; L.new(tcm.outputs["Object"], n2.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.12; L.new(n2.outputs["Fac"], bump.inputs["Height"])
    L.new(bump.outputs[0], b.inputs["Normal"])
    road.data.materials.append(m)
    # lane dashes
    dash = emission("dash", "#c8d6e6", 0.6)
    for y in range(-length // 2, length // 2, 6):
        bpy.ops.mesh.primitive_plane_add(size=1, location=(0, y, 0.003)); o = bpy.context.object
        o.scale = (0.12, 2.6, 1); o.data.materials.append(dash)
    # pylons with light strips
    dark = bpy.data.materials.new("pylon"); dark.use_nodes = True
    db = dark.node_tree.nodes["Principled BSDF"]; db.inputs["Base Color"].default_value = hexcol("#0b0d12"); db.inputs["Metallic"].default_value = 0.6; db.inputs["Roughness"].default_value = 0.35
    cols = [emission("strip_a", opts.get("strip_a", "#22e6ff"), 14), emission("strip_b", opts.get("strip_b", "#ff7a1a"), 10)]
    for side in (-1, 1):
        for k, y in enumerate(range(-length // 2, length // 2, 5)):
            x = side * opts.get("pylon_x", 5.2); h = rnd.uniform(4, 9)
            bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, h / 2)); o = bpy.context.object
            o.scale = (0.35, 0.35, h); o.data.materials.append(dark)
            bpy.ops.mesh.primitive_cube_add(size=1, location=(x - side * 0.18, y, h / 2)); s = bpy.context.object
            s.scale = (0.03, 0.06, h * 0.92); s.data.materials.append(cols[(k + (side > 0)) % 2])
            s.visible_shadow = False
    # distant towers
    for k in range(26):
        x = rnd.choice([-1, 1]) * rnd.uniform(12, 40); y = rnd.uniform(-60, 90); h = rnd.uniform(14, 45)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, h / 2)); o = bpy.context.object
        o.scale = (rnd.uniform(4, 9), rnd.uniform(4, 9), h); o.data.materials.append(dark)
    return bg


def rig_lights(sc, follow, opts):
    """Key light low and warm in front, two strong cool rims behind, all following the hero."""
    lights = []
    def area(name, loc, energy, color, size, aim):
        bpy.ops.object.light_add(type="AREA", location=loc); L = bpy.context.object; L.name = name
        L.data.energy = energy; L.data.color = hexcol(color)[:3]; L.data.size = size
        c = L.constraints.new("TRACK_TO"); c.target = aim; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
        L.parent = follow; lights.append(L)
        L.visible_glossy = False  # hero lights light the body only; no hot blobs mirrored in the wet road
        return L
    aim = bpy.data.objects.new("light_aim", None); sc.collection.objects.link(aim); aim.parent = follow; aim.location = (0, 0, 1.1)
    area("key", (-2.6, -3.2, 1.0), opts.get("key", 900), opts.get("key_color", "#ff9a4a"), 1.6, aim)
    area("rim_l", (2.2, 2.6, 2.6), opts.get("rim", 2600), opts.get("rim_color", "#33d6ff"), 1.2, aim)
    area("rim_r", (-2.4, 2.4, 2.2), opts.get("rim", 2600) * 0.8, opts.get("rim_color2", "#4b6bff"), 1.2, aim)
    area("top", (0.3, 0.5, 4.5), 300, "#9fb6ff", 2.5, aim)
    return lights


def compositor(sc, post, aux_dir=None):
    """Depth haze from the mist pass, fog glow on the emissive lines, light lens dispersion."""
    sc.use_nodes = True; vl = sc.view_layers[0]; vl.use_pass_mist = True
    w = sc.world; w.mist_settings.start = post.get("haze_start", 3.0); w.mist_settings.depth = post.get("haze_depth", 45.0); w.mist_settings.falloff = "QUADRATIC"
    nt = sc.node_tree; N = nt.nodes; L = nt.links
    for n in list(N):
        N.remove(n)
    rl = N.new("CompositorNodeRLayers"); comp = N.new("CompositorNodeComposite")
    fog = N.new("CompositorNodeMixRGB"); fog.blend_type = "SCREEN"
    fog.inputs[2].default_value = hexcol(post.get("haze_color", "#123047"))
    hz = N.new("CompositorNodeMath"); hz.operation = "MULTIPLY"; hz.inputs[1].default_value = post.get("haze", 0.55)
    L.new(rl.outputs["Mist"], hz.inputs[0]); L.new(hz.outputs[0], fog.inputs[0]); L.new(rl.outputs["Image"], fog.inputs[1])
    last = fog.outputs[0]
    if post.get("glow", 0.8):
        gl = N.new("CompositorNodeGlare"); gl.glare_type = "FOG_GLOW"; gl.quality = "HIGH"; gl.threshold = post.get("glow_threshold", 1.2)
        gl.mix = -1 + min(1.0, post.get("glow", 0.8)) * 0.9; gl.size = 9
        L.new(last, gl.inputs["Image"]); last = gl.outputs["Image"]
        st = N.new("CompositorNodeGlare"); st.glare_type = "STREAKS"; st.quality = "MEDIUM"; st.threshold = 4.0; st.streaks = 2; st.angle_offset = 0.0; st.mix = -0.9; st.fade = 0.9
        L.new(last, st.inputs["Image"]); last = st.outputs["Image"]
    if post.get("dispersion", 0.012):
        ld = N.new("CompositorNodeLensdist"); ld.inputs["Dispersion"].default_value = post.get("dispersion", 0.012); ld.use_fit = True
        L.new(last, ld.inputs["Image"]); last = ld.outputs["Image"]
    L.new(last, comp.inputs["Image"])
    if aux_dir:  # this Blender has no OpenImageDenoise: save albedo + normal so oidnDenoise can run outside
        vl.cycles.denoising_store_passes = True
        fo = N.new("CompositorNodeOutputFile"); fo.base_path = aux_dir
        fo.format.file_format = "PNG"; fo.format.color_depth = "16"; fo.format.color_management = "OVERRIDE"
        fo.format.view_settings.view_transform = "Standard"
        fo.file_slots[0].path = "alb_"; fo.file_slots.new("nrm_")
        L.new(rl.outputs["Denoising Albedo"], fo.inputs[0])
        ad = N.new("CompositorNodeMixRGB"); ad.blend_type = "ADD"; ad.inputs[0].default_value = 1.0; ad.inputs[2].default_value = (1, 1, 1, 1)
        hf = N.new("CompositorNodeMixRGB"); hf.blend_type = "MULTIPLY"; hf.inputs[0].default_value = 1.0; hf.inputs[2].default_value = (0.5, 0.5, 0.5, 1)
        L.new(rl.outputs["Denoising Normal"], ad.inputs[1]); L.new(ad.outputs[0], hf.inputs[1]); L.new(hf.outputs[0], fo.inputs[1])


def quality(sc, bl, W, H):
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"
    sc.cycles.samples = int(bl.get("samples", 96))
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = bl.get("noise_threshold", 0.03)
    oidn = True
    try:
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        oidn = False
    sc.cycles.use_denoising = oidn and bl.get("denoise", True)
    sc.cycles.max_bounces = 8; sc.cycles.diffuse_bounces = 2; sc.cycles.glossy_bounces = 3
    sc.cycles.transmission_bounces = 8; sc.cycles.transparent_max_bounces = 16
    sc.cycles.caustics_reflective = False; sc.cycles.caustics_refractive = False
    sc.cycles.sample_clamp_indirect = 3.0; sc.cycles.blur_glossy = 1.0
    if hasattr(sc.cycles, "use_light_tree"):
        sc.cycles.use_light_tree = True
    sc.render.use_motion_blur = bl.get("motion_blur", 0.6) > 0
    sc.render.motion_blur_shutter = bl.get("motion_blur", 0.6)
    scale = float(bl.get("scale", 0.6))
    sc.render.resolution_x, sc.render.resolution_y = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.render.filter_size = 1.2
    vs = sc.view_settings
    try:
        vs.view_transform = "AgX"
    except Exception:
        vs.view_transform = "Filmic"
    for look in (bl.get("look"), "AgX - Medium High Contrast", "Medium High Contrast", "AgX - Punchy", "Punchy"):
        if not look:
            continue
        try:
            vs.look = look; break
        except Exception:
            pass
    vs.exposure = bl.get("exposure", 0.0)
    return oidn
