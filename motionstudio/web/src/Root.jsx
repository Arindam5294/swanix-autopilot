// Motion Studio - Remotion entry. Props = the storyboard plan written by motionstudio/plan.py
// (scenes already carry exact frame counts measured from the voiceover).
import React from "react";
import { Composition } from "remotion";
import { Main } from "./Main";
import { demoPlan } from "./demo";
import { Cinema, demoFilm } from "./cinema/Cinema";
import { FXFilm, demoFx } from "./fx/FXFilm";

const SIZES = { "9:16": [1080, 1920], "16:9": [1920, 1080], "1:1": [1080, 1080], "4:5": [1080, 1350] };

export const Root = () => (
  <>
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
  {/* Motion Cinema: rigged characters + cinematography (motionstudio/cinema, workflow motion-cinema.yml) */}
  <Composition
    id="Cinema"
    component={Cinema}
    fps={30}
    width={1080}
    height={1920}
    durationInFrames={60}
    defaultProps={{ film: demoFilm }}
    calculateMetadata={({ props }) => {
      const film = props.film || demoFilm;
      const fps = film.fps || 30;
      const [width, height] = film.size || SIZES[film.aspect] || SIZES["9:16"];
      const end = film.shots.reduce((a, s) => Math.max(a, s.start + s.dur), 0);
      return { durationInFrames: Math.max(1, Math.round(end * fps)), fps, width, height };
    }}
  />
  {/* FX: Rapier physics + three.quarks particles + shader backgrounds + pmndrs postprocessing (motionstudio/fx_run.py) */}
  <Composition
    id="FX"
    component={FXFilm}
    fps={30}
    width={1080}
    height={1920}
    durationInFrames={120}
    defaultProps={{ fx: demoFx }}
    calculateMetadata={({ props }) => {
      const fx = props.fx || demoFx;
      const fps = fx.fps || 30;
      const [width, height] = fx.size || SIZES[fx.aspect] || SIZES["9:16"];
      return { durationInFrames: Math.max(1, Math.round((fx.duration || 4) * fps)), fps, width, height };
    }}
  />
  </>
);
