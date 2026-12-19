// Count-up number inside a rough.js ring that draws itself on.
import React from "react";
import { AbsoluteFill, useCurrentFrame, interpolate, Easing } from "remotion";
import { ellipse, Paths } from "./rough";

export const StatScene = ({ s, t, frames, portrait }) => {
  const f = useCurrentFrame();
  const v = Number(s.value) || 0;
  const p = interpolate(f, [4, Math.min(frames - 6, 45)], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const shown = Math.abs(v) >= 100 ? Math.round(v * p).toLocaleString("en-US") : (v * p).toFixed(v % 1 ? 1 : 0);
  // a short unit (%, x, +, km) sits on the number; a word unit ("heart pauses") goes on its own line below,
  // so a long unit can never push the number out of the frame
  const unit = String(s.unit || "").trim();
  const inline = unit.length <= 3 && !/\s/.test(unit);
  const label = `${s.prefix || ""}${shown}${inline ? unit : ""}`;
  const fs = Math.min(190, Math.floor(1500 / Math.max(4, label.length)));
  const ring = ellipse(400, 400, 680, 680, { stroke: t.acc, strokeWidth: 10 });
  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", top: portrait ? -160 : 0 }}>
      <svg width={800} height={800} style={{ position: "absolute" }}><g transform="translate(0,0)"><Paths paths={ring} progress={p} /></g></svg>
      <div style={{ textAlign: "center", width: 900 }}>
        <div style={{ fontSize: fs, fontWeight: 800, color: t.acc, lineHeight: 1, whiteSpace: "nowrap" }}>{label}</div>
        {!inline && unit ? <div style={{ fontSize: 64, fontWeight: 800, color: t.acc, marginTop: 10, lineHeight: 1.1, opacity: p }}>{unit}</div> : null}
        <div style={{ fontSize: 52, fontWeight: 700, marginTop: 24, opacity: p }}>{s.heading}</div>
        {s.body ? <div style={{ fontSize: 38, color: "#b2b6c8", marginTop: 14, opacity: p }}>{s.body}</div> : null}
      </div>
    </AbsoluteFill>
  );
};
