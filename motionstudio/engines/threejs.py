"""three.js engine: the Remotion composition with a react-three-fiber 3D layer behind every scene,
and title/stat scenes promoted to full 3D shots."""
from engines import remotion


def render(plan, out, work):
    plan = dict(plan, style="three")
    shapes = ["torus", "sphere", "cube"]
    for i, s in enumerate(plan["scenes"]):
        s.setdefault("shape", shapes[i % 3])
        if s["type"] == "title" and i > 0:
            s["type"] = "three"
    return remotion.render(plan, out, work)
