// Closing call-to-action: GSAP pop-in button with a looping pulse.
import React from "react";
import { AbsoluteFill } from "remotion";
import { useGsap } from "./TitleScene";

export const CtaScene = ({ s, t, portrait }) => {
  const scope = useGsap((tl) => tl
    .from(".h", { y: 80, opacity: 0, duration: 0.6, ease: "power3.out" })
    .from(".btn", { scale: 0, duration: 0.6, ease: "elastic.out(1, 0.5)" }, "-=0.2")
    .to(".btn", { scale: 1.06, duration: 0.5, yoyo: true, repeat: 9, ease: "sine.inOut" }), [s.heading]);
  return (
    <AbsoluteFill ref={scope} style={{ justifyContent: "center", alignItems: "center", textAlign: "center", padding: 90, top: portrait ? -160 : 0 }}>
      <div className="h" style={{ fontSize: 96, fontWeight: 800, lineHeight: 1.1 }}>{s.heading}</div>
      {s.body ? (
        <div className="btn" style={{ marginTop: 60, padding: "34px 64px", borderRadius: 999, fontSize: 52, fontWeight: 800, color: "#0b0b14",
          background: `linear-gradient(90deg, ${t.g1}, ${t.g2})`, boxShadow: `0 0 80px ${t.g1}88` }}>{s.body}</div>
      ) : null}
    </AbsoluteFill>
  );
};
