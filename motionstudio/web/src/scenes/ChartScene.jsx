// Hand-drawn bar chart: rough.js hachure bars grow with eased timing, values count up.
import React from "react";
import { AbsoluteFill, useCurrentFrame, interpolate, Easing, useVideoConfig } from "remotion";
import { rect, line, Paths } from "./rough";

export const ChartScene = ({ s, t, frames, portrait }) => {
  const f = useCurrentFrame();
  const { width } = useVideoConfig();
  const data = (s.data || []).slice(0, 6);
  const max = Math.max(1, ...data.map((d) => Number(d.value) || 0));
  const W = width - 160, H = portrait ? 900 : 620, bw = W / Math.max(1, data.length);
  return (
    <AbsoluteFill style={{ padding: portrait ? "200px 80px" : "80px 80px" }}>
      <div style={{ fontSize: 76, fontWeight: 800, marginBottom: 40 }}>{s.heading}</div>
      <svg width={W} height={H + 120}>
        <Paths paths={line(0, H, W, H, { stroke: "#b2b6c8", strokeWidth: 4 })} progress={interpolate(f, [0, 12], [0, 1], { extrapolateRight: "clamp" })} />
        {data.map((d, i) => {
          const p = interpolate(f, [8 + i * 6, 34 + i * 6], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.back(1.4)) });
          const h = (H - 60) * ((Number(d.value) || 0) / max) * p;
          const x = i * bw + bw * 0.15, w = bw * 0.7;
          const col = i === data.length - 1 ? t.acc : i % 2 ? t.g2 : t.g1;
          return (
            <g key={i}>
              <Paths paths={rect(x, H - h, w, Math.max(2, h), { fill: col, fillStyle: "hachure", hachureGap: 10, stroke: col, strokeWidth: 4, seed: i + 1 })} />
              <text x={x + w / 2} y={H - h - 18} fill="#fff" fontSize={38} fontWeight={800} textAnchor="middle" opacity={p}>{Math.round((Number(d.value) || 0) * p).toLocaleString("en-US")}{s.unit || ""}</text>
              <text x={x + w / 2} y={H + 54} fill="#b2b6c8" fontSize={34} fontWeight={600} textAnchor="middle">{String(d.label).slice(0, 12)}</text>
            </g>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};
