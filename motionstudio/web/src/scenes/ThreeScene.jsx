// three.js through react-three-fiber inside @remotion/three's ThreeCanvas (frame-synced, headless-safe).
import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig, interpolate, Easing } from "remotion";
import { ThreeCanvas } from "@remotion/three";

const Shape = ({ kind, color, f, fps }) => {
  const r = f / fps;
  const geo = {
    torus: <torusKnotGeometry args={[1, 0.32, 220, 32]} />,
    sphere: <icosahedronGeometry args={[1.4, 1]} />,
    cube: <boxGeometry args={[1.8, 1.8, 1.8]} />,
  }[kind] || <torusKnotGeometry args={[1, 0.32, 220, 32]} />;
  return (
    <mesh rotation={[r * 0.6, r * 0.9, 0]} scale={interpolate(f, [0, 20], [0.2, 1], { extrapolateRight: "clamp", easing: Easing.out(Easing.back(1.6)) })}>
      {geo}
      <meshStandardMaterial color={color} metalness={0.6} roughness={0.25} flatShading={kind === "sphere"} />
    </mesh>
  );
};

export const ThreeScene = ({ s, t, portrait }) => {
  const f = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  return (
    <AbsoluteFill>
      <ThreeCanvas width={width} height={height} camera={{ position: [0, 0, s.backdrop ? 7 : 5], fov: 50 }} style={{ opacity: s.backdrop ? 0.35 : 1 }}>
        <ambientLight intensity={0.5} />
        <pointLight position={[4, 4, 5]} intensity={60} color={t.g2} />
        <pointLight position={[-4, -2, 3]} intensity={40} color={t.g1} />
        <group position={[0, portrait && !s.backdrop ? 1.2 : 0, 0]}>
          <Shape kind={s.shape || "torus"} color={t.g1} f={f} fps={fps} />
        </group>
      </ThreeCanvas>
      {!s.backdrop ? (
        <div style={{ position: "absolute", bottom: portrait ? 560 : 120, width: "100%", textAlign: "center", padding: "0 80px" }}>
          <div style={{ fontSize: 80, fontWeight: 800, opacity: interpolate(f, [10, 24], [0, 1], { extrapolateRight: "clamp" }) }}>{s.heading}</div>
          {s.body ? <div style={{ fontSize: 42, color: "#b2b6c8", marginTop: 16 }}>{s.body}</div> : null}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
