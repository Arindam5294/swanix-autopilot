#!/usr/bin/env python3
"""Voronoi fracture for the Blender engine's "shatter" (runs in normal Python, outside Blender).

Cuts a pane (w x h x d, metres) into Voronoi cells around an impact point (small shards near the hit,
big ones at the edges), then cleans every piece before Blender sees it:
  * PyMeshFix (GPL-3.0)  - repairs holes / non-manifold edges so each shard is a closed solid
  * PyMeshLab (GPL-3.0)  - merges close vertices, removes duplicate/degenerate faces, unifies normals
Both are pip-installed at run time (setup_tools.py / the workflow); nothing is vendored.
Writes piece_###.obj + pieces.json (centroids). Falls back to unrepaired convex hulls with a warning.

Opt-in "fracture": "manifold" cuts the same Voronoi cells with Manifold (manifold3d, Apache-2.0, pip-installed at
run time): the pane is a Manifold solid trimmed by each cell's bisector planes, so every shard comes out watertight
by construction and the GPL clean-up step is skipped. If manifold3d is missing or fails, the default path runs.

    python fracture.py '{"size":[3.2,3,0.03],"pieces":48,"impact":[0,1.3],"seed":7}' out_dir/
    python fracture.py '{"size":[3.2,3,0.03],"pieces":48,"impact":[0,1.3],"seed":7,"fracture":"manifold"}' out_dir/
"""
import json, os, sys

import numpy as np
from scipy.spatial import ConvexHull, HalfspaceIntersection


def seeds(w, h, n, impact, seed):
    rng = np.random.default_rng(seed)
    ix, iz = impact
    # radial seed distribution: dense near the impact, sparse at the rim
    r = rng.random(n) ** 1.8 * max(w, h) * 0.75
    a = rng.random(n) * 2 * np.pi
    pts = np.stack([ix + r * np.cos(a), iz + r * np.sin(a)], 1)
    pts[:, 0] = np.clip(pts[:, 0], -w / 2 + 0.02, w / 2 - 0.02)
    pts[:, 1] = np.clip(pts[:, 1], 0.02, h - 0.02)
    return pts


def cells(w, h, d, n, impact, seed):
    pts = seeds(w, h, n, impact, seed)
    out = []
    box = [(-1, 0, 0, -w / 2), (1, 0, 0, -w / 2), (0, -1, 0, -d / 2), (0, 1, 0, -d / 2), (0, 0, -1, 0.0), (0, 0, 1, -h)]
    for i, p in enumerate(pts):
        hs = [list(b) for b in box]
        for j, q in enumerate(pts):
            if i == j:
                continue
            nrm = np.array([q[0] - p[0], 0.0, q[1] - p[1]]); mid = np.array([(p[0] + q[0]) / 2, 0.0, (p[1] + q[1]) / 2])
            hs.append([*nrm, -nrm @ mid])
        try:
            hi = HalfspaceIntersection(np.array(hs), np.array([p[0], 0.0, p[1]]))
            hull = ConvexHull(hi.intersections)
        except Exception:
            continue
        v = hi.intersections; f = hull.simplices
        # orient faces outward
        c = v.mean(0)
        for k, tri in enumerate(f):
            n = np.cross(v[tri[1]] - v[tri[0]], v[tri[2]] - v[tri[0]])
            if n @ (v[tri[0]] - c) < 0:
                f[k] = tri[[0, 2, 1]]
        out.append((v, f))
    return out


def cells_manifold(w, h, d, n, impact, seed):
    """Same seeds and Voronoi cells, cut with Manifold: pane solid trimmed by bisector planes, nearest seeds first,
    stopping once the next seed is more than twice the cell's radius away (it can no longer cut the cell)."""
    import manifold3d as m3
    pts = seeds(w, h, n, impact, seed)
    pane = m3.Manifold.cube((w, d, h)).translate((-w / 2, -d / 2, 0.0))
    out, seen = [], set()
    for i, p in enumerate(pts):
        key = (round(float(p[0]), 9), round(float(p[1]), 9))
        if key in seen:  # clipped seeds can coincide; a duplicate cell would overlap its twin
            continue
        seen.add(key)
        dist = np.hypot(*(pts - p).T)
        cell = pane
        for j in np.argsort(dist):
            if j == i or dist[j] < 1e-9:
                continue
            vv = cell.to_mesh().vert_properties[:, :3]
            if len(vv) == 0 or dist[j] / 2 > np.hypot(vv[:, 0] - p[0], vv[:, 2] - p[1]).max() + 1e-9:
                break
            nrm = np.array([p[0] - pts[j][0], 0.0, p[1] - pts[j][1]]) / dist[j]  # keep the side facing p
            mid = np.array([(p[0] + pts[j][0]) / 2, 0.0, (p[1] + pts[j][1]) / 2])
            cell = cell.trim_by_plane(tuple(nrm), float(nrm @ mid))
        if cell.is_empty():
            continue
        m = cell.to_mesh()
        out.append((np.asarray(m.vert_properties[:, :3], float), np.asarray(m.tri_verts, np.int64)))
    return out


def clean(v, f, log):
    try:
        import pymeshfix
        mf = pymeshfix.MeshFix(np.asarray(v, float), np.asarray(f, np.int32))
        mf.repair(joincomp=True, remove_smallest_components=False)
        v, f = mf.points, mf.faces
        log["pymeshfix"] = "used"
    except Exception as e:
        log.setdefault("pymeshfix", f"unavailable: {str(e)[:80]}")
    try:
        import pymeshlab
        ms = pymeshlab.MeshSet(); ms.add_mesh(pymeshlab.Mesh(np.asarray(v, float), np.asarray(f, np.int32)))
        for flt, kw in (("meshing_merge_close_vertices", {}), ("meshing_remove_duplicate_faces", {}),
                        ("meshing_remove_null_faces", {}), ("meshing_re_orient_faces_coherently", {})):
            try:
                getattr(ms, flt)(**kw)
            except Exception:
                pass
        m = ms.current_mesh(); v, f = m.vertex_matrix(), m.face_matrix()
        log["pymeshlab"] = "used"
    except Exception as e:
        log.setdefault("pymeshlab", f"unavailable: {str(e)[:80]}")
    return v, f


def _ver(pkg):
    try:
        from importlib.metadata import version
        return version(pkg)
    except Exception:
        return ""


def main(spec, out):
    os.makedirs(out, exist_ok=True)
    w, h, d = spec.get("size", [3.2, 3.0, 0.03])
    n = int(spec.get("pieces", 48))
    impact, seed = spec.get("impact", [0, h * 0.45]), spec.get("seed", 7)
    log, meta, pieces = {}, [], None
    if spec.get("fracture") == "manifold":  # opt-in; any failure falls back to the default path below
        try:
            import manifold3d
            pieces = cells_manifold(w, h, d, n, impact, seed)
            log["manifold3d"] = f"used {_ver('manifold3d')} (Apache-2.0)"
        except Exception as e:
            log["manifold3d"] = f"unavailable: {str(e)[:80]} -> scipy + pymeshfix/pymeshlab"
            pieces = None
    cleaned = pieces is not None
    if pieces is None:
        pieces = cells(w, h, d, n, impact, seed)
    for k, (v, f) in enumerate(pieces):
        if not cleaned:
            v, f = clean(v, f, log)
        if len(f) < 4:
            continue
        c = np.asarray(v).mean(0)
        path = os.path.join(out, f"piece_{k:03d}.obj")
        with open(path, "w") as fh:
            for p in v:
                fh.write(f"v {p[0] - c[0]:.5f} {p[1] - c[1]:.5f} {p[2] - c[2]:.5f}\n")
            for t in f:
                fh.write(f"f {t[0] + 1} {t[1] + 1} {t[2] + 1}\n")
        meta.append({"file": os.path.basename(path), "center": [float(x) for x in c]})
    json.dump({"pieces": meta, "tools": log}, open(os.path.join(out, "pieces.json"), "w"), indent=1)
    print("FRACTURE", len(meta), "pieces", log)


if __name__ == "__main__":
    main(json.loads(sys.argv[1]) if sys.argv[1].startswith("{") else json.load(open(sys.argv[1])), sys.argv[2])
