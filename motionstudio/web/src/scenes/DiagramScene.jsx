// Excalidraw-style flow diagram drawn with rough.js: boxes then arrows, one step at a time.
import React from "react";
import { AbsoluteFill, useCurrentFrame, interpolate, useVideoConfig } from "remotion";
import { rect, line, Paths } from "./rough";

export const DiagramScene = ({ s, t, frames, portrait }) => {
  const f = useCurrentFrame();
  const { width } = useVideoConfig();
  const items = (s.items || []).slice(0, 5);
  const n = Math.max(1, items.length);
  const step = Math.max(8, Math.floor((frames * 0.7) / n));
  const bw = portrait ? 720 : 360, bh = portrait ? 150 : 170;
  const pos = items.map((_, i) => portrait ? [(width - bw) / 2, 330 + i * 250] : [80 + i * ((width - 160 - bw) / Math.max(1, n - 1)), 460]);
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", top: portrait ? 160 : 120, width: "100%", textAlign: "center", fontSize: 76, fontWeight: 800 }}>{s.heading}</div>
      <svg width={width} height={2000} style={{ position: "absolute", top: 0 }}>
        {items.map((x, i) => {
          const p = interpolate(f, [i * step, i * step + step * 0.8], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const [bx, by] = pos[i];
          const next = pos[i + 1];
          const ap = interpolate(f, [i * step + step * 0.6, (i + 1) * step], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          return (
            <g key={i}>
              <Paths paths={rect(bx, by, bw, bh, { stroke: i % 2 ? t.g2 : t.g1, strokeWidth: 5, fill: "rgba(255,255,255,0.05)", fillStyle: "solid", seed: i + 2 })} progress={p} />
              <text x={bx + bw / 2} y={by + bh / 2 + 16} fill="#fff" fontSize={44} fontWeight={700} textAnchor="middle" opacity={p}>{String(x).slice(0, 26)}</text>
              {next ? <Paths paths={portrait ? line(bx + bw / 2, by + bh + 8, next[0] + bw / 2, next[1] - 8, { stroke: t.acc, strokeWidth: 5 }) : line(bx + bw + 8, by + bh / 2, next[0] - 8, next[1] + bh / 2, { stroke: t.acc, strokeWidth: 5 })} progress={ap} /> : null}
            </g>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};
