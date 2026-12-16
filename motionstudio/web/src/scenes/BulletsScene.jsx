// anime.js v3 timeline (autoplay off) seeked in milliseconds each frame.
import React, { useLayoutEffect, useRef } from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import anime from "animejs/lib/anime.es.js";

export const BulletsScene = ({ s, t, frames, portrait }) => {
  const items = (s.items || []).slice(0, 6);
  const root = useRef(null);
  const tl = useRef(null);
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  useLayoutEffect(() => {
    const el = root.current;
    const gap = Math.min(900, ((frames / fps) * 1000 * 0.6) / Math.max(1, items.length));
    tl.current = anime.timeline({ autoplay: false, easing: "easeOutExpo" })
      .add({ targets: el.querySelectorAll(".h"), translateY: [-60, 0], opacity: [0, 1], duration: 600 })
      .add({ targets: el.querySelectorAll(".it"), translateX: [-140, 0], opacity: [0, 1], scale: [0.9, 1], duration: 700, delay: anime.stagger(gap) }, 200)
      .add({ targets: el.querySelectorAll(".dot"), scale: [0, 1], rotate: [-180, 0], duration: 600, delay: anime.stagger(gap) }, 300);
  }, [frames, items.length]);
  useLayoutEffect(() => { tl.current && tl.current.seek((frame / fps) * 1000); }, [frame]);
  return (
    <AbsoluteFill ref={root} style={{ padding: portrait ? "220px 90px" : "120px 160px", justifyContent: portrait ? "flex-start" : "center" }}>
      <div className="h" style={{ fontSize: 84, fontWeight: 800, marginBottom: 60 }}>{s.heading}</div>
      {items.map((x, i) => (
        <div key={i} className="it" style={{ display: "flex", alignItems: "center", fontSize: portrait ? 56 : 52, fontWeight: 700, margin: "22px 0",
          padding: "26px 34px", borderRadius: 28, background: "rgba(255,255,255,0.06)", border: `2px solid ${t.g1}55` }}>
          <div className="dot" style={{ width: 54, height: 54, minWidth: 54, borderRadius: 16, marginRight: 30, background: `linear-gradient(135deg, ${t.g1}, ${t.g2})`,
            display: "flex", alignItems: "center", justifyContent: "center", fontSize: 30, color: "#0b0b14" }}>{i + 1}</div>
          {x}
        </div>
      ))}
    </AbsoluteFill>
  );
};
