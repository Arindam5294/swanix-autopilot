// GSAP timeline, paused and seeked to the current frame (deterministic per-frame rendering).
import React, { useLayoutEffect, useRef } from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import gsap from "gsap";

export const useGsap = (build, deps = []) => {
  const scope = useRef(null);
  const tl = useRef(null);
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  useLayoutEffect(() => {
    const ctx = gsap.context(() => { tl.current = build(gsap.timeline({ paused: true }), scope.current); }, scope);
    return () => ctx.revert();
  }, deps);
  useLayoutEffect(() => { tl.current && tl.current.seek(frame / fps, false); }, [frame]);
  return scope;
};

export const TitleScene = ({ s, t, portrait }) => {
  const words = String(s.heading || "").split(/\s+/).filter(Boolean);
  const scope = useGsap((tl) => tl
    .from(".w", { y: 120, opacity: 0, rotateX: -80, duration: 0.7, ease: "back.out(1.7)", stagger: 0.09 })
    .from(".bar", { scaleX: 0, transformOrigin: "left center", duration: 0.6, ease: "power3.inOut" }, "-=0.3")
    .from(".sub", { y: 40, opacity: 0, duration: 0.5, ease: "power2.out" }, "-=0.2")
    .to(".w", { y: -8, duration: 1.2, ease: "sine.inOut", yoyo: true, repeat: 5, stagger: 0.05 }), [s.heading]);
  return (
    <AbsoluteFill ref={scope} style={{ justifyContent: "center", alignItems: "center", padding: 80, textAlign: "center", perspective: 900, top: portrait ? -180 : 0 }}>
      <div style={{ fontSize: portrait ? 112 : 104, fontWeight: 800, lineHeight: 1.05, letterSpacing: -2 }}>
        {words.map((w, i) => (
          <span key={i} className="w" style={{ display: "inline-block", marginRight: 24, color: i === words.length - 1 ? t.acc : undefined }}>{w}</span>
        ))}
      </div>
      <div className="bar" style={{ width: 260, height: 12, borderRadius: 6, margin: "36px auto", background: `linear-gradient(90deg, ${t.g1}, ${t.g2})` }} />
      {s.body ? <div className="sub" style={{ fontSize: 48, fontWeight: 500, color: "#b2b6c8" }}>{s.body}</div> : null}
    </AbsoluteFill>
  );
};
