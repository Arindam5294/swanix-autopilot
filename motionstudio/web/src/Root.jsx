// Motion Studio - Remotion entry. Props = the storyboard plan written by motionstudio/plan.py
// (scenes already carry exact frame counts measured from the voiceover).
import React from "react";
import { Composition } from "remotion";
import { Main } from "./Main";
import { demoPlan } from "./demo";

const SIZES = { "9:16": [1080, 1920], "16:9": [1920, 1080], "1:1": [1080, 1080] };

export const Root = () => (
  <Composition
    id="Main"
    component={Main}
    fps={30}
    width={1080}
    height={1920}
    durationInFrames={300}
    defaultProps={{ plan: demoPlan }}
    calculateMetadata={({ props }) => {
      const plan = props.plan || demoPlan;
      const fps = plan.fps || 30;
      const [width, height] = SIZES[plan.aspect] || SIZES["9:16"];
      const frames = plan.scenes.reduce((a, s) => a + Math.max(15, Math.round((s.duration || 4) * fps)), 0);
      return { durationInFrames: frames, fps, width, height };
    }}
  />
);
