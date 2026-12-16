"""HyperFrames engine (heygen-com/hyperframes, Apache-2.0): writes an HTML composition with GSAP timelines
registered on window.__timelines, then `npx hyperframes render` turns it into an MP4."""
import html, json, pathlib, shutil

from util import run, tool, SIZES

HF_VERSION = "0.10.46"
THEMES = {"violet": ("#090814", "#8b5cf6", "#3cf2a6"), "ocean": ("#040c1a", "#1e90ff", "#00e5ff"),
          "ember": ("#120706", "#ff5e3a", "#ffcc40"), "forest": ("#040f0b", "#22c55e", "#bef264"), "rose": ("#100610", "#ec4899", "#ffd60a")}


def _scene_html(i, s, start):
    e = html.escape
    inner = f'<h1 class="h">{e(s.get("heading", ""))}</h1>'
    if s.get("body"):
        inner += f'<p class="b">{e(s["body"])}</p>'
    if s["type"] in ("bullets", "diagram"):
        inner += '<ul>' + "".join(f'<li class="it">{e(str(x))}</li>' for x in s.get("items", [])) + '</ul>'
    if s["type"] == "stat":
        inner = f'<div class="num" data-v="{s.get("value", 0)}">0</div>' + inner
    if s["type"] == "chart":
        mx = max([d["value"] for d in s.get("data", [])] or [1])
        inner += '<div class="bars">' + "".join(
            f'<div class="barw"><div class="bar" style="height:{60 * d["value"] / mx:.1f}%"></div><span>{e(d["label"])}</span></div>' for d in s.get("data", [])) + '</div>'
    if s["type"] == "quote":
        inner = f'<blockquote class="h">“{e(s.get("quote") or s.get("heading", ""))}”</blockquote><p class="b">{e(s.get("author", ""))}</p>'
    return (f'<section id="s{i}" class="clip scene" data-start="{start:.3f}" data-duration="{s["duration"]:.3f}" '
            f'data-track-index="0">{inner}</section>')


def build(plan, d):
    w, h = SIZES[plan["aspect"]]
    bg, c1, c2 = THEMES.get(plan["theme"], THEMES["violet"])
    total, t, secs, js = sum(s["duration"] for s in plan["scenes"]), 0.0, [], []
    for i, s in enumerate(plan["scenes"]):
        secs.append(_scene_html(i, s, t))
        js.append(f'tl.fromTo("#s{i}", {{opacity:0}}, {{opacity:1, duration:0.3}}, {t:.3f});'
                  f'tl.from("#s{i} .h", {{y:80, opacity:0, duration:0.6, ease:"back.out(1.7)"}}, {t + 0.1:.3f});'
                  f'tl.from("#s{i} .it", {{x:-120, opacity:0, duration:0.5, stagger:0.25, ease:"power3.out"}}, {t + 0.4:.3f});'
                  f'tl.from("#s{i} .bar", {{scaleY:0, transformOrigin:"bottom", duration:0.8, stagger:0.12, ease:"power2.out"}}, {t + 0.3:.3f});'
                  f'tl.to("#s{i}", {{opacity:0, duration:0.25}}, {t + s["duration"] - 0.25:.3f});')
        if s["type"] == "stat":
            js.append(f'(function(){{var o={{v:0}},el=document.querySelector("#s{i} .num"),V=+el.dataset.v;'
                      f'tl.to(o,{{v:V,duration:1.2,ease:"power2.out",onUpdate:function(){{el.textContent=Math.round(o.v).toLocaleString("en-US")+"{html.escape(s.get("unit", ""))}";}}}},{t + 0.2:.3f});}})();')
        t += s["duration"]
    page = f"""<!doctype html>
<html lang="en" data-resolution="{'portrait' if h > w else 'landscape' if w > h else 'square'}">
<head><meta charset="UTF-8"/><meta name="viewport" content="width={w}, height={h}"/>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<style>
*{{margin:0;padding:0;box-sizing:border-box}} html,body{{width:{w}px;height:{h}px;overflow:hidden;background:{bg}}}
#root{{position:relative;width:100%;height:100%;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#f6f6fa;
 background:radial-gradient(120% 80% at 50% 20%, {c1}33, {bg})}}
.scene{{position:absolute;inset:0;padding:{int(h * .12)}px 80px;display:flex;flex-direction:column;justify-content:center;opacity:0}}
.h{{font-size:{96 if h > w else 88}px;font-weight:800;line-height:1.05;letter-spacing:-2px}} .b{{font-size:46px;color:#b2b6c8;margin-top:24px}}
ul{{list-style:none;margin-top:40px}} .it{{font-size:54px;font-weight:700;margin:18px 0;padding:22px 30px;border-radius:24px;background:#ffffff10;border-left:10px solid {c2}}}
.num{{font-size:180px;font-weight:900;color:{c2}}} blockquote{{font-style:italic}}
.bars{{display:flex;gap:30px;align-items:flex-end;height:{int(h * .4)}px;margin-top:40px}} .barw{{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center}}
.bar{{width:100%;border-radius:18px 18px 0 0;background:linear-gradient({c1},{c2})}} .barw span{{font-size:34px;margin-top:12px;color:#b2b6c8}}
</style></head>
<body><div id="root" data-composition-id="main" data-start="0" data-duration="{total:.3f}" data-width="{w}" data-height="{h}">
{''.join(secs)}
</div>
<script>
const tl = gsap.timeline({{ paused: true }});
{chr(10).join(js)}
window.__timelines["main"] = tl; tl.seek(0);
</script></body></html>"""
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(page)
    (d / "hyperframes.json").write_text(json.dumps({"paths": {"blocks": "compositions", "assets": "assets"}}))
    (d / "package.json").write_text(json.dumps({"name": "ms-hf", "private": True, "type": "module"}))
    return d


def render(plan, out, work):
    d = build(plan, pathlib.Path(work) / "hf")
    run(["npx", "--yes", f"hyperframes@{HF_VERSION}", "browser", "ensure"], cwd=d, timeout=900, check=False)
    run(["npx", "--yes", f"hyperframes@{HF_VERSION}", "render", "--output", str(out), "--quality", "standard", "--quiet"], cwd=d, timeout=3000)
    if not pathlib.Path(out).exists():
        found = sorted(d.rglob("*.mp4"))
        if not found:
            raise RuntimeError("hyperframes produced no mp4")
        shutil.copy(found[-1], out)
    tool("hyperframes", "used", f"hyperframes@{HF_VERSION}")
    tool("gsap", "used", "HyperFrames timeline")
    return out
