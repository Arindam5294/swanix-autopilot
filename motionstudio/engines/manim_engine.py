"""Manim Community engine: best for maths/explainers. Renders motionstudio/manim/scenes.py with the plan."""
import os, pathlib, shutil, sys

from util import MS, run, tool, save_json, SIZES

MANIM_VERSION = os.environ.get("MS_MANIM_VERSION", "0.22.1")


def ensure():
    """Install Manim on demand (Cairo/Pango dev headers via apt on Ubuntu runners). LaTeX is not needed."""
    if shutil.which("manim"):
        return
    if shutil.which("apt-get"):
        run(["sudo", "apt-get", "install", "-y", "-qq", "libcairo2-dev", "libpango1.0-dev", "pkg-config"], timeout=600, check=False)
    run([sys.executable, "-m", "pip", "install", "-q", f"manim=={MANIM_VERSION}"], timeout=900)


def render(plan, out, work):
    ensure()
    pj = pathlib.Path(work) / "manim_plan.json"
    save_json(pj, {k: v for k, v in plan.items() if not k.startswith("_")} | {"scenes": [{k: v for k, v in s.items() if not k.startswith("_")} for s in plan["scenes"]]})
    w, h = SIZES[plan["aspect"]]
    media = pathlib.Path(work) / "manim_media"
    run(["manim", "render", "--format", "mp4", "--fps", "30", "-r", f"{w},{h}", "--media_dir", media,
         "--disable_caching", "-o", "plan", str(MS / "manim" / "scenes.py"), "PlanScene"],
        env={"MS_PLAN": str(pj)}, timeout=3000)
    vids = sorted(media.rglob("plan.mp4"))
    if not vids:
        raise RuntimeError("manim produced no video")
    shutil.copy(vids[-1], out)
    tool("manim", "used", f"{w}x{h}")
    return out
