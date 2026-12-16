// pixi.js (v7) particle field behind every scene. Positions are a pure function of the frame,
// so any frame renders identically in any browser tab (Remotion renders frames in parallel).
import React, { useLayoutEffect, useRef } from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import * as PIXI from "pixi.js";

const N = 70;
const rnd = (i, k) => { const x = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return x - Math.floor(x); };
const hex = (h) => parseInt(h.replace("#", ""), 16);

export const Particles = ({ t }) => {
  const ref = useRef(null);
  const app = useRef(null);
  const dots = useRef([]);
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();

  useLayoutEffect(() => {
    try {
      const a = new PIXI.Application({ view: ref.current, width, height, backgroundAlpha: 0, antialias: true,
        autoStart: false, preserveDrawingBuffer: true, sharedTicker: false });
      a.ticker.stop();
      for (let i = 0; i < N; i++) {
        const g = new PIXI.Graphics();
        g.beginFill(hex(i % 3 ? t.g1 : t.g2), 0.25 + 0.5 * rnd(i, 3));
        g.drawCircle(0, 0, 2 + 6 * rnd(i, 4));
        g.endFill();
        a.stage.addChild(g);
        dots.current.push(g);
      }
      app.current = a;
    } catch (e) {
      console.warn("pixi unavailable, skipping particles", e); // never block a render on WebGL
    }
    return () => { app.current && app.current.destroy(false, { children: true }); app.current = null; dots.current = []; };
  }, [width, height, t.g1, t.g2]);

  useLayoutEffect(() => {
    const a = app.current;
    if (!a) return;
    const sec = frame / fps;
    dots.current.forEach((g, i) => {
      const sp = 20 + 60 * rnd(i, 5);
      g.x = (rnd(i, 1) * width + Math.sin(sec * 0.6 + i) * 30) % width;
      g.y = (((rnd(i, 2) * height - sec * sp) % height) + height) % height;
      g.alpha = 0.35 + 0.35 * Math.sin(sec * 2 + i);
    });
    a.renderer.render(a.stage);
  }, [frame]);

  return <AbsoluteFill><canvas ref={ref} width={width} height={height} style={{ width, height }} /></AbsoluteFill>;
};
