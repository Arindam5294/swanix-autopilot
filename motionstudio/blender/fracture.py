#!/usr/bin/env python3
"""Voronoi fracture for the Blender engine's "shatter" (runs in normal Python, outside Blender).

Cuts a pane (w x h x d, metres) into Voronoi cells around an impact point (small shards near the hit,
big ones at the edges), then cleans every piece before Blender sees it:
  * PyMeshFix (GPL-3.0)  - repairs holes / non-manifold edges so each shard is a closed solid
  * PyMeshLab (GPL-3.0)  - merges close vertices, removes duplicate/degenerate faces, unifies normals
Both are pip-installed at run time (setup_tools.py / the workflow); nothing is vendored.
Writes piece_###.obj + pieces.json (centroids). Falls back to unrepaired convex hulls with a warning.

    python fracture.py '{"size":[3.2,3,0.03],"pieces":48,"impact":[0,1.3],"seed":7}' out_dir/
"""
import json, os, sys

import numpy as np
from scipy.spatial import ConvexHull, HalfspaceIntersection


def cells(w, h, d, n, impact, seed):
    rng = np.random.default_rng(seed)
    ix, iz = impact
    # radial seed distribution: dense near the impact, sparse at the rim
    r = rng.random(n) ** 1.8 * max(w, h) * 0.75
    a = rng.random(n) * 2 * np.pi
    pts = np.stack([ix + r * np.cos(a), iz + r * np.sin(a)], 1)
    pts[:, 0] = np.clip(pts[:, 0], -w / 2 + 0.02, w / 2 - 0.02)
    pts[:, 1] = np.clip(pts[:, 1], 0.02, h - 0.02)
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


def main(spec, out):
    os.makedirs(out, exist_ok=True)
    w, h, d = spec.get("size", [3.2, 3.0, 0.03])
    n = int(spec.get("pieces", 48))
    pieces = cells(w, h, d, n, spec.get("impact", [0, h * 0.45]), spec.get("seed", 7))
    log, meta = {}, []
    for k, (v, f) in enumerate(pieces):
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
