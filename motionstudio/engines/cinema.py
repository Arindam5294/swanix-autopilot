"""Motion Cinema as a Motion Studio engine ("cinema" / "character"): each storyboard scene becomes one
directed shot with a rigged character delivering the narration (procedural mouth motion; the dedicated
motion-cinema workflow adds a real voice lip-sync bake). Silent video of exactly the plan's length.
Registered in engines.MODULES for scripts (engines.get("cinema").render(plan, out, work)); Motion Studio's
own engine menu and workflow are unchanged - the button for this is motion-cinema.yml."""
import pathlib

from util import MS, tool
from cinema import director, design as designlib, finish


def render(plan, out, work):
    style = plan.get("character_style", "blocky")
    text = " ".join(s.get("narration", "") for s in plan["scenes"])
    d = designlib.pick(text, style, plan.get("look"))
    script = {"kind": "json", "lines": [], "scenes": []}
    for i, s in enumerate(plan["scenes"]):
        script["scenes"].append({"line": s.get("narration", ""), "dur": s["duration"], "speaker": "me"})
        script["lines"].append({"text": s.get("narration", ""), "speaker": "me", "scene": i, "vo_len": s.get("_vo_len") or max(1.0, s["duration"] - 0.5)})
    opts = {"style": style, "aspect": plan.get("aspect", "9:16"), "duration": 0, "seed": 5, "brief": text, "design": d}
    p = director.plan(script, opts, d, None)
    film = {"fps": 30, "aspect": opts["aspect"], "style": style, "look": d["look"], "design": d, "bpm": 112, "beatOffset": 0,
            "characters": p["characters"], "shots": p["shots"], "titles": [], "doodles": [], "captions": False,
            "lines": [{k: l[k] for k in ("text", "speaker", "start", "end")} for l in script["lines"]]}
    finish.render(film, MS / "web", out, work)
    tool("motion cinema (characters)", "used", f"{len(film['shots'])} shots")
    return out
