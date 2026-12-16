"""Remotion engine (React -> MP4). Scenes use GSAP, anime.js, pixi.js, rough.js and three.js/@react-three/fiber."""
import json, os, pathlib

from util import MS, run, log, tool, save_json

WEB = MS / "web"


def ensure_deps():
    if not (WEB / "node_modules" / "remotion").exists():
        run(["npm", "ci", "--no-audit", "--no-fund", "--loglevel=error"], cwd=WEB, timeout=900)


def render(plan, out, work):
    ensure_deps()
    clean = {k: v for k, v in plan.items() if not k.startswith("_")}
    clean["scenes"] = [{k: v for k, v in s.items() if not k.startswith("_")} for s in plan["scenes"]]
    props = pathlib.Path(work) / "remotion_props.json"
    save_json(props, {"plan": clean})
    conc = str(max(1, (os.cpu_count() or 2)))
    run(["npx", "remotion", "render", "src/index.jsx", "Main", str(out), f"--props={props}", "--gl=swangle",
         f"--concurrency={conc}", "--codec=h264", "--crf=18", "--log=warn", "--timeout=120000"], cwd=WEB, timeout=3000)
    for t in ("remotion", "gsap", "anime.js", "rough.js", "pixi.js"):
        tool(t, "used", "Remotion composition")
    if any(s["type"] == "three" for s in plan["scenes"]) or plan.get("style") == "three":
        tool("three.js / react-three-fiber", "used", "@remotion/three scene")
    return out
