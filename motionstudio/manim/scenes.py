"""Manim Community scene that plays a Motion Studio plan (MS_PLAN json). Uses Text (Pango) only, so no LaTeX
install is needed; each scene is padded with wait() to exactly its voiceover length."""
import json, os

from manim import *  # noqa: F403  (Manim's documented usage)

THEMES = {"violet": ("#090814", "#8b5cf6", "#3cf2a6"), "ocean": ("#040c1a", "#1e90ff", "#00e5ff"),
          "ember": ("#120706", "#ff5e3a", "#ffcc40"), "forest": ("#040f0b", "#22c55e", "#bef264"), "rose": ("#100610", "#ec4899", "#ffd60a")}
PLAN = json.load(open(os.environ["MS_PLAN"]))
W, H = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}[PLAN["aspect"]]
config.frame_height = 8.0 * (H / max(W, H)) * (16 / 9 if H > W else 1)
config.frame_width = config.frame_height * W / H
Text.set_default(font=os.environ.get("MS_MANIM_FONT", "DejaVu Sans"))
Paragraph.set_default(font=os.environ.get("MS_MANIM_FONT", "DejaVu Sans"))


class PlanScene(Scene):
    def construct(self):
        bg, c1, c2 = THEMES.get(PLAN.get("theme"), THEMES["violet"])
        self.camera.background_color = bg
        fw = config.frame_width
        for s in PLAN["scenes"]:
            t0 = self.renderer.time
            g = self.build(s, c1, c2, fw)
            g.move_to(UP * 0.6)
            self.play(LaggedStart(*[FadeIn(m, shift=UP * 0.3) for m in g], lag_ratio=0.25), run_time=min(1.5, s["duration"] * 0.4))
            if s["type"] == "stat":
                self.count(g, s)
            left = s["duration"] - (self.renderer.time - t0) - 0.35
            if left > 0:
                self.wait(left)
            self.play(FadeOut(g), run_time=0.3)

    def build(self, s, c1, c2, fw):
        head = Text(s.get("heading", ""), weight=BOLD, font_size=64, color=WHITE)
        if head.width > fw * 0.88:
            head.scale_to_fit_width(fw * 0.88)
        parts = [head]
        if s["type"] in ("bullets", "diagram"):
            items = VGroup(*[Text(f"{i + 1}. {x}" if s["type"] == "bullets" else str(x), font_size=40, color=c2 if i % 2 else WHITE)
                             for i, x in enumerate(s.get("items", []))])
            items.arrange(DOWN, aligned_edge=LEFT if s["type"] == "bullets" else ORIGIN, buff=0.45)
            if s["type"] == "diagram":
                boxes = VGroup(*[SurroundingRectangle(t, color=c1, buff=0.2, corner_radius=0.12) for t in items])
                arrows = VGroup(*[Arrow(boxes[i].get_bottom(), boxes[i + 1].get_top(), buff=0.05, color=c2) for i in range(len(boxes) - 1)])
                items = VGroup(items, boxes, arrows)
            if items.width > fw * 0.88:
                items.scale_to_fit_width(fw * 0.88)
            parts.append(items)
        elif s["type"] == "chart" and s.get("data"):
            # hand-built bars (Text labels only, so no LaTeX is needed)
            vals = [float(d["value"]) for d in s["data"]]
            mx, bw, hmax = max(vals) or 1, fw * 0.8 / len(vals), fw * 0.75
            bars = VGroup()
            for i, (d, v) in enumerate(zip(s["data"], vals)):
                bar = Rectangle(width=bw * 0.7, height=max(0.05, hmax * v / mx), fill_color=c2 if i % 2 else c1, fill_opacity=0.9, stroke_width=0)
                col = VGroup(Text(f"{v:,.0f}", font_size=30), bar, Text(str(d["label"])[:10], font_size=26, color=GRAY_B)).arrange(DOWN, buff=0.15)
                bars.add(col)
            bars.arrange(RIGHT, buff=bw * 0.3, aligned_edge=DOWN)
            parts.append(bars)
        elif s["type"] == "stat":
            vt = ValueTracker(0)
            unit = s.get("unit", "")
            num = always_redraw(lambda: Text(f"{int(vt.get_value()):,}{unit}", font_size=120, weight=BOLD, color=c2))
            num.tracker = vt
            parts.insert(0, num)
        elif s["type"] == "quote":
            parts = [Paragraph(s.get("quote") or s.get("heading", ""), font_size=44, line_spacing=0.8, alignment="center")]
        if s.get("body") and s["type"] not in ("quote",):
            parts.append(Text(s["body"], font_size=32, color=GRAY_B))
        g = VGroup(*parts).arrange(DOWN, buff=0.6)
        if g.width > fw * 0.9:
            g.scale_to_fit_width(fw * 0.9)
        return g

    def count(self, g, s):
        num = g[0]
        self.play(num.tracker.animate.set_value(float(s.get("value", 0))), run_time=min(1.5, s["duration"] * 0.4), rate_func=smooth)
