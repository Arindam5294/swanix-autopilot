// GSAP typewriter quote.
import React from "react";
import { AbsoluteFill } from "remotion";
import { useGsap } from "./TitleScene";

export const QuoteScene = ({ s, t, portrait }) => {
  const chars = Array.from(String(s.quote || s.heading || ""));
  const scope = useGsap((tl) => tl
    .from(".mark", { scale: 0, rotate: -40, duration: 0.5, ease: "back.out(2)" })
    .from(".c", { opacity: 0, duration: 0.01, stagger: 0.03 }, 0.2)
    .from(".who", { opacity: 0, x: -40, duration: 0.5 }), [s.quote]);
  return (
    <AbsoluteFill ref={scope} style={{ justifyContent: "center", padding: 100, top: portrait ? -160 : 0 }}>
      <div className="mark" style={{ fontSize: 220, lineHeight: 0.6, color: t.acc, fontWeight: 800 }}>“</div>
      <div style={{ fontSize: portrait ? 66 : 60, fontWeight: 700, lineHeight: 1.25 }}>{chars.map((c, i) => <span key={i} className="c">{c}</span>)}</div>
      {s.author ? <div className="who" style={{ fontSize: 42, color: t.g2, marginTop: 40 }}>— {s.author}</div> : null}
    </AbsoluteFill>
  );
};
