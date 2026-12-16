"""Motion Canvas engine. Scenes are written with the Motion Canvas 2D API (generators, signals, tweens) and
rendered headlessly through Revideo (@revideo/*, an MIT fork of Motion Canvas that adds a renderVideo() API),
because upstream Motion Canvas only renders from its browser editor."""
import pathlib

from util import MS, run, tool, save_json

MC = MS / "mc"


def render(plan, out, work):
    if not (MC / "node_modules" / "@revideo").exists():
        run(["npm", "ci", "--no-audit", "--no-fund", "--loglevel=error"], cwd=MC, timeout=900)
    pj = pathlib.Path(work) / "mc_plan.json"
    save_json(pj, {"plan": {k: v for k, v in plan.items() if not k.startswith("_")} | {"scenes": [{k: v for k, v in s.items() if not k.startswith("_")} for s in plan["scenes"]]}})
    run(["node", "render.mjs", str(pj), str(out)], cwd=MC, timeout=3000, env={"DISABLE_TELEMETRY": "true"})
    tool("motion-canvas", "used", "rendered via Revideo headless renderer")
    return out
