// "FX" composition: one three.js scene showing the FX stack - procedural shader background, Rapier physics,
// three.quarks particles - finished with pmndrs/postprocessing (Zlib): bloom, depth of field, chromatic
// aberration, film grain, vignette, ACES tone mapping. Props: { fx } written by motionstudio/fx_run.py.
import React, { useMemo, useLayoutEffect, useRef } from "react";
import * as THREE from "three";
import { useFrame, useThree } from "@react-three/fiber";
import { ThreeCanvas } from "@remotion/three";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { loadFont } from "@remotion/google-fonts/Inter";
import { EffectComposer, RenderPass, EffectPass, BloomEffect, DepthOfFieldEffect, ChromaticAberrationEffect, NoiseEffect,
  VignetteEffect, ToneMappingEffect, ToneMappingMode, BlendFunction } from "postprocessing";
import { buildFxLayer, useFxBake } from "./layer";

const { fontFamily } = loadFont("normal", { weights: ["600", "800"], subsets: ["latin"] });
const ease = (u) => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2);

// camera keys [{t, pos:[x,y,z], target:[x,y,z], fov}] eased between keys; shake impulses [{t, amount}]
function cameraAt(keys, shakes, t) {
  let i = 0;
  while (i < keys.length - 2 && t > keys[i + 1].t) i++;
  const a = keys[i], b = keys[Math.min(i + 1, keys.length - 1)];
  const u = b === a ? 0 : ease(Math.min(1, Math.max(0, (t - a.t) / Math.max(1e-4, b.t - a.t))));
  const L = (x, y) => x.map((v, j) => v + (y[j] - v) * u);
  const pos = L(a.pos, b.pos), target = L(a.target || [0, 1, 0], b.target || [0, 1, 0]);
  let sh = 0;
  for (const s of shakes || []) if (t >= s.t) sh += (s.amount ?? 0.25) * Math.exp(-(t - s.t) * 6);
  if (sh > 1e-3) { pos[0] += Math.sin(t * 91) * sh * 0.5; pos[1] += Math.sin(t * 73 + 1) * sh * 0.4; }
  return { pos, target, fov: (a.fov ?? 40) + ((b.fov ?? 40) - (a.fov ?? 40)) * u };
}

function Scene({ fx, baked }) {
  const { gl, scene, camera } = useThree();
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const fref = useRef(frame); fref.current = frame;
  const post = fx.post || {};

  const world = useMemo(() => {
    gl.shadowMap.enabled = true; gl.shadowMap.type = THREE.PCFSoftShadowMap;
    gl.toneMapping = THREE.NoToneMapping; gl.setClearColor(fx.clear || "#05060a", 1);
    const root = new THREE.Group();
    const hemi = new THREE.HemisphereLight("#cfe3ff", "#1a1420", 0.9); root.add(hemi);
    const key = new THREE.DirectionalLight(fx.keyColor || "#fff1dc", fx.keyIntensity ?? 2.6);
    key.position.set(6, 10, 6); key.castShadow = true;
    Object.assign(key.shadow.camera, { left: -10, right: 10, top: 10, bottom: -10, near: 1, far: 40 });
    key.shadow.mapSize.set(2048, 2048); key.shadow.bias = -0.0004; root.add(key);
    const rim = new THREE.PointLight(fx.rimColor || "#ff4fd8", 30, 30); rim.position.set(-5, 4, -4); root.add(rim);
    if (fx.floor !== false) {
      // v2 floor: glossy stage with a glowing grid that fades out radially into the background (no big dark slab)
      const n = 512, g = new Uint8Array(n * n * 4), a = new Uint8Array(n * n * 4);
      for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
        const gx = Math.min(x % 32, 32 - (x % 32)), gy = Math.min(y % 32, 32 - (y % 32));
        const line = Math.max(0, 1 - Math.min(gx, gy) / 1.4);
        const r = Math.hypot(x - n / 2, y - n / 2) / (n / 2), fade = Math.max(0, 1 - r) ** 1.4;
        const v = Math.round(255 * line * fade); g.set([v, v, v, 255], (y * n + x) * 4);
        const al = Math.round(255 * Math.min(1, fade * 1.6)); a.set([al, al, al, 255], (y * n + x) * 4);
      }
      const gridTex = new THREE.DataTexture(g, n, n); gridTex.needsUpdate = true;
      const alphaTex = new THREE.DataTexture(a, n, n); alphaTex.needsUpdate = true;
      const floor = new THREE.Mesh(new THREE.PlaneGeometry(fx.floorSize || 26, fx.floorSize || 26), new THREE.MeshStandardMaterial({
        color: fx.floorColor || "#2a2f3d", roughness: 0.22, metalness: 0.55, emissive: fx.gridColor || "#3aa8ff", emissiveMap: gridTex,
        emissiveIntensity: fx.gridIntensity ?? 1.4, alphaMap: alphaTex, transparent: true }));
      floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; root.add(floor);
    }
    const layer = buildFxLayer(fx, baked, fps);
    root.add(layer.group);
    // pmndrs postprocessing chain (convolution effects need their own passes)
    const composer = new EffectComposer(gl, { frameBufferType: THREE.HalfFloatType, multisampling: post.msaa ?? 0 });
    composer.addPass(new RenderPass(scene, camera));
    const passes = [];
    if (post.dof) {
      const dof = new DepthOfFieldEffect(camera, { worldFocusDistance: post.dof.focus ?? 8, worldFocusRange: post.dof.range ?? 4, bokehScale: post.dof.bokeh ?? 3 });
      passes.push(new EffectPass(camera, dof));
    }
    const fxs = [];
    if (post.bloom !== 0) fxs.push(new BloomEffect({ intensity: post.bloom ?? 1.1, luminanceThreshold: post.bloomThreshold ?? 0.55, luminanceSmoothing: 0.2, mipmapBlur: true, radius: 0.7 }));
    fxs.push(new ToneMappingEffect({ mode: ToneMappingMode.ACES_FILMIC }));
    if (post.vignette !== 0) fxs.push(new VignetteEffect({ offset: 0.3, darkness: post.vignette ?? 0.55 }));
    let noise = null;
    if (post.grain !== 0) { noise = new NoiseEffect({ blendFunction: BlendFunction.OVERLAY, premultiply: false }); noise.blendMode.opacity.value = post.grain ?? 0.12; fxs.push(noise); }
    const main = new EffectPass(camera, ...fxs); passes.push(main);
    if (post.ca !== 0) passes.push(new EffectPass(camera, new ChromaticAberrationEffect({ offset: new THREE.Vector2(post.ca ?? 0.0012, post.ca ?? 0.0012), radialModulation: true, modulationOffset: 0.25 })));
    for (const p of passes) composer.addPass(p);
    composer.setSize(width, height);
    return { root, layer, composer, passes };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useLayoutEffect(() => () => { world.layer.dispose(); world.composer.dispose(); }, [world]);

  useFrame(() => {
    const f = fref.current, t = f / fps;
    const keys = fx.camera && fx.camera.length ? fx.camera : [{ t: 0, pos: [0, 2, 9], target: [0, 1.5, 0] }];
    const c = cameraAt(keys, fx.shakes, t);
    camera.position.set(...c.pos); camera.lookAt(new THREE.Vector3(...c.target));
    camera.fov = c.fov; camera.near = 0.1; camera.far = 200; camera.updateProjectionMatrix();
    world.layer.update(f, width, height);
    // grain + any time-driven effect: set time from the frame number, never from a wall clock
    for (const p of world.passes) if (p.fullscreenMaterial && "time" in p.fullscreenMaterial) p.fullscreenMaterial.time = t;
    world.composer.render(0);
  }, 1);

  return <primitive object={world.root} />;
}

const Titles = ({ titles = [], accent }) => {
  const f = useCurrentFrame(); const { fps, width } = useVideoConfig(); const t = f / fps;
  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", pointerEvents: "none" }}>
      {titles.map((ti, i) => {
        if (t < ti.at || t > ti.at + ti.dur) return null;
        const u = t - ti.at, o = interpolate(u, [0, 0.25, ti.dur - 0.3, ti.dur], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
        const y = interpolate(u, [0, 0.4], [40, 0], { extrapolateRight: "clamp" });
        return (
          <div key={i} style={{ position: "absolute", top: `${(ti.y ?? 0.2) * 100}%`, width: "86%", textAlign: "center", opacity: o, transform: `translateY(${y}px)`, fontFamily }}>
            {ti.kicker ? <div style={{ fontSize: width * 0.03, letterSpacing: "0.3em", fontWeight: 600, color: accent, textTransform: "uppercase", marginBottom: 18 }}>{ti.kicker}</div> : null}
            <div style={{ fontSize: width * (ti.size ?? 0.085), fontWeight: 800, color: "#fff", lineHeight: 1.02, letterSpacing: "-0.02em", textShadow: "0 6px 40px rgba(0,0,0,0.55)" }}>{ti.text}</div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

export const FXFilm = ({ fx }) => {
  const { width, height, fps, durationInFrames } = useVideoConfig();
  const baked = useFxBake(fx, fps, durationInFrames);
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {baked ? (
        <ThreeCanvas width={width} height={height} gl={{ antialias: false, powerPreference: "high-performance" }} camera={{ fov: 40, position: [0, 2, 9] }}>
          <Scene fx={fx} baked={baked} />
        </ThreeCanvas>
      ) : null}
      <Titles titles={fx.titles} accent={fx.accent || "#ffb347"} />
    </AbsoluteFill>
  );
};

export const demoFx = {
  fps: 30, aspect: "9:16", duration: 4, seed: 7,
  background: { shader: "aurora" },
  camera: [{ t: 0, pos: [0, 2.2, 10], target: [0, 1.8, 0] }, { t: 4, pos: [2, 2.6, 7.5], target: [0, 1.6, 0] }],
  physics: [{ type: "shatter", at: 1.2, pos: [0, 0, 0], size: [3, 4, 0.2], pieces: [6, 8] }],
  particles: [{ preset: "sparks", pos: [0, 2.2, 0.3], start: 1.2, burst: true }],
  post: { bloom: 1.1, grain: 0.1, vignette: 0.5, ca: 0.0012 },
  titles: [{ text: "FX", at: 0.2, dur: 1.0 }],
};
