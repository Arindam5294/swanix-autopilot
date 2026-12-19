#!/usr/bin/env python3
"""Opt-in QA runner for the realistic-human pipeline: many quick inspection renders / measurements in one CI job.

  python motionstudio/human_inspect.py --brief motionstudio/examples/human_walk.json --jobs JOBS

JOBS is a JSON list (inline or a repo path). Each job:
  {"name": "hand_back", "patch": {"mocap": {"finger_close": 0.75}}, "args": ["--still", "40", "--cam", "closeup-hand-back"]}
  - patch is deep-merged into the brief (dicts merge, everything else replaces)
  - args go straight to blender/human_shot.py (--still/--cam, --range A-B --every N, --measure 1, --samples, --scale)
Defaults for renders: Cycles, 50 % size, 16 samples (override in args). Output: motionstudio/out/inspect/<name>/
(PNGs, sheet.jpg for multi-frame jobs, qa.json for --measure) and motionstudio/out/inspect/summary.json.
Nothing here is used by the default engines.
"""
import argparse, copy, glob, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import human_run as hr  # noqa: E402

OUT = os.path.join(HERE, "out", "inspect")


def merge(a, b):
    """deep merge; a dict with "__replace__": true replaces instead of merging"""
    for k, v in b.items():
        if isinstance(v, dict) and v.get("__replace__"):
            a[k] = {x: copy.deepcopy(y) for x, y in v.items() if x != "__replace__"}
        elif isinstance(v, dict) and isinstance(a.get(k), dict):
            merge(a[k], v)
        else:
            a[k] = copy.deepcopy(v)
    return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", required=True)
    ap.add_argument("--jobs", required=True)
    a = ap.parse_args()
    base = hr.load_brief(a.brief if a.brief.strip().startswith("{") else open(a.brief).read())
    jobs = json.loads(a.jobs if a.jobs.strip().startswith("[") else open(a.jobs).read())
    os.makedirs(OUT, exist_ok=True)
    summary = []
    for j in jobs:
        name = j["name"]; d = os.path.join(OUT, name); os.makedirs(d, exist_ok=True)
        b = merge(copy.deepcopy(base), j.get("patch", {}))
        wd = os.path.join(hr.WORK, "inspect", name); os.makedirs(wd, exist_ok=True)
        bp = os.path.join(wd, "brief.json"); json.dump(b, open(bp, "w"), indent=1)
        apth = os.path.join(wd, "assets.json")
        r = subprocess.run([sys.executable, os.path.join(hr.BL, "human_setup.py"), bp], capture_output=True, text=True)
        if r.returncode:
            summary.append({"name": name, "error": "setup: " + r.stderr[-600:]}); print("::warning::", name, "setup failed"); continue
        open(apth, "w").write(r.stdout.strip().splitlines()[-1])
        args = list(j.get("args", []))
        if "--measure" not in args:
            if "--samples" not in args:
                args += ["--samples", "16"]
            if "--scale" not in args:
                args += ["--scale", "0.5"]
        t = time.time()
        cmd = [hr.blender(), "-b", "--factory-startup", "-P", os.path.join(hr.BL, "human_shot.py"), "--", bp, apth, d, *args]
        r = subprocess.run(cmd, capture_output=True, text=True)
        open(os.path.join(d, "log.txt"), "w").write(r.stdout[-30000:] + "\n--- stderr ---\n" + r.stderr[-8000:])
        row = {"name": name, "rc": r.returncode, "seconds": round(time.time() - t, 1), "args": args, "patch": j.get("patch", {})}
        for line in r.stdout.splitlines():
            if line.startswith("HUMAN_QA "):
                try:
                    row["qa"] = json.JSONDecoder().raw_decode(line[9:].strip())[0]
                except Exception:
                    row["qa_raw"] = line[9:2000]
            if line.startswith("HUMAN_SHOT "):
                try:
                    rep = json.loads(line[11:]); row["render_s"] = rep.get("render_s"); row["cycle"] = rep.get("cycle")
                except Exception:
                    pass
        if "qa" in row:
            json.dump(row["qa"], open(os.path.join(d, "qa.json"), "w"), indent=1)
        frames = sorted(glob.glob(os.path.join(d, "f_*.png")))
        if len(frames) > 1:
            hr.sheet(frames[:20], os.path.join(d, "sheet.jpg"), cols=5, width=384)
        if r.returncode:
            row["error"] = (r.stdout[-800:] + r.stderr[-800:])
            print("::warning::", name, "failed")
        summary.append(row)
        print("INSPECT", json.dumps({k: v for k, v in row.items() if k != "error"})[:1500])
    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
