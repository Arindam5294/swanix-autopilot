// 2D layers over the 3D picture: kinetic title cards, word-timed captions, self-drawing doodles,
// letterbox. Doodles are drawn on with stroke-dash reveal and "boil" (the rough.js seed changes every
// 3 frames, so the line shimmers like hand-drawn animation) - the self-drawing doodle idea comes from
// alexgreensh/anidoodle (Apache-2.0); this implementation is new and uses rough.js (MIT).
import React from "react";
import { AbsoluteFill, interpolate, Easing, useCurrentFrame, useVideoConfig } from "remotion";
import rough from "roughjs/bin/rough";

const gen = rough.generator();
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));

export const Title = ({ title, fontFamily, t, accent }) => {
  const { width, height } = useVideoConfig();
  const local = t - (title.at || 0), dur = title.dur || 2;
  if (local < 0 || local > dur) return null;
  const portrait = height > width;
  const words = String(title.text).split(" ");
  const base = (title.size || (portrait ? 0.075 : 0.07)) * (portrait ? width : height) * (portrait ? 1.35 : 1);
  const outK = clamp((dur - local) / 0.25);
  const pos = title.pos || "center";
  const top = pos === "top" ? "14%" : pos === "lower" ? "64%" : "40%";
  const kinds = title.style || "kinetic";
  return (
    <div style={{ position: "absolute", left: 0, right: 0, top, padding: `0 ${width * 0.07}px`, textAlign: "center",
      fontFamily, fontWeight: 800, color: "#fff", fontSize: base, lineHeight: 1.06, letterSpacing: "-0.02em",
      textShadow: "0 6px 30px rgba(0,0,0,0.55), 0 2px 6px rgba(0,0,0,0.6)", opacity: outK, filter: `blur(${(1 - outK) * 10}px)` }}>
      {kinds === "card" ? (
        <span style={{ display: "inline-block", padding: "0.18em 0.45em", borderRadius: "0.28em", background: title.bg || "rgba(10,10,18,0.72)",
          backdropFilter: "blur(6px)", border: `2px solid ${accent}55`, transform: `scale(${interpolate(local, [0, 0.35], [0.85, 1], { extrapolateRight: "clamp", easing: Easing.out(Easing.back(1.8)) })})` }}>
          {words.map((w, i) => <span key={i} style={{ color: (title.accentWords || []).includes(i) ? accent : "#fff" }}>{w}{i < words.length - 1 ? " " : ""}</span>)}
        </span>
      ) : words.map((w, i) => {
        const k = clamp((local - i * 0.07) / 0.32);
        const e = Easing.out(Easing.cubic)(k);
        return (
          <span key={i} style={{ display: "inline-block", marginRight: "0.25em", opacity: e, transform: `translateY(${(1 - e) * 0.45}em) scale(${0.92 + 0.08 * e})`,
            filter: `blur(${(1 - e) * 12}px)`, color: (title.accentWords || []).includes(i) ? accent : "#fff" }}>{w}</span>
        );
      })}
    </div>
  );
};

export const Captions = ({ lines, t, fontFamily, accent }) => {
  const { width, height } = useVideoConfig();
  const portrait = height > width;
  const line = (lines || []).find((l) => t >= l.start - 0.05 && t <= l.end + 0.25 && l.caption !== false);
  if (!line) return null;
  const words = line.words && line.words.length ? line.words : (() => {
    const ws = line.text.split(/\s+/), span = Math.max(0.3, line.end - line.start);
    return ws.map((w, i) => ({ w, s: line.start + (span * i) / ws.length, e: line.start + (span * (i + 1)) / ws.length }));
  })();
  // groups of up to 4 words, current group only
  const groups = []; let cur = [];
  words.forEach((w) => { cur.push(w); if (cur.length >= 4 || /[.,!?]$/.test(w.w)) { groups.push(cur); cur = []; } });
  if (cur.length) groups.push(cur);
  const g = groups.find((gr) => t <= gr[gr.length - 1].e + 0.12) || groups[groups.length - 1];
  const inK = clamp((t - g[0].s + 0.05) / 0.12);
  const size = (portrait ? 0.062 : 0.045) * (portrait ? width : height) * (portrait ? 1 : 1.2);
  return (
    <div style={{ position: "absolute", left: 0, right: 0, top: portrait ? "71%" : "80%", textAlign: "center", padding: `0 ${width * 0.08}px`,
      fontFamily, fontWeight: 800, fontSize: size, color: "#fff", lineHeight: 1.15, letterSpacing: "-0.01em",
      textShadow: "0 0 2px #000, 0 3px 0 rgba(0,0,0,0.85), 0 8px 22px rgba(0,0,0,0.6)", transform: `scale(${0.94 + 0.06 * inK})`, opacity: inK }}>
      {g.map((w, i) => {
        const on = t >= w.s && t <= w.e + 0.06;
        return <span key={i} style={{ display: "inline-block", marginRight: "0.28em", color: on ? accent : "#fff", transform: `translateY(${on ? -0.04 : 0}em) scale(${on ? 1.08 : 1})` }}>{w.w.toUpperCase()}</span>;
      })}
    </div>
  );
};

const doodleShapes = (d, seed, W, H) => {
  const x = d.x * W, y = d.y * H, w = (d.w || 0.3) * W, h = (d.h || 0.1) * H;
  const o = { roughness: d.rough ?? 1.8, bowing: 1.4, seed, stroke: d.color || "#ffd166", strokeWidth: d.width || W * 0.008 };
  switch (d.kind) {
    case "circle": return [gen.ellipse(x, y, w, h, o)];
    case "underline": return [gen.linearPath([[x - w / 2, y], [x + w / 2, y + h * 0.1]], o), gen.linearPath([[x - w / 2 + w * 0.08, y + h * 0.35], [x + w / 2 - w * 0.05, y + h * 0.42]], { ...o, strokeWidth: o.strokeWidth * 0.7 })];
    case "arrow": {
      const x2 = x + w, y2 = y + h, a = Math.atan2(y2 - y, x2 - x), L = Math.min(W, H) * 0.05;
      return [gen.curve([[x, y], [(x + x2) / 2 + h * 0.3, (y + y2) / 2 - w * 0.15], [x2, y2]], o),
        gen.linearPath([[x2 - L * Math.cos(a - 0.5), y2 - L * Math.sin(a - 0.5)], [x2, y2], [x2 - L * Math.cos(a + 0.5), y2 - L * Math.sin(a + 0.5)]], o)];
    }
    case "stars": return [0, 1, 2].map((i) => { const cx = x + (i - 1) * w * 0.4, cy = y + (i % 2) * h * 0.4, r = Math.min(W, H) * (0.025 + 0.01 * (i % 2));
      const pts = []; for (let k = 0; k < 10; k++) { const rr = k % 2 ? r * 0.45 : r, an = -Math.PI / 2 + (k * Math.PI) / 5; pts.push([cx + Math.cos(an) * rr, cy + Math.sin(an) * rr]); } pts.push(pts[0]);
      return gen.linearPath(pts, o); });
    case "scribble": { const pts = []; for (let k = 0; k < 14; k++) pts.push([x - w / 2 + (w * k) / 13, y + (k % 2 ? -h / 2 : h / 2)]); return [gen.curve(pts, o)]; }
    case "zzz": case "lines": default: return [0, 1, 2].map((i) => gen.linearPath([[x + i * w * 0.18, y - h / 2 + i * h * 0.15], [x + i * w * 0.18 + w * 0.12, y - h / 2 + i * h * 0.15 - h * 0.25]], o));
  }
};

export const Doodles = ({ doodles, t }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const live = (doodles || []).filter((d) => t >= d.t && t <= d.t + (d.dur || 1.5));
  if (!live.length) return null;
  const boil = Math.floor(frame / 3);
  return (
    <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
      {live.map((d, i) => {
        const local = t - d.t, draw = clamp(local / (d.draw || 0.45)), out = clamp((d.t + (d.dur || 1.5) - t) / 0.2);
        const sets = doodleShapes(d, 11 + i * 7 + (boil % 3), width, height).map((s) => gen.toPaths(s));
        return (
          <g key={i} opacity={out} style={{ filter: `drop-shadow(0 3px 6px rgba(0,0,0,0.45))` }}>
            {sets.flat().map((p, j) => (
              <path key={j} d={p.d} stroke={p.stroke} strokeWidth={p.strokeWidth} fill="none" strokeLinecap="round" strokeLinejoin="round"
                pathLength={1} strokeDasharray={1} strokeDashoffset={1 - clamp(draw * (sets.length) - j * 0.6)} />
            ))}
          </g>
        );
      })}
    </svg>
  );
};

export const Letterbox = ({ ratio = 2.39 }) => {
  const { width, height } = useVideoConfig();
  const bar = Math.max(0, (height - width / ratio) / 2);
  if (bar < 2) return null;
  return (<><div style={{ position: "absolute", left: 0, right: 0, top: 0, height: bar, background: "#000" }} /><div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: bar, background: "#000" }} /></>);
};
