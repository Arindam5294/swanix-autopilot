// three.quarks (MIT, https://github.com/Alchemist0823/three.quarks) particle presets, made deterministic:
// Math.random is replaced by a seeded RNG while quarks runs, the system is stepped with a fixed dt of one
// video frame, and when Remotion asks for an earlier frame (frames render out of order across tabs) the
// systems are rebuilt and re-simulated from t=0. Same frame number -> same particles, every time.
//
// Presets (brief JSON "particles": [...]): fire, sparks, smoke, magic (a glowing trail that follows a path).
import * as THREE from "three";
import { BatchedRenderer, ParticleSystem, RenderMode, ConeEmitter, SphereEmitter, PointEmitter, ConstantValue, IntervalValue,
  ConstantColor, ColorRange, ColorOverLife, SizeOverLife, ApplyForce, TurbulenceField, Gradient, PiecewiseBezier, Bezier,
  Vector3 as QV3, Vector4 as QV4 } from "three.quarks";
import { mulberry, withRandom } from "./rng";

export const PARTICLES = ["fire", "sparks", "smoke", "magic"];

let _tex = null;
function softDot() {
  if (_tex) return _tex;
  const n = 64, data = new Uint8Array(n * n * 4);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const d = Math.hypot(x - n / 2 + 0.5, y - n / 2 + 0.5) / (n / 2);
    const a = Math.max(0, 1 - d) ** 1.8;
    data.set([255, 255, 255, Math.round(a * 255)], (y * n + x) * 4);
  }
  _tex = new THREE.DataTexture(data, n, n); _tex.needsUpdate = true; _tex.colorSpace = THREE.SRGBColorSpace;
  return _tex;
}
const hex = (c) => { const k = new THREE.Color(c); return new QV3(k.r, k.g, k.b); };
const mat = (additive) => new THREE.MeshBasicMaterial({ map: softDot(), transparent: true, depthWrite: false,
  blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending, side: THREE.DoubleSide });

const PRESET = {
  fire: (s) => ({
    p: { duration: 1, looping: true, startLife: new IntervalValue(0.5, 1.0), startSpeed: new IntervalValue(1.2, 2.4),
      startSize: new IntervalValue(0.5 * s.size, 1.0 * s.size), startColor: new ConstantColor(new QV4(1, 1, 1, 1)), worldSpace: true,
      maxParticle: 600, emissionOverTime: new ConstantValue(110 * s.rate), shape: new ConeEmitter({ radius: 0.35 * s.size, angle: 0.25 }),
      material: mat(true), renderMode: RenderMode.BillBoard, renderOrder: 3 },
    b: [new ColorOverLife(new Gradient([[hex(s.colors?.[0] || "#fff3b0"), 0], [hex(s.colors?.[1] || "#ff8a1c"), 0.35], [hex(s.colors?.[2] || "#c81d11"), 1]], [[1, 0], [0.9, 0.5], [0, 1]])),
      new SizeOverLife(new PiecewiseBezier([[new Bezier(0.6, 1, 0.8, 0.1), 0]])), new ApplyForce(new QV3(0, 1, 0), new ConstantValue(1.6)),
      new TurbulenceField(new QV3(2, 2, 2), 2, new QV3(1.2, 0.4, 1.2), new QV3(0.5, 0.5, 0.5))],
  }),
  sparks: (s) => ({
    p: { duration: 1, looping: true, startLife: new IntervalValue(0.35, 0.9), startSpeed: new IntervalValue(5, 11),
      startSize: new IntervalValue(0.05 * s.size, 0.11 * s.size), startColor: new ColorRange(new QV4(1, 0.95, 0.6, 1), new QV4(1, 0.55, 0.15, 1)), worldSpace: true,
      maxParticle: 800, emissionOverTime: new ConstantValue(s.burst ? 0 : 90 * s.rate),
      emissionBursts: s.burst ? [{ time: 0, count: new ConstantValue(220 * s.rate), cycle: 1, interval: 0.01, probability: 1 }] : [],
      shape: new SphereEmitter({ radius: 0.15, thickness: 1, arc: Math.PI * 2 }), material: mat(true),
      renderMode: RenderMode.StretchedBillBoard, rendererEmitterSettings: { speedFactor: 0.06, lengthFactor: 0 }, renderOrder: 4 },
    b: [new ApplyForce(new QV3(0, -1, 0), new ConstantValue(9.8)), new ColorOverLife(new Gradient([[new QV3(1, 1, 1), 0], [new QV3(1, 0.6, 0.2), 1]], [[1, 0], [0, 1]]))],
  }),
  // v2 smoke: denser, bigger, lighter and warm-lit from below so it reads against dark backgrounds
  smoke: (s) => ({
    p: { duration: 1, looping: true, startLife: new IntervalValue(2.4, 4.0), startSpeed: new IntervalValue(0.6, 1.3),
      startSize: new IntervalValue(1.3 * s.size, 2.4 * s.size), startColor: new ConstantColor(new QV4(1, 1, 1, 1)), worldSpace: true,
      maxParticle: 500, emissionOverTime: new ConstantValue(30 * s.rate), shape: new ConeEmitter({ radius: 0.6 * s.size, angle: 0.4 }),
      material: mat(false), renderMode: RenderMode.BillBoard, renderOrder: 2 },
    b: [new ColorOverLife(new Gradient([[hex(s.colors?.[0] || "#ffb27a"), 0], [hex(s.colors?.[1] || "#c9d0db"), 0.3], [hex(s.colors?.[2] || "#6b7280"), 1]], [[0, 0], [0.5, 0.12], [0.32, 0.6], [0, 1]])),
      new SizeOverLife(new PiecewiseBezier([[new Bezier(0.5, 1.3, 2.0, 2.8), 0]])), new ApplyForce(new QV3(0, 1, 0), new ConstantValue(0.45)),
      new TurbulenceField(new QV3(3, 3, 3), 2, new QV3(0.7, 0.25, 0.7), new QV3(0.3, 0.3, 0.3))],
  }),
  magic: (s) => ({
    p: { duration: 1, looping: true, startLife: new IntervalValue(0.6, 1.4), startSpeed: new IntervalValue(0.05, 0.5),
      startSize: new IntervalValue(0.08 * s.size, 0.26 * s.size), startColor: new ColorRange(new QV4(...(s.rgbA || [0.7, 0.4, 1]), 1), new QV4(...(s.rgbB || [0.3, 0.95, 1]), 1)),
      worldSpace: true, maxParticle: 900, emissionOverTime: new ConstantValue(240 * s.rate), shape: new PointEmitter(), material: mat(true),
      renderMode: RenderMode.BillBoard, renderOrder: 4 },
    b: [new SizeOverLife(new PiecewiseBezier([[new Bezier(1, 0.8, 0.4, 0), 0]])), new ColorOverLife(new Gradient([[new QV3(1, 1, 1), 0], [new QV3(1, 1, 1), 1]], [[1, 0], [0, 1]])),
      new TurbulenceField(new QV3(1, 1, 1), 1, new QV3(0.3, 0.3, 0.3), new QV3(0.2, 0.2, 0.2))],
  }),
};

// emitter position at time t: fixed `pos`, or a `path` of [t, x, y, z] keys, or the built-in spiral for magic
function emitterPos(spec, t) {
  const P = spec.pos || [0, 1, 0];
  if (spec.path && spec.path.length > 1) {
    const k = spec.path; let i = 0;
    while (i < k.length - 2 && t > k[i + 1][0]) i++;
    const u = Math.min(1, Math.max(0, (t - k[i][0]) / Math.max(1e-4, k[i + 1][0] - k[i][0])));
    const e = u * u * (3 - 2 * u);
    return [1, 2, 3].map((j) => k[i][j] + (k[i + 1][j] - k[i][j]) * e);
  }
  if (spec.preset === "magic") {
    const u = Math.max(0, t - (spec.start ?? 0)), r = spec.radius ?? 1.4;
    return [P[0] + Math.cos(u * 3.2) * r, P[1] + Math.sin(u * 1.7) * 0.6 + u * 0.25, P[2] + Math.sin(u * 3.2) * r];
  }
  return P;
}

export class ParticleLayer {
  constructor(specs, fps, seed = 7) {
    this.specs = (specs || []).filter((s) => PRESET[s.preset]);
    this.fps = fps; this.seed = seed; this.group = new THREE.Group(); this.frame = -1;
    this.build();
  }
  build() {
    this.dispose();
    this.rand = mulberry(this.seed * 7919 + 17);
    this.batch = new BatchedRenderer();
    this.group.add(this.batch);
    this.systems = withRandom(this.rand, () => this.specs.map((spec) => {
      const s = { size: spec.size ?? 1, rate: spec.rate ?? 1, burst: !!spec.burst, colors: spec.colors, rgbA: spec.rgbA, rgbB: spec.rgbB };
      const { p, b } = PRESET[spec.preset](s);
      const sys = new ParticleSystem(p);
      for (const x of b) sys.addBehavior(x);
      sys.emitter.position.set(...emitterPos(spec, 0));
      sys.pause();
      this.group.add(sys.emitter); this.batch.addSystem(sys);
      return { sys, spec, started: false, ended: false };
    }));
    this.frame = -1;
  }
  // advance to video frame f (rebuild + re-simulate when going backwards)
  seek(f) {
    if (f === this.frame) return;
    if (f < this.frame) this.build();
    const dt = 1 / this.fps;
    withRandom(this.rand, () => {
      for (let k = this.frame + 1; k <= f; k++) {
        const t = k * dt;
        for (const s of this.systems) {
          const st = s.spec.start ?? 0, en = s.spec.end ?? 1e9;
          s.sys.emitter.position.set(...emitterPos(s.spec, t));
          s.sys.emitter.updateMatrixWorld(true);
          if (!s.started && t >= st) { s.sys.play(); s.started = true; }
          if (s.started && !s.ended && (t >= en || (s.spec.burst && t >= st + 0.05))) { s.sys.endEmit(); s.ended = true; }
        }
        this.batch.update(dt);
      }
    });
    this.frame = f;
  }
  dispose() {
    if (!this.systems) return;
    for (const s of this.systems) { this.group.remove(s.sys.emitter); s.sys.dispose?.(); }
    this.group.remove(this.batch); this.batch.dispose?.(); this.systems = null;
  }
}
