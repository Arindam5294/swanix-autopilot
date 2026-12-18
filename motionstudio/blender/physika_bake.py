#!/usr/bin/env python3
"""Opt-in Physika bake for the Blender engine's "shatter" (runs in normal Python, outside Blender).

Brief: "physics": [{"type": "shatter", "engine": "physika", ...}]. Physika (github.com/voyager-so/physika)
is pip-installed at run time by the workflow (`pip install physika==0.2.1`); nothing from it is vendored here.
Only its plain-Python API is used (physika.Scene: engine MIT OR Apache-2.0); the GPL-3.0 Blender add-on is
NOT installed or imported, so this works with the Blender 4.3 the workflow pins (the add-on needs 4.5+).

What it does: a glass pane (Z up, metres) stands on a static floor; a striker ball hits it at the impact point
at `at` seconds. The pane is either intact until the hit ("mode": "impact": Physika splits it where it
is struck; the rest of the pane survives) or precut into bonded Voronoi cells whose glass bonds break under
the hit ("mode": "precut", default: a full shatter like the Bullet path).
Chips (debris) come from the breaks. The take is written as plain JSON (meshes + per-frame transforms) that
scene.py keyframes, so Blender needs no rigid body world, no add-on and no physics bake of its own.

    python physika_bake.py '{"size":[3.2,3.0,0.035],"pos":[0,0,0],"at":0.8,"frames":72,"fps":24}' out_dir/
    -> out_dir/physika_take.json ; prints "PHYSIKA {...summary...}" on success, exits 2 if physika is missing.
"""
import json, math, os, sys, tempfile, time

G = 9.81


def build(pk, spec):
    w, h, d = spec.get("size", [3.2, 3.0, 0.035])
    P = spec.get("pos", [0, 0, 0])
    ox, oy, oz = P[0], -P[2], P[1]  # brief is Y up (like the classic stage); Blender/Physika are Z up
    speed = float(spec.get("speed", 0.55))  # same meaning as the brief's physics_speed (slow motion)
    fps = int(spec.get("fps", 24))
    sim_fps = f"{fps / max(0.05, speed):.4f}"  # each output frame advances speed/fps seconds of simulation
    sc = pk.Scene(fps=sim_fps, substeps=int(spec.get("substeps", 10)), iterations=int(spec.get("iterations", 10)))
    glass = pk.Material(friction=0.6, restitution=0.05, linear_damping=0.04, angular_damping=0.1)
    sc.box("Floor", (16, 16, 0.5), static=True, position=(ox, oy, oz - 0.25), material=pk.Material(friction=0.8))
    pane = sc.box("Pane", (w, d, h), position=(ox, oy, oz + h / 2), mass=2500.0 * w * d * h, material=glass)
    mode = spec.get("mode", "precut")
    if mode == "precut":
        info = sc.fracture(pane, material="glass", count=int(spec.get("pieces", 48)), seed=int(spec.get("seed", 7)),
                           strength=float(spec.get("strength", 1.0)), detail=0, relief=0)
    else:
        info = sc.fracture(pane, material="glass", mode="impact", min_size=float(spec.get("min_size", 0.06)),
                           seed=int(spec.get("seed", 7)), strength=float(spec.get("strength", 1.0)))
    if spec.get("debris", True):
        sc.debris(pane, amount=float(spec.get("debris_amount", 0.6)))
    # striker: flies in from behind the pane (+Y, away from the camera) along -Y * dir, gravity-compensated so it
    # reaches the impact point exactly at story time `at`
    ix, iz = spec.get("impact", [0, h * 0.45])
    st = spec.get("striker", {}) if isinstance(spec.get("striker"), dict) else {}
    r = float(st.get("radius", 0.15))
    vel = float(st.get("speed", 4.0 + 2.0 * float(spec.get("force", 6))))  # m/s; force 6 -> 16 m/s
    t_hit = max(0.05, float(spec.get("at", 0.8)) * speed)  # simulation seconds until the hit
    dirn = float(spec.get("dir", 1))
    vy = -vel * dirn
    start = (ox + ix, oy + d / 2 + r - vy * t_hit, oz + iz - 0.0)
    vz = G * t_hit / 2
    sc.sphere("Striker", r, mass=float(st.get("mass", 7800 * 4 / 3 * math.pi * r ** 3)), position=start,
              velocity=(0, vy, vz), material=pk.Material(friction=0.3, restitution=0.2))
    return sc, info, sim_fps


def bake(spec, out):
    try:
        import physika as pk
        import numpy as np
    except Exception as e:  # caller falls back to the Blender (Bullet) bake
        print("PHYSIKA_UNAVAILABLE", f"{e.__class__.__name__}: {str(e)[:160]}")
        sys.exit(2)
    os.makedirs(out, exist_ok=True)
    frames = int(spec.get("frames", 72))
    t0 = time.time()
    sc, info, sim_fps = build(pk, spec)
    with tempfile.TemporaryDirectory() as tmp:
        take = sc.bake(os.path.join(tmp, "shatter.vsim"), frames=frames, threads=spec.get("threads"))
        t_bake = time.time() - t0
        names = {int(o["piece"]): o["name"] for o in take.manifest["objects"]}
        objs, chips_all = {}, {}
        for k, births, poses, chips in take.frames():
            f = k + 1
            for i, b in births.items():
                name, V, F = b
                if name == "Floor" and not spec.get("keep_floor"):
                    continue
                objs[i] = {"id": i, "name": names.get(i, name), "kind": "striker" if name == "Striker" else "piece",
                           "v": np.round(np.asarray(V, float), 5).tolist(), "f": np.asarray(F, int).tolist(),
                           "born": f, "track": []}
            for i, o in objs.items():
                if i in poses:
                    p, q = poses[i]
                    o["track"].append([f, *[round(float(x), 5) for x in p], *[round(float(x), 6) for x in q]])
            for cid, (p, e, s, m) in chips.items():
                chips_all.setdefault(cid, []).append([f, *[round(float(x), 4) for x in p], *[round(float(x), 4) for x in e],
                                                      round(float(np.mean(s)), 4)])
        report = take.inspect()["report"] if hasattr(take, "inspect") else {}
    for o in objs.values():  # retire = last tracked frame
        o["died"] = o["track"][-1][0] if o["track"] else o["born"]
    # interpenetration / stability metrics for the report
    pre = [o for o in objs.values() if o["kind"] == "piece" and o["born"] == 1]
    max_drift = 0.0
    hit_f = int(round(float(spec.get("at", 0.8)) * int(spec.get("fps", 24)))) + 1
    for o in pre:
        tr = [t for t in o["track"] if t[0] < hit_f - 1]
        if len(tr) > 1:
            max_drift = max(max_drift, math.dist(tr[0][1:4], tr[-1][1:4]))
    chip_list = sorted(chips_all.items())
    cap = int(spec.get("max_chips", 300))
    if len(chip_list) > cap:  # keep an even subset so Blender stays fast
        step = len(chip_list) / cap
        chip_list = [chip_list[int(i * step)] for i in range(cap)]
    pieces = [o for o in objs.values() if o["kind"] == "piece"]
    summary = {"engine": "physika", "mode": spec.get("mode", "precut"), "fracture": info, "bake_s": round(t_bake, 2),
               "sim_fps": sim_fps, "frames": frames, "pieces_total": len(pieces),
               "pieces_final": sum(1 for o in pieces if o["died"] >= frames), "chips": len(chips_all),
               "chips_kept": len(chip_list), "pre_impact_max_drift_m": round(max_drift, 5),
               "broken": (report or {}).get("broken")}
    json.dump({"summary": summary, "objects": list(objs.values()),
               "chips": [{"id": c, "track": t} for c, t in chip_list]}, open(os.path.join(out, "physika_take.json"), "w"))
    print("PHYSIKA", json.dumps(summary))
    return summary


if __name__ == "__main__":
    a = sys.argv[1]
    bake(json.loads(a) if a.lstrip().startswith("{") else json.load(open(a)), sys.argv[2])
