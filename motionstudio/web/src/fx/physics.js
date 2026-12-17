// Rapier (Apache-2.0, https://rapier.rs) rigid-body physics, frame-stepped and baked.
// The whole simulation runs once from t=0 with a fixed timestep tied to the video frame rate
// (fps x SUBSTEPS steps per second) and every body's pose is stored per frame. Remotion renders frames
// out of order across several browser tabs; each tab bakes the same deterministic result and only reads
// the cache, so every frame is identical no matter which tab renders it.
//
// Presets (brief JSON "physics": [...]):
//   shatter  - a wall / pane split into irregular chunks that is hit at `at` and flies apart
//   collapse - a stack of crates that is knocked down at `at`
//   crates   - crates dropped from above, one after another, from `at`
//   debris   - an explosion of small chunks from a point at `at`
import RAPIER from "@dimforge/rapier3d-compat";
import { mulberry } from "./rng";

const SUBSTEPS = 4;
let ready = null;
export const initPhysics = () => (ready = ready || RAPIER.init());
const CACHE = new Map();

function bodiesFor(spec, rand) {
  const out = []; // {size, pos, rot?, color, dynamicAt, impulse?, torque?}
  const at = spec.at ?? 1;
  const color = spec.color;
  const P = spec.pos || [0, 0, 0];
  if (spec.type === "shatter") {
    const [w, h, d] = spec.size || [3, 4, 0.25];
    const [nx, ny] = spec.pieces || [7, 9];
    // irregular grid: jitter the cut lines so chunks are not identical
    const cuts = (n, len) => { const c = [0]; for (let i = 1; i < n; i++) c.push((i + (rand() - 0.5) * 0.6) / n * len); c.push(len); return c; };
    const xs = cuts(nx, w), ys = cuts(ny, h);
    const hit = spec.hit || [P[0], P[1] + h * 0.55, P[2]];
    for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) {
      const sx = xs[i + 1] - xs[i], sy = ys[j + 1] - ys[j];
      const pos = [P[0] - w / 2 + xs[i] + sx / 2, P[1] + ys[j] + sy / 2, P[2]];
      const dx = pos[0] - hit[0], dy = pos[1] - hit[1];
      const dist = Math.hypot(dx, dy) + 0.3;
      const f = (spec.force ?? 6) / dist;
      out.push({ size: [sx * 0.97, sy * 0.97, d], pos, color, dynamicAt: at + dist * 0.015,
        impulse: [dx * f * 0.35 + (rand() - 0.5), dy * f * 0.25 + rand() * 0.8, -(spec.dir ?? 1) * f * (0.6 + rand() * 0.6)],
        torque: [(rand() - 0.5) * f * 0.2, (rand() - 0.5) * f * 0.2, (rand() - 0.5) * f * 0.2] });
    }
  } else if (spec.type === "collapse") {
    const [cols, rows] = spec.grid || [3, 5];
    const s = spec.crate ?? 0.8;
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
      const pos = [P[0] + (c - (cols - 1) / 2) * s * 1.02 + (r % 2 ? s * 0.1 : 0), P[1] + s / 2 + r * s * 1.001, P[2]];
      const kick = r <= 1 ? spec.force ?? 7 : 0;
      out.push({ size: [s, s, s], pos, color, dynamicAt: 0, impulse: kick ? [(spec.dir ?? 1) * kick * (0.6 + rand() * 0.5), 0.5, (rand() - 0.5) * 2] : null, impulseAt: at });
    }
  } else if (spec.type === "crates") {
    const n = spec.count ?? 8, s = spec.crate ?? 0.7;
    for (let i = 0; i < n; i++) out.push({ size: [s, s, s], pos: [P[0] + (rand() - 0.5) * (spec.spread ?? 2.5), P[1] + 5 + i * 0.9, P[2] + (rand() - 0.5) * (spec.spread ?? 2.5)],
      rot: [rand() * 3, rand() * 3, rand() * 3], color, dynamicAt: at + i * (spec.every ?? 0.18) });
  } else if (spec.type === "debris") {
    const n = spec.count ?? 40;
    for (let i = 0; i < n; i++) {
      const s = 0.08 + rand() * 0.22, th = rand() * Math.PI * 2, ph = rand() * Math.PI * 0.5, f = (spec.force ?? 5) * (0.4 + rand());
      out.push({ size: [s, s * (0.5 + rand()), s * (0.5 + rand())], pos: [P[0] + (rand() - 0.5) * 0.3, P[1] + 0.5 + rand() * 0.3, P[2] + (rand() - 0.5) * 0.3],
        rot: [rand() * 3, rand() * 3, rand() * 3], color, dynamicAt: at, hiddenBefore: true,
        impulse: [Math.cos(th) * Math.cos(ph) * f * s, Math.sin(ph) * f * s * 1.4, Math.sin(th) * Math.cos(ph) * f * s], torque: [(rand() - 0.5) * s, (rand() - 0.5) * s, (rand() - 0.5) * s] });
    }
  }
  return out;
}

const quatFromEuler = (x, y, z) => {
  const c1 = Math.cos(x / 2), c2 = Math.cos(y / 2), c3 = Math.cos(z / 2), s1 = Math.sin(x / 2), s2 = Math.sin(y / 2), s3 = Math.sin(z / 2);
  return { x: s1 * c2 * c3 + c1 * s2 * s3, y: c1 * s2 * c3 - s1 * c2 * s3, z: c1 * c2 * s3 + s1 * s2 * c3, w: c1 * c2 * c3 - s1 * s2 * s3 };
};

// -> [{type, color, bodies: [{size, hiddenBefore, at, pos: Float32Array(frames*3), rot: Float32Array(frames*4)}]}]
export function bake(specs, fps, frames, seed = 7) {
  const key = JSON.stringify([specs, fps, frames, seed]);
  if (CACHE.has(key)) return CACHE.get(key);
  const world = new RAPIER.World({ x: 0, y: -9.81, z: 0 });
  world.timestep = 1 / (fps * SUBSTEPS);
  world.createCollider(RAPIER.ColliderDesc.cuboid(60, 0.5, 60).setTranslation(0, -0.5, 0).setFriction(0.8));
  const groups = specs.map((spec, gi) => {
    const rand = mulberry(seed * 1009 + gi * 31 + 1);
    const defs = bodiesFor(spec, rand);
    const items = defs.map((b) => {
      const q = b.rot ? quatFromEuler(...b.rot) : { x: 0, y: 0, z: 0, w: 1 };
      const desc = (b.dynamicAt > 0 ? RAPIER.RigidBodyDesc.fixed() : RAPIER.RigidBodyDesc.dynamic())
        .setTranslation(...b.pos).setRotation(q).setLinearDamping(0.05).setAngularDamping(0.1).setCcdEnabled(true);
      const body = world.createRigidBody(desc);
      world.createCollider(RAPIER.ColliderDesc.cuboid(b.size[0] / 2, b.size[1] / 2, b.size[2] / 2).setDensity(spec.density ?? 1).setFriction(0.7).setRestitution(spec.bounce ?? 0.15), body);
      return { b, body, live: !(b.dynamicAt > 0), kicked: false, pos: new Float32Array(frames * 3), rot: new Float32Array(frames * 4) };
    });
    return { spec, items };
  });
  for (let f = 0; f < frames; f++) {
    for (const g of groups) for (const it of g.items) {
      const p = it.body.translation(), r = it.body.rotation();
      it.pos.set([p.x, p.y, p.z], f * 3); it.rot.set([r.x, r.y, r.z, r.w], f * 4);
    }
    for (let s = 0; s < SUBSTEPS; s++) {
      const t = (f * SUBSTEPS + s) / (fps * SUBSTEPS);
      for (const g of groups) for (const it of g.items) {
        if (!it.live && t >= it.b.dynamicAt) {
          it.body.setBodyType(RAPIER.RigidBodyType.Dynamic, true); it.live = true;
          if (it.b.impulse && it.b.impulseAt == null) { it.body.applyImpulse({ x: it.b.impulse[0], y: it.b.impulse[1], z: it.b.impulse[2] }, true); it.kicked = true; }
          if (it.b.torque) it.body.applyTorqueImpulse({ x: it.b.torque[0], y: it.b.torque[1], z: it.b.torque[2] }, true);
        }
        if (it.live && !it.kicked && it.b.impulse && it.b.impulseAt != null && t >= it.b.impulseAt) {
          const m = it.body.mass();
          it.body.applyImpulse({ x: it.b.impulse[0] * m, y: it.b.impulse[1] * m, z: it.b.impulse[2] * m }, true); it.kicked = true;
        }
      }
      world.step();
    }
  }
  const res = groups.map((g) => ({ type: g.spec.type, color: g.spec.color, material: g.spec.material,
    bodies: g.items.map((it) => ({ size: it.b.size, hiddenBefore: !!it.b.hiddenBefore, at: it.b.dynamicAt, pos: it.pos, rot: it.rot })) }));
  world.free();
  CACHE.set(key, res);
  return res;
}
