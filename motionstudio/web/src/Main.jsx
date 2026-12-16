import React from "react";
import { AbsoluteFill, Sequence, useVideoConfig, useCurrentFrame, interpolate, Easing } from "remotion";
import { loadFont } from "@remotion/google-fonts/Poppins";
import { theme } from "./theme";
import { Particles } from "./scenes/Particles";
import { TitleScene } from "./scenes/TitleScene";
import { BulletsScene } from "./scenes/BulletsScene";
import { StatScene } from "./scenes/StatScene";
import { ChartScene } from "./scenes/ChartScene";
import { DiagramScene } from "./scenes/DiagramScene";
import { ThreeScene } from "./scenes/ThreeScene";
import { QuoteScene } from "./scenes/QuoteScene";
import { CtaScene } from "./scenes/CtaScene";

const { fontFamily } = loadFont("normal", { weights: ["500", "700", "800"], subsets: ["latin"] });

const MAP = {
  title: TitleScene, hook: TitleScene, bullets: BulletsScene, list: BulletsScene, stat: StatScene,
  chart: ChartScene, diagram: DiagramScene, three: ThreeScene, quote: QuoteScene, cta: CtaScene,
};

const Wrap = ({ children, frames }) => {
  // shared enter/exit: quick fade + slight scale, so cuts never feel hard
  const f = useCurrentFrame();
  const o = interpolate(f, [0, 8, frames - 8, frames], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const s = interpolate(f, [0, 12], [1.04, 1], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  return <AbsoluteFill style={{ opacity: o, transform: `scale(${s})` }}>{children}</AbsoluteFill>;
};

export const Main = ({ plan }) => {
  const { fps, width, height } = useVideoConfig();
  const t = theme(plan.theme);
  let from = 0;
  const portrait = height > width;
  return (
    <AbsoluteFill style={{ background: `radial-gradient(120% 80% at 50% 20%, ${t.bg2}, ${t.bg})`, fontFamily, color: "#f6f6fa" }}>
      <Particles t={t} />
      {plan.scenes.map((s, i) => {
        const frames = Math.max(15, Math.round((s.duration || 4) * fps));
        const C = MAP[s.type] || TitleScene;
        const seq = (
          <Sequence key={i} from={from} durationInFrames={frames} name={`${i + 1}:${s.type}`}>
            <Wrap frames={frames}>
              {plan.style === "three" && s.type !== "three" ? <ThreeScene s={{ ...s, backdrop: true }} t={t} frames={frames} portrait={portrait} /> : null}
              <C s={s} t={t} frames={frames} portrait={portrait} />
            </Wrap>
          </Sequence>
        );
        from += frames;
        return seq;
      })}
      <Progress t={t} total={from} />
    </AbsoluteFill>
  );
};

const Progress = ({ t, total }) => {
  const f = useCurrentFrame();
  return <div style={{ position: "absolute", top: 0, left: 0, height: 10, width: `${(100 * f) / Math.max(1, total)}%`, background: `linear-gradient(90deg, ${t.g1}, ${t.g2})` }} />;
};
