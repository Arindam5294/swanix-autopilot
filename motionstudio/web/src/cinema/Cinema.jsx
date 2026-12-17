// Motion Cinema composition: shots in sequence (each its own 3D world + camera + grade), 2D overlays on top.
// Props: { film } written by motionstudio/cinema/director.py (see skills/cinematography.md for the schema).
import React from "react";
import { AbsoluteFill, Sequence, useCurrentFrame, useVideoConfig } from "remotion";
import { loadFont } from "@remotion/google-fonts/Inter";
import { Shot } from "./Shot";
import { Title, Captions, Doodles, Letterbox } from "./Overlays";

const { fontFamily } = loadFont("normal", { weights: ["600", "800"], subsets: ["latin"] });

const Overlays = ({ film }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = f / fps;
  const accent = film.design?.accent || "#ffd166";
  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <Doodles doodles={film.doodles} t={t} />
      {(film.titles || []).map((ti, i) => <Title key={i} title={ti} t={t} fontFamily={fontFamily} accent={accent} />)}
      {film.captions !== false ? <Captions lines={film.lines} t={t} fontFamily={fontFamily} accent={accent} /> : null}
      {film.letterbox ? <Letterbox ratio={film.letterbox} /> : null}
    </AbsoluteFill>
  );
};

export const Cinema = ({ film }) => {
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {film.shots.map((s, i) => (
        <Sequence key={i} from={Math.round(s.start * fps)} durationInFrames={Math.max(1, Math.round((s.start + s.dur) * fps) - Math.round(s.start * fps))}>
          <Shot film={film} shot={s} />
        </Sequence>
      ))}
      <Overlays film={film} />
    </AbsoluteFill>
  );
};

export const demoFilm = {
  fps: 30, aspect: "9:16", style: "blocky", look: "neon-night", bpm: 112,
  characters: [{ id: "a", colors: { shirt: "#ef4444" } }],
  shots: [{ set: "stage", start: 0, dur: 2, cast: [{ id: "a", pos: [0, 0, 0], actions: [{ t: 0, a: "dance", v: "bounce" }], expr: [{ t: 0, e: "happy" }] }],
    camera: { move: "orbit", orbit: { center: [0, 0, 0], r0: 6, h0: 1.6, a0: -0.4, a1: 0.4 } }, aperture: 6, focus: { target: "char:a" } }],
  lines: [], titles: [{ text: "Motion Cinema", at: 0.2, dur: 1.6 }],
};
