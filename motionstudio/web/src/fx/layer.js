// FX layer = shader background + Rapier physics (baked) + three.quarks particles, driven by frame number.
// Used by the standalone FX composition (FXFilm.jsx) and by Motion Cinema shots (shot.fx).
import * as THREE from "three";
import { useEffect, useState } from "react";
import { continueRender, delayRender } from "remotion";
import { initPhysics, bake } from "./physics";
import { ParticleLayer } from "./particles";
import { shaderBackground } from "./shaders";

const MATS = {
  // v2 glass: near-clear body with a strong sheen (iridescence + clearcoat); the glowing bevels come from EDGE below
  glass: (c) => new THREE.MeshPhysicalMaterial({ color: c || "#dff4ff", roughness: 0.03, metalness: 0.1, transparent: true, opacity: 0.32,
    clearcoat: 1, clearcoatRoughness: 0.02, iridescence: 0.8, iridescenceIOR: 1.6, specularIntensity: 1, envMapIntensity: 1.5,
    emissive: c || "#9fe3ff", emissiveIntensity: 0.06, side: THREE.DoubleSide, depthWrite: false }),
  crate: (c) => new THREE.MeshStandardMaterial({ color: c || "#b07a3c", roughness: 0.85 }),
  concrete: (c) => new THREE.MeshStandardMaterial({ color: c || "#9a9a9e", roughness: 0.95 }),
  neon: (c) => new THREE.MeshStandardMaterial({ color: c || "#ff2bd6", roughness: 0.4, emissive: c || "#ff2bd6", emissiveIntensity: 1.6 }),
};
// glowing bevel on every face of a shard: reads as cut glass instead of flat pale tiles
const EDGE = (c) => new THREE.ShaderMaterial({
  uniforms: { col: { value: new THREE.Color(c || "#bff3ff") } }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  vertexShader: "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0); }",
  fragmentShader: "uniform vec3 col; varying vec2 vUv; void main(){ vec2 e = min(vUv, 1.0 - vUv); float d = min(e.x, e.y);" +
    " float a = smoothstep(0.09, 0.0, d) * 0.9 + smoothstep(0.35, 0.0, d) * 0.12; gl_FragColor = vec4(col * 2.2, a); }",
});
const DEFAULT_MAT = { shatter: "glass", collapse: "crate", crates: "crate", debris: "concrete" };

// React hook: bake physics once (async wasm init) before the first frame renders
export function useFxBake(fx, fps, frames) {
  const need = !!(fx && fx.physics && fx.physics.length);
  const [data, setData] = useState(null);
  const [handle] = useState(() => (need ? delayRender("baking Rapier physics") : null));
  useEffect(() => {
    if (!need) return;
    let on = true;
    initPhysics().then(() => {
      const d = bake(fx.physics, fps, frames + 1, fx.seed ?? 7);
      if (on) setData(d);
      continueRender(handle);
    }).catch((e) => { console.error(e); continueRender(handle); });
    return () => { on = false; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return need ? data : [];
}

const _m = new THREE.Matrix4(), _p = new THREE.Vector3(), _q = new THREE.Quaternion(), _s = new THREE.Vector3();

export function buildFxLayer(fx, baked, fps) {
  const group = new THREE.Group();
  const bg = fx.background ? shaderBackground({ ...fx.background, seed: fx.seed }) : null;
  if (bg) group.add(bg.mesh);
  const meshes = (baked || []).map((g) => {
    const geo = new THREE.BoxGeometry(1, 1, 1);
    const m = (MATS[g.material || DEFAULT_MAT[g.type]] || MATS.crate)(g.color);
    const im = new THREE.InstancedMesh(geo, m, g.bodies.length);
    im.castShadow = true; im.receiveShadow = true; im.frustumCulled = false;
    group.add(im);
    let edge = null;
    if ((g.material || DEFAULT_MAT[g.type]) === "glass") {
      edge = new THREE.InstancedMesh(geo, EDGE(g.edgeColor), g.bodies.length); edge.frustumCulled = false; edge.renderOrder = 5; group.add(edge);
      im.castShadow = false;
    }
    return { g, im, geo, m, edge };
  });
  const parts = fx.particles && fx.particles.length ? new ParticleLayer(fx.particles, fps, fx.seed ?? 7) : null;
  if (parts) group.add(parts.group);
  return {
    group, bg,
    update(frame, w, h) {
      const t = frame / fps;
      if (bg) bg.update(t, w, h);
      for (const { g, im, edge } of meshes) {
        g.bodies.forEach((b, i) => {
          const f = Math.min(frame, b.pos.length / 3 - 1);
          _p.fromArray(b.pos, f * 3); _q.fromArray(b.rot, f * 4);
          const hide = b.hiddenBefore && t < b.at;
          _s.set(...b.size).multiplyScalar(hide ? 1e-4 : 1);
          im.setMatrixAt(i, _m.compose(_p, _q, _s));
          if (edge) edge.setMatrixAt(i, _m);
        });
        im.instanceMatrix.needsUpdate = true;
        if (edge) edge.instanceMatrix.needsUpdate = true;
      }
      if (parts) parts.seek(frame);
    },
    dispose() { bg?.dispose(); parts?.dispose(); for (const x of meshes) { x.geo.dispose(); x.m.dispose(); x.edge?.material.dispose(); } },
  };
}
