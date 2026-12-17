// One shot = one three.js world (set + cast + lights) seen through one camera move, rendered with the
// CinemaPost pipeline (motion blur, DoF, bloom, flare, leak, grade). Frame-exact and deterministic.
import React, { useMemo, useRef, useLayoutEffect } from "react";
import * as THREE from "three";
import { useFrame, useThree } from "@react-three/fiber";
import { ThreeCanvas } from "@remotion/three";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { CinemaPost } from "./post";
import { evalCamera, applyCamera } from "./camera";
import { buildCharacter } from "./characters";
import { SETS, riseUpdate } from "./sets";
import { poseAt, exprAt, blinkAt, mouthAt } from "./rig";
import { look as lookFor } from "./looks";
import { clamp, smooth, lerp, track } from "./mathx";
import { buildFxLayer, useFxBake } from "../fx/layer";

const _v = new THREE.Vector3(), _dir = new THREE.Vector3();

function World({ film, shot, baked }) {
  const { gl, scene, camera, size } = useThree();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const fref = useRef(frame);
  fref.current = frame;

  const world = useMemo(() => {
    gl.shadowMap.enabled = true;
    gl.shadowMap.type = THREE.PCFSoftShadowMap;
    gl.toneMapping = THREE.NoToneMapping;
    const paper = film.style === "papercraft";
    const set = (SETS[shot.set] || SETS.stage)({ seed: shot.seed || 1, paper });
    const root = new THREE.Group();
    root.add(set.group);
    scene.fog = set.fog;
    const pm = new THREE.PMREMGenerator(gl);
    scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environmentIntensity = shot.envIntensity ?? (paper ? 0.15 : 0.45);
    const byId = Object.fromEntries((film.characters || []).map((c) => [c.id, c]));
    const cast = (shot.cast || []).map((c, i) => {
      const spec = { ...(byId[c.id] || {}), ...(c.override || {}) };
      const ch = buildCharacter(spec, film.style);
      ch.root.position.set(...(c.pos || [0, 0, 0]));
      ch.root.rotation.y = c.rot || 0;
      root.add(ch.root);
      return { ch, c, seed: (spec.seed ?? i * 7.3) + 1 };
    });
    // key-light shadow frustum around the action
    const key = set.key;
    if (key) {
      const ctr = new THREE.Vector3(...(shot.shadowCenter || (shot.cast?.[0]?.pos) || [0, 0, 0]));
      const off = key.position.clone().sub(key.target.position).normalize().multiplyScalar(30);
      key.position.copy(ctr).add(off); key.target.position.copy(ctr); key.target.updateMatrixWorld();
      const s = shot.shadowSize || 12;
      Object.assign(key.shadow.camera, { left: -s, right: s, top: s, bottom: -s, near: 1, far: 80 });
      key.shadow.camera.updateProjectionMatrix();
      key.shadow.mapSize.set(2048, 2048); key.shadow.bias = -0.0005; key.shadow.normalBias = 0.02; key.shadow.radius = 3;
    }
    const w = gl.domElement.width, h = gl.domElement.height;
    const post = new CinemaPost(gl, w, h, film.msaa ?? 4);
    if (film.shadowMap) for (const l of [key, set.lamp].filter(Boolean)) l.shadow.mapSize.set(film.shadowMap, film.shadowMap);
    if (film.noShadows) gl.shadowMap.enabled = false;
    const prevCam = camera.clone();
    // optional FX layer (shot.fx): Rapier physics, three.quarks particles, shader background
    const fx = shot.fx ? buildFxLayer({ seed: shot.seed || 7, ...shot.fx }, baked, fps) : null;
    if (fx) root.add(fx.group);
    return { set, root, cast, post, paper, prevCam, fx };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useLayoutEffect(() => () => { world.fx?.dispose(); world.post.dispose(); scene.environment?.dispose?.(); }, [world, scene]);

  const lk = lookFor(shot.look || film.look);
  const lines = film.lines || [];

  // move everything to shot-local time tt
  const update = (tt) => {
    const gt = shot.start + tt; // film time
    const beat = (gt + (film.beatOffset || 0)) * (film.bpm || 112) / 60;
    world.set.update(tt, { beat });
    if (world.fx) world.fx.update(fref.current, size.width, size.height); // frame-exact (shutter samples reuse it)
    if (world.paper) riseUpdate(world.set.risers, tt + (shot.riseOffset ?? 0));
    const ev = evalCamera(shot.camera, tt, shot.dur);
    applyCamera(camera, ev);
    camera.near = 0.08; camera.far = 400; camera.updateProjectionMatrix();
    for (const { ch, c, seed } of world.cast) {
      if (c.path && c.path.length) {
        const x = track(c.path.map((p) => [p[0], p[1]]), tt, (u) => u), z = track(c.path.map((p) => [p[0], p[2]]), tt, (u) => u);
        const x2 = track(c.path.map((p) => [p[0], p[1]]), tt + 0.05, (u) => u), z2 = track(c.path.map((p) => [p[0], p[2]]), tt + 0.05, (u) => u);
        ch.root.position.set(x, c.pos?.[1] || 0, z);
        if (Math.hypot(x2 - x, z2 - z) > 1e-4) ch.root.rotation.y = Math.atan2(x2 - x, z2 - z);
      }
      const speaking = lines.find((l) => l.speaker === c.id && gt >= l.start && gt <= l.end);
      const m = mouthAt(film.mouth, gt * fps, !!speaking);
      const pose = poseAt(c.actions, tt, { seed, bpm: film.bpm || 112, energy: m.o });
      if (c.lookCam) {
        _v.copy(camera.position).sub(ch.root.position);
        let a = Math.atan2(_v.x, _v.z) - ch.root.rotation.y;
        a = Math.atan2(Math.sin(a), Math.cos(a));
        const wgt = typeof c.lookCam === "number" ? c.lookCam : 1;
        const kk = c.lookCamAt ? smooth((tt - c.lookCamAt) / 0.35) : 1;
        pose.hdY = lerp(pose.hdY, clamp(a * 0.7, -0.9, 0.9), wgt * kk);
        pose.hdX = lerp(pose.hdX, -0.05, wgt * kk * 0.7);
      }
      ch.pose(pose);
      const f = exprAt(c.expr, tt);
      ch.face.set(f, m, blinkAt(tt, seed), c.eyes || [0, 0]);
    }
  };

  useFrame(() => {
    const t = fref.current / fps;
    const dur = shot.dur;
    // focus: a point (or a character's head), optionally racking to another between t0 and t1
    const fpt = (spec) => {
      if (!spec) return null;
      if (typeof spec === "string" && spec.startsWith("char:")) {
        const c = world.cast.find((x) => x.c.id === spec.slice(5));
        return c ? c.ch.headWorld(new THREE.Vector3()) : null;
      }
      return new THREE.Vector3(...spec);
    };
    const ev = evalCamera(shot.camera, t, dur);
    const whip = ev.speed > 0.03;
    // previous-frame camera for screen-space camera motion blur (cheap); shutter samples add object blur
    const pc = world.prevCam;
    applyCamera(pc, evalCamera(shot.camera, t - 1 / fps, dur));
    pc.near = 0.08; pc.far = 400; pc.aspect = camera.aspect; pc.updateProjectionMatrix(); pc.updateMatrixWorld(true);
    const prevVP = new THREE.Matrix4().multiplyMatrices(pc.projectionMatrix, pc.matrixWorldInverse);
    const ms = film.objectBlur ? (shot.samples ?? 3) : 1;
    const opts = {
      samples: whip ? Math.max(ms, film.objectBlur ? 6 : 1) : ms,
      shutter: whip ? 1.0 : shot.shutter ?? 0.5,
      prevVP, cameraBlur: whip ? 1.0 : (shot.shutter ?? 0.5), maxBlur: whip ? 0.2 : 0.06,
      aperture: shot.aperture ?? 0, maxCoc: shot.maxCoc ?? 16,
      look: lk, bloom: shot.bloom, flare: shot.flare ?? 0, leak: shot.leak ?? 0, leakSeed: shot.seed || 0,
      grain: shot.grain, vignette: shot.vignette, bloomThreshold: shot.bloomThreshold,
      exposure: shot.exposure ?? 1,
    };
    let fade = 1, flash = 0;
    if (shot.fadeIn) fade *= smooth(t / shot.fadeIn);
    if (shot.fadeOut) fade *= smooth((dur - t) / shot.fadeOut);
    if (shot.flashIn) flash = Math.max(0, 1 - t / shot.flashIn);
    opts.fade = fade; opts.flash = flash;
    // update once at t to measure focus, then render all shutter samples
    update(t);
    if (shot.focus) {
      const a = fpt(shot.focus.from || shot.focus.target), b = fpt(shot.focus.to);
      let p = a;
      if (a && b) p = a.clone().lerp(b, smooth((t - (shot.focus.t0 ?? 0)) / Math.max(0.01, (shot.focus.t1 ?? dur) - (shot.focus.t0 ?? 0))));
      if (p) { camera.getWorldDirection(_dir); opts.focus = Math.max(0.2, _v.copy(p).sub(camera.position).dot(_dir)); }
    }
    world.post.render(scene, camera, update, t, fps, opts);
  }, 1);

  return <primitive object={world.root} />;
}

export const Shot = ({ film, shot }) => {
  const { width, height, fps } = useVideoConfig();
  const baked = useFxBake(shot.fx, fps, Math.round(shot.dur * fps) + 2);
  if (!baked) return null;
  return (
    <ThreeCanvas width={width} height={height} gl={{ antialias: false, powerPreference: "high-performance" }}
      camera={{ fov: 35, near: 0.08, far: 400, position: [0, 2, 8] }}>
      <World film={film} shot={shot} baked={baked} />
    </ThreeCanvas>
  );
};
