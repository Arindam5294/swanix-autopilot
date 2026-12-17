// Procedural character motion: action cycles that output one joint pose, crossfaded over time.
// One skeleton for every style (blocky, cartoon, papercraft), so actions and sets are shared.
//
// Conventions (radians): limb swing X < 0 = forward/up, Z > 0 = away from the body (mirrored per side),
// elbow/knee > 0 = bend. Spine X > 0 = lean forward, head X > 0 = look down. bob = hip height offset (m).
// Torso yaw/roll/pitch is spread down the spine the way Humanoit's posing/poses.js distributes torso
// rotation over spine segments (MIT, (c) azakhary, https://github.com/azakhary/humanoit); our rig has
// two spine segments, so the split is 40/60 (lower/upper). Its "Sitting" template (head pitched ~17 deg,
// neck ~15 deg, upper arms resting forward) was the reference for the sit/study poses below.
import { clamp, lerp, smooth, noise1, hash } from "./mathx";

export const ZERO = {
  bob: 0, dx: 0, dz: 0, turn: 0, hipY: 0,
  spX: 0, spY: 0, spZ: 0, hdX: 0, hdY: 0, hdZ: 0,
  lsX: 0, lsZ: 0.08, le: 0.12, rsX: 0, rsZ: 0.08, re: 0.12,
  lhX: 0, lhZ: 0.02, lk: 0, rhX: 0, rhZ: 0.02, rk: 0,
};
const KEYS = Object.keys(ZERO);
const P = (o) => ({ ...ZERO, ...o });
const S = Math.sin, C = Math.cos, TAU = Math.PI * 2;

const idle = (t, p) => {
  const s = p.seed || 0, br = S(t * 1.6 + s) * 0.5 + 0.5;
  return P({
    bob: -0.005 * br, spX: 0.02 * br, spZ: noise1(t * 0.35, s) * 0.03, hipY: noise1(t * 0.3, s + 2) * 0.05,
    hdX: noise1(t * 0.4, s + 5) * 0.06, hdY: noise1(t * 0.25, s + 9) * 0.25, hdZ: noise1(t * 0.3, s + 11) * 0.04,
    lsX: 0.03 + 0.03 * br, rsX: 0.03 + 0.03 * br, lsZ: 0.1 + 0.02 * br, rsZ: 0.1 + 0.02 * br, le: 0.18, re: 0.18,
    lhZ: 0.03, rhZ: 0.03, lk: 0.04, rk: 0.04,
  });
};

const walk = (t, p) => {
  const f = (p.speed || 1) * 1.9, ph = t * f * TAU + (p.seed || 0);
  const sw = S(ph), cw = C(ph);
  return P({
    bob: 0.045 * Math.abs(cw) - 0.03, spX: 0.06, spY: -sw * 0.08, hipY: sw * 0.12, spZ: cw * 0.025,
    hdX: 0.02, hdY: sw * 0.04,
    lhX: -sw * 0.5, rhX: sw * 0.5, lk: Math.max(0, S(ph + 1.9)) * 1.0 + 0.08, rk: Math.max(0, S(ph + 1.9 + Math.PI)) * 1.0 + 0.08,
    lsX: sw * 0.45, rsX: -sw * 0.45, le: 0.35 + Math.max(0, sw) * 0.3, re: 0.35 + Math.max(0, -sw) * 0.3, lsZ: 0.1, rsZ: 0.1,
  });
};

// dances are tempo-locked: beat phase = t * bpm / 60
const DANCES = {
  bounce: (b, s) => {
    const k = Math.abs(S(b * Math.PI)), al = S(b * Math.PI + s);
    return { bob: -0.09 * k, lk: 0.3 * k + 0.1, rk: 0.3 * k + 0.1, lhX: -0.15 * k, rhX: -0.15 * k, spX: 0.08 * k, hdX: 0.15 * k - 0.05,
      lsX: -0.55 - 0.7 * Math.max(0, al), rsX: -0.55 - 0.7 * Math.max(0, -al), le: 1.55, re: 1.55, lsZ: 0.5, rsZ: 0.5, hipY: 0.12 * al };
  },
  "arms-up": (b, s) => {
    const sw = S(b * Math.PI * 0.5 + s), k = Math.abs(S(b * Math.PI));
    return { bob: -0.06 * k, lk: 0.2 * k + 0.05, rk: 0.2 * k + 0.05, spZ: sw * 0.12, hipY: sw * 0.15, hdZ: -sw * 0.12, hdX: -0.15,
      lsX: -2.85, rsX: -2.85, lsZ: 0.25 + 0.25 * sw, rsZ: 0.25 - 0.25 * sw, le: 0.25, re: 0.25 };
  },
  twist: (b, s) => {
    const sw = S(b * Math.PI + s), k = Math.abs(S(b * Math.PI));
    return { bob: -0.1 - 0.04 * k, lk: 0.45, rk: 0.45, lhX: -0.2, rhX: -0.2, hipY: sw * 0.45, spY: -sw * 0.35, spX: 0.1,
      lsX: -0.6, rsX: -0.6, lsZ: 0.55, rsZ: 0.55, le: 1.5, re: 1.5, hdY: sw * 0.2 };
  },
  disco: (b, s) => {
    const sd = S(b * Math.PI * 0.5 + s) > 0 ? 1 : -1, k = Math.abs(S(b * Math.PI));
    return { bob: -0.05 * k, lk: 0.15 * k, rk: 0.15 * k, spZ: 0.12 * sd, hipY: 0.2 * sd, hdY: 0.35 * sd, hdX: -0.12 * (sd > 0 ? 1 : 0),
      lsX: sd > 0 ? -2.5 : -0.3, lsZ: sd > 0 ? 0.6 : 0.2, le: sd > 0 ? 0.05 : 1.6,
      rsX: sd < 0 ? -2.5 : -0.3, rsZ: sd < 0 ? 0.6 : 0.2, re: sd < 0 ? 0.05 : 1.6 };
  },
  shuffle: (b, s) => {
    const sw = S(b * Math.PI * 0.5 + s), k = Math.abs(S(b * Math.PI));
    return { dx: sw * 0.18, bob: -0.07 * k, lhZ: 0.15 + 0.12 * Math.max(0, sw), rhZ: 0.15 + 0.12 * Math.max(0, -sw), lk: 0.25 * k, rk: 0.25 * k,
      spZ: -sw * 0.1, lsX: -0.4 + sw * 0.4, rsX: -0.4 - sw * 0.4, le: 1.1, re: 1.1, lsZ: 0.3, rsZ: 0.3, hdX: 0.1 * k };
  },
  wave: (b, s) => {
    const w = S(b * Math.PI + s);
    return { bob: -0.05 * Math.abs(w), spZ: w * 0.15, hdZ: w * 0.1, lsX: -1.5, rsX: -1.5, lsZ: 1.3 + 0.25 * w, rsZ: 1.3 - 0.25 * w,
      le: 0.5 + 0.4 * w, re: 0.5 - 0.4 * w, lk: 0.15, rk: 0.15, hipY: w * 0.1 };
  },
};
const dance = (t, p) => {
  const b = t * (p.bpm || 112) / 60 + (p.offset || 0);
  const d = DANCES[p.v] || DANCES.bounce;
  return P(d(b, p.seed || 0));
};

const talk = (t, p) => {
  const s = p.seed || 0, e = clamp(p.energy || 0), base = idle(t, p);
  const g = noise1(t * 1.3, s + 21);
  return { ...base, hdX: base.hdX - 0.06 + e * 0.12 * S(t * 9), hdY: base.hdY * 0.4 + noise1(t * 0.7, s) * 0.12, spX: 0.04,
    rsX: -0.55 + g * 0.25 - e * 0.25, re: 1.45 + e * 0.3, rsZ: 0.22, lsX: -0.1, le: 0.3 };
};

const sit = (t, p) => {
  const s = p.seed || 0, br = S(t * 1.5 + s) * 0.5 + 0.5;
  return P({ bob: -0.45, lhX: -1.55, rhX: -1.55, lk: 1.55, rk: 1.55, lhZ: 0.06, rhZ: 0.06, spX: 0.05 + 0.015 * br,
    hdX: 0.1 + noise1(t * 0.3, s) * 0.05, hdY: noise1(t * 0.2, s + 4) * 0.12, lsX: -0.7, rsX: -0.7, le: 1.0, re: 1.0, lsZ: 0.18, rsZ: 0.18 });
};

const study = (t, p) => {
  const s = p.seed || 0, w = noise1(t * 6, s + 3);
  return P({ bob: -0.45, lhX: -1.55, rhX: -1.55, lk: 1.55, rk: 1.55, lhZ: 0.06, rhZ: 0.06, spX: 0.32,
    hdX: 0.42 + noise1(t * 0.5, s) * 0.06, hdY: noise1(t * 0.35, s + 4) * 0.1, hdZ: 0.05,
    lsX: -1.0, lsZ: 0.32, le: 1.35, rsX: -1.05 + w * 0.06, rsZ: 0.3 + w * 0.04, re: 1.3 + w * 0.08 });
};

// seated, turning to look at the camera (head + upper spine), used for the punchline line
const sitTurn = (t, p) => ({ ...study(t, p), spX: 0.12, spY: 0.35 * (p.dir || 1), hdX: 0.0, hdY: 0.55 * (p.dir || 1), hdZ: 0.0, rsX: -0.8, re: 1.1 });

// seated, sitting up and talking (hand gesture driven by voice energy)
const sitTalk = (t, p) => {
  const s = p.seed || 0, e = clamp(p.energy || 0), g = noise1(t * 1.4, s + 31);
  return P({ bob: -0.45, lhX: -1.55, rhX: -1.55, lk: 1.55, rk: 1.55, lhZ: 0.06, rhZ: 0.06, spX: 0.1, spZ: noise1(t * 0.5, s) * 0.03,
    hdX: -0.04 + e * 0.1 * S(t * 8), hdY: noise1(t * 0.6, s + 2) * 0.08, hdZ: 0.04 + noise1(t * 0.4, s + 6) * 0.05,
    lsX: -1.0, lsZ: 0.3, le: 1.35, rsX: -0.95 + g * 0.2 - e * 0.25, rsZ: 0.3, re: 1.6 + e * 0.35 });
};

const cheer = (t, p) => {
  const j = Math.abs(S(t * 4.4 + (p.seed || 0)));
  return P({ bob: 0.22 * j - 0.04, lk: 0.5 * (1 - j), rk: 0.5 * (1 - j), lsX: -2.9, rsX: -2.9, lsZ: 0.45, rsZ: 0.45, le: 0.15, re: 0.15, hdX: -0.2 });
};
const shock = (t, p) => P({ bob: -0.06, spX: -0.18, hdX: -0.15, lsX: -2.2, rsX: -2.2, lsZ: 0.9, rsZ: 0.9, le: 1.2, re: 1.2, lhX: 0.1, rhX: -0.1, lk: 0.2, rk: 0.2 });
const sad = (t, p) => P({ bob: -0.03, spX: 0.22 + 0.02 * S(t * 1.2), hdX: 0.45, lsX: 0.08, rsX: 0.08, lsZ: 0.04, rsZ: 0.04, le: 0.05, re: 0.05, lk: 0.06, rk: 0.06 });
const shrug = (t, p) => { const k = smooth((t % 1.6) / 0.35) * (1 - smooth(((t % 1.6) - 0.9) / 0.4)); return P({ ...idle(t, p), spZ: 0.04, hdZ: 0.18 * k, lsX: -0.3, rsX: -0.3, lsZ: 0.5 + 0.2 * k, rsZ: 0.5 + 0.2 * k, le: 1.7, re: 1.7 }); };
const facepalm = (t, p) => P({ ...idle(t, p), spX: 0.15, hdX: 0.35, rsX: -2.0, rsZ: 0.25, re: 2.4, lsZ: 0.1 });
const point = (t, p) => P({ ...idle(t, p), rsX: -1.55, rsZ: 0.15 + (p.side || 0) * 0.6, re: 0.08, spY: -0.1 * (p.side || 0) });

export const ACTIONS = { idle, walk, dance, talk, sit, study, sitTurn, sitTalk, cheer, shock, sad, shrug, facepalm, point };

const blend = (a, b, k) => { const o = {}; for (const key of KEYS) o[key] = lerp(a[key] ?? 0, b[key] ?? 0, k); return o; };

// actions: [{t, a, ...params}] sorted by t (shot-local seconds). Crossfade 0.3 s at each change.
export const poseAt = (actions, t, base = {}) => {
  const list = actions && actions.length ? actions : [{ t: 0, a: "idle" }];
  let i = 0;
  for (let k = 0; k < list.length; k++) if (t >= list[k].t) i = k;
  const ev = (k) => (ACTIONS[list[k].a] || idle)(t, { ...base, ...list[k] });
  const cur = ev(i);
  const fadeT = list[i].fade ?? 0.3;
  if (i > 0 && t - list[i].t < fadeT) return blend(ev(i - 1), cur, smooth((t - list[i].t) / fadeT));
  return cur;
};

// mouth from the voice bake (per-film-frame arrays) or a simple procedural chatter
export const mouthAt = (mouth, globalFrame, speaking) => {
  if (!speaking) return { o: 0, w: 0, r: 0 };
  if (mouth && mouth.o && mouth.o.length) {
    const i = clamp(Math.floor(globalFrame), 0, mouth.o.length - 1);
    return { o: mouth.o[i] || 0, w: mouth.w ? mouth.w[i] || 0 : 0, r: mouth.r ? mouth.r[i] || 0 : 0 };
  }
  const f = globalFrame / 30;
  return { o: clamp(0.35 + 0.35 * Math.sin(f * 17) * Math.sin(f * 5.3)), w: 0.3, r: 0.1 };
};

// blink schedule: deterministic per character
export const blinkAt = (t, seed) => {
  const period = 2.6 + hash(seed) * 2.2, ph = (t + hash(seed + 1) * period) % period;
  return ph < 0.12 ? 1 - Math.abs(ph - 0.06) / 0.06 : 0;
};

// facial expression presets: smile (-1..1), brow raise, brow angle (+ = angry/inner down), eye open, squint
export const EXPRESSIONS = {
  neutral: { smile: 0.15, brow: 0, browAng: 0, eye: 1, squint: 0 },
  happy: { smile: 1, brow: 0.25, browAng: -0.1, eye: 0.95, squint: 0.25 },
  party: { smile: 1, brow: 0.45, browAng: -0.2, eye: 1, squint: 0.35, open: 0.35 },
  sad: { smile: -0.7, brow: 0.2, browAng: -0.5, eye: 0.8, squint: 0 },
  tired: { smile: -0.2, brow: -0.1, browAng: -0.25, eye: 0.55, squint: 0 },
  shocked: { smile: -0.1, brow: 0.8, browAng: -0.2, eye: 1.25, squint: 0, open: 0.6 },
  angry: { smile: -0.5, brow: -0.25, browAng: 0.6, eye: 0.85, squint: 0.2 },
  smug: { smile: 0.6, brow: 0.1, browAng: 0.15, eye: 0.7, squint: 0.3, smirk: 1 },
  determined: { smile: 0.05, brow: -0.15, browAng: 0.35, eye: 0.9, squint: 0.15 },
};
export const exprAt = (keys, t) => {
  const list = keys && keys.length ? keys : [{ t: 0, e: "neutral" }];
  let i = 0;
  for (let k = 0; k < list.length; k++) if (t >= list[k].t) i = k;
  const cur = EXPRESSIONS[list[i].e] || EXPRESSIONS.neutral;
  if (i > 0 && t - list[i].t < 0.25) {
    const prev = EXPRESSIONS[list[i - 1].e] || EXPRESSIONS.neutral, k = smooth((t - list[i].t) / 0.25), o = {};
    for (const key of new Set([...Object.keys(prev), ...Object.keys(cur)])) o[key] = lerp(prev[key] ?? 0, cur[key] ?? 0, k);
    return o;
  }
  return cur;
};
