"""Export the plan as an Excalidraw scene (open at excalidraw.com -> Open) so the storyboard is editable/reviewable."""
import json, random

from util import save_json, tool


def _el(kind, x, y, w, h, **kw):
    base = {"id": f"{kind}{random.randrange(1 << 30)}", "type": kind, "x": x, "y": y, "width": w, "height": h, "angle": 0,
            "strokeColor": "#1e1e1e", "backgroundColor": "transparent", "fillStyle": "hachure", "strokeWidth": 2,
            "strokeStyle": "solid", "roughness": 1, "opacity": 100, "groupIds": [], "seed": random.randrange(1 << 30),
            "version": 1, "versionNonce": random.randrange(1 << 30), "isDeleted": False, "boundElements": None,
            "updated": 1, "link": None, "locked": False}
    base.update(kw)
    return base


def _text(x, y, s, size=20, w=300):
    lines = s.count("\n") + 1
    return _el("text", x, y, w, size * 1.25 * lines, text=s, fontSize=size, fontFamily=1, textAlign="left",
               verticalAlign="top", baseline=size, containerId=None, originalText=s, lineHeight=1.25)


def export(plan, path):
    random.seed(7)
    els, x = [], 0
    els.append(_text(0, -90, f"{plan.get('title', 'Storyboard')}  ({plan['aspect']}, engine {plan['engine']})", 32, 1200))
    colors = ["#a5d8ff", "#b2f2bb", "#ffec99", "#ffc9c9", "#d0bfff"]
    for i, s in enumerate(plan["scenes"]):
        els.append(_el("rectangle", x, 0, 320, 420, backgroundColor=colors[i % len(colors)], roundness={"type": 3}))
        body = "\n".join(filter(None, [s.get("heading", ""), s.get("body", "")] + [f"• {t}" for t in (s.get("items") or [])[:5]]))
        els.append(_text(x + 16, 14, f"#{i + 1} {s['type']}  {s['duration']:.1f}s", 20, 290))
        els.append(_text(x + 16, 54, body[:220], 22, 290))
        els.append(_text(x + 16, 300, ("🎙 " + s["narration"])[:150], 14, 290))
        if i:
            els.append(_el("arrow", x - 60, 210, 50, 0, points=[[0, 0], [50, 0]], endArrowhead="arrow", startArrowhead=None))
        x += 380
    save_json(path, {"type": "excalidraw", "version": 2, "source": "swanix motion-studio", "elements": els,
                     "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None}, "files": {}})
    tool("excalidraw", "used", "storyboard.excalidraw exported")
    return path
