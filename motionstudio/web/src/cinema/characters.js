// Rigged procedural characters, built in code (no downloaded models, no AI imagery).
//   blocky     - toy-brick style avatar (generic; no third-party logos, names or assets)
//   cartoon    - smoother cartoon avatar: sphere head, eyeballs with lids, capsule limbs, hair clumps
//   papercraft - pop-up paper doll: printed card pieces with cut edges (style rules from xikhar/papercraft, MIT)
// Every style shares one skeleton (see rig.js), so all actions, sets and camera framing work for all of them.
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { clamp, lerp } from "./mathx";
import { paperTexture } from "./textures";

const GEO = new Map();
const geo = (key, make) => { if (!GEO.has(key)) GEO.set(key, make()); return GEO.get(key); };
const rbox = (w, h, d, r) => geo(`rb${w},${h},${d},${r}`, () => new RoundedBoxGeometry(w, h, d, 3, r));
const sph = (r, ws = 32, hs = 24) => geo(`sp${r},${ws}`, () => new THREE.SphereGeometry(r, ws, hs));
const caps = (r, l) => geo(`ca${r},${l}`, () => new THREE.CapsuleGeometry(r, l, 8, 20));

const mesh = (g, m, o = {}) => {
  const x = new THREE.Mesh(g, m);
  x.castShadow = o.cast ?? true; x.receiveShadow = o.receive ?? true;
  if (o.p) x.position.set(...o.p);
  if (o.r) x.rotation.set(...o.r);
  if (o.s) x.scale.set(...o.s);
  return x;
};
const grp = (p) => { const g = new THREE.Group(); if (p) g.position.set(...p); return g; };

const plastic = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: o.rough ?? 0.42, metalness: 0, envMapIntensity: o.env ?? 0.55 });
const cloth = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: o.rough ?? 0.82, metalness: 0, envMapIntensity: o.env ?? 0.25 });
const flat = (c) => new THREE.MeshBasicMaterial({ color: c });

export const SKIN = ["#f5c99b", "#e8b48a", "#c98e62", "#a86f47", "#8a5636", "#f1d2b0", "#ffd166"];

// ---------------------------------------------------------------- face (shared by blocky + papercraft)
function flatFace(parent, y, z, o = {}) {
  const eyeM = flat(o.eyeColor || "#141018"), hiM = flat("#ffffff");
  const mouthM = flat("#3b0d14"), tongueM = flat("#e2626f"), teethM = flat("#fbf7f2"), lineM = flat("#1c1214");
  const browM = flat(o.browColor || "#2a1d18");
  const face = grp([0, y, z]);
  parent.add(face);
  const eyes = [-1, 1].map((sx) => {
    const g = grp([sx * 0.112, 0.045, 0]);
    const e = mesh(geo("eye", () => new THREE.CircleGeometry(0.046, 32)), eyeM, { cast: false, s: [1, 1.45, 1] });
    const h = mesh(geo("hi", () => new THREE.CircleGeometry(0.014, 16)), hiM, { cast: false, p: [0.014, 0.024, 0.002] });
    g.add(e, h); face.add(g);
    return g;
  });
  const brows = [-1, 1].map((sx) => {
    const b = mesh(geo("brow", () => new THREE.PlaneGeometry(0.11, 0.024)), browM, { cast: false, p: [sx * 0.112, 0.15, 0.001] });
    face.add(b); return b;
  });
  const mouth = grp([0, -0.105, 0.001]); face.add(mouth);
  const open = mesh(geo("mo", () => new THREE.CircleGeometry(0.07, 40)), mouthM, { cast: false });
  const tongue = mesh(geo("to", () => new THREE.CircleGeometry(0.045, 32)), tongueM, { cast: false, p: [0, -0.03, 0.001] });
  const teeth = mesh(geo("te", () => new THREE.PlaneGeometry(0.09, 0.022)), teethM, { cast: false, p: [0, 0.045, 0.002] });
  open.add(tongue, teeth);
  const arc = mesh(geo("arc", () => new THREE.TorusGeometry(0.075, 0.011, 8, 32, Math.PI)), lineM, { cast: false });
  mouth.add(open, arc);
  return {
    set(f, m, blink) {
      const eo = clamp((f.eye ?? 1) * (1 - blink) - (f.squint || 0) * 0.3, 0.06, 1.4);
      for (const g of eyes) g.scale.set(1, eo, 1);
      brows.forEach((b, i) => {
        const sx = i === 0 ? -1 : 1;
        b.position.y = 0.15 + (f.brow || 0) * 0.045;
        b.rotation.z = sx * (f.browAng || 0) * -0.45;
      });
      const op = clamp(Math.max(m.o, f.open || 0) * (m.o > 0.02 ? 1 : 0.6));
      const sm = f.smile || 0;
      if (op > 0.06) {
        open.visible = true; arc.visible = false;
        const w = 0.75 + 0.55 * (m.w || 0) - 0.35 * (m.r || 0) + 0.2 * Math.max(0, sm);
        open.scale.set(w, 0.18 + op * 0.95, 1);
        teeth.visible = op > 0.25 && (m.r || 0) < 0.6;
        mouth.rotation.z = (f.smirk || 0) * 0.15;
      } else {
        open.visible = false; arc.visible = true;
        arc.rotation.z = sm >= 0 ? Math.PI : 0;
        arc.position.y = sm >= 0 ? 0.025 * Math.abs(sm) : -0.03 * Math.abs(sm);
        arc.scale.set(0.9 + 0.25 * Math.abs(sm), Math.max(0.08, Math.abs(sm) * 0.75), 1);
        mouth.rotation.z = (f.smirk || 0) * 0.2;
      }
    },
  };
}

// ---------------------------------------------------------------- shared skeleton
function skeleton(dim) {
  const root = grp();
  const hips = grp([0, dim.hipH, 0]); root.add(hips);
  const sp1 = grp(); hips.add(sp1);
  const sp2 = grp([0, dim.sp2, 0]); sp1.add(sp2);
  const neck = grp([0, dim.neck, 0]); sp2.add(neck);
  const head = grp([0, 0.04, 0]); neck.add(head);
  const sh = [1, -1].map((sx) => { const g = grp([sx * dim.shX, dim.shY, 0]); sp2.add(g); return g; });
  const el = sh.map((s) => { const g = grp([0, -dim.upper, 0]); s.add(g); return g; });
  const hp = [1, -1].map((sx) => { const g = grp([sx * dim.hipX, 0, 0]); hips.add(g); return g; });
  const kn = hp.map((h) => { const g = grp([0, -dim.thigh, 0]); h.add(g); return g; });
  return { root, hips, sp1, sp2, neck, head, sh, el, hp, kn };
}

function applyPose(k, p, dim) {
  k.hips.position.set(p.dx, dim.hipH + p.bob, p.dz);
  k.hips.rotation.set(0, p.hipY + p.turn, 0);
  k.sp1.rotation.set(p.spX * 0.4, p.spY * 0.4, p.spZ * 0.4);
  k.sp2.rotation.set(p.spX * 0.6, p.spY * 0.6, p.spZ * 0.6);
  k.neck.rotation.set(p.hdX * 0.35, p.hdY * 0.35, p.hdZ * 0.35);
  k.head.rotation.set(p.hdX * 0.65, p.hdY * 0.65, p.hdZ * 0.65);
  // index 0 = character's left (+x), 1 = right (-x)
  k.sh[0].rotation.set(p.lsX, 0, p.lsZ); k.el[0].rotation.set(-p.le, 0, 0);
  k.sh[1].rotation.set(p.rsX, 0, -p.rsZ); k.el[1].rotation.set(-p.re, 0, 0);
  k.hp[0].rotation.set(p.lhX, 0, p.lhZ); k.kn[0].rotation.set(p.lk, 0, 0);
  k.hp[1].rotation.set(p.rhX, 0, -p.rhZ); k.kn[1].rotation.set(p.rk, 0, 0);
}

// ---------------------------------------------------------------- blocky
const DIM_BLOCKY = { hipH: 0.95, sp2: 0.3, neck: 0.36, shX: 0.43, shY: 0.26, upper: 0.34, hipX: 0.15, thigh: 0.44 };

function blocky(spec) {
  const d = DIM_BLOCKY, k = skeleton(d), c = spec.colors || {};
  const skin = plastic(c.skin || SKIN[0]), shirt = plastic(c.shirt || "#3b82f6", { rough: 0.5 }), pants = plastic(c.pants || "#1f2937", { rough: 0.55 });
  const shoe = plastic(c.shoe || "#f8fafc", { rough: 0.4 }), hair = plastic(c.hair || "#2b1a12", { rough: 0.5 });
  k.sp1.add(mesh(rbox(0.62, 0.34, 0.3, 0.06), shirt, { p: [0, 0.14, 0] }));
  k.sp1.add(mesh(rbox(0.63, 0.1, 0.31, 0.03), pants, { p: [0, 0.0, 0] }));
  k.sp2.add(mesh(rbox(0.66, 0.4, 0.33, 0.08), shirt, { p: [0, 0.16, 0] }));
  if (spec.hoodie) k.sp2.add(mesh(rbox(0.5, 0.2, 0.16, 0.06), shirt, { p: [0, 0.34, -0.17] }));
  if (spec.print) { // simple chest print (stripe / badge), no logos
    k.sp2.add(mesh(rbox(0.3, 0.07, 0.02, 0.01), plastic(spec.print), { p: [0, 0.2, 0.167], cast: false }));
  }
  k.neck.add(mesh(rbox(0.2, 0.1, 0.2, 0.04), skin, { p: [0, 0.0, 0] }));
  k.head.add(mesh(rbox(0.56, 0.52, 0.52, 0.11), skin, { p: [0, 0.27, 0] }));
  const hs = spec.hair || "hair";
  if (hs === "hair") {
    k.head.add(mesh(rbox(0.6, 0.16, 0.56, 0.07), hair, { p: [0, 0.52, -0.01] }));
    k.head.add(mesh(rbox(0.6, 0.34, 0.16, 0.06), hair, { p: [0, 0.38, -0.21] }));
    k.head.add(mesh(rbox(0.34, 0.1, 0.1, 0.04), hair, { p: [-0.1, 0.46, 0.24], r: [0, 0, 0.12] }));
  } else if (hs === "cap") {
    const cap = plastic(c.cap || "#ef4444", { rough: 0.5 });
    k.head.add(mesh(rbox(0.6, 0.18, 0.58, 0.08), cap, { p: [0, 0.54, 0] }));
    k.head.add(mesh(rbox(0.52, 0.04, 0.26, 0.02), cap, { p: [0, 0.47, 0.36] }));
  } else if (hs === "bun") {
    k.head.add(mesh(rbox(0.6, 0.16, 0.56, 0.07), hair, { p: [0, 0.52, -0.01] }));
    k.head.add(mesh(sph(0.14, 20, 14), hair, { p: [0, 0.66, -0.12] }));
    k.head.add(mesh(rbox(0.6, 0.46, 0.14, 0.06), hair, { p: [0, 0.3, -0.23] }));
  } else if (hs === "spiky") {
    for (let i = 0; i < 5; i++) k.head.add(mesh(geo("cone", () => new THREE.ConeGeometry(0.1, 0.22, 4)), hair, { p: [-0.22 + i * 0.11, 0.6, 0.02 - (i % 2) * 0.12], r: [0.2, 0.78, (i - 2) * 0.18] }));
    k.head.add(mesh(rbox(0.6, 0.12, 0.56, 0.05), hair, { p: [0, 0.51, 0] }));
  }
  if (spec.headphones) {
    const hpM = plastic("#111827", { rough: 0.3 });
    k.head.add(mesh(geo("hpband", () => new THREE.TorusGeometry(0.33, 0.03, 8, 24, Math.PI)), hpM, { p: [0, 0.3, 0] }));
    for (const sx of [-1, 1]) k.head.add(mesh(rbox(0.08, 0.2, 0.18, 0.03), hpM, { p: [sx * 0.31, 0.27, 0] }));
  }
  if (spec.glasses) {
    const gM = plastic("#0f172a", { rough: 0.25 });
    for (const sx of [-1, 1]) k.head.add(mesh(geo("lens", () => new THREE.TorusGeometry(0.075, 0.013, 8, 28)), gM, { p: [sx * 0.112, 0.32, 0.27], s: [1, 0.85, 1], cast: false }));
    k.head.add(mesh(rbox(0.07, 0.015, 0.015, 0.005), gM, { p: [0, 0.33, 0.272], cast: false }));
  }
  const face = flatFace(k.head, 0.27, 0.262, spec);
  for (let i = 0; i < 2; i++) {
    k.sh[i].add(mesh(rbox(0.21, 0.38, 0.21, 0.07), shirt, { p: [0, -0.15, 0] }));
    k.el[i].add(mesh(rbox(0.19, 0.3, 0.19, 0.06), spec.longSleeves ? shirt : skin, { p: [0, -0.13, 0] }));
    k.el[i].add(mesh(rbox(0.19, 0.17, 0.2, 0.07), skin, { p: [0, -0.34, 0.01] }));
    k.hp[i].add(mesh(rbox(0.27, 0.46, 0.28, 0.07), pants, { p: [0, -0.2, 0] }));
    k.kn[i].add(mesh(rbox(0.26, 0.42, 0.27, 0.07), pants, { p: [0, -0.2, 0] }));
    k.kn[i].add(mesh(rbox(0.29, 0.12, 0.38, 0.05), shoe, { p: [0, -0.44, 0.05] }));
  }
  return { k, d, face, height: 2.2, eyeY: 1.95 };
}

// ---------------------------------------------------------------- cartoon
const DIM_TOON = { hipH: 0.92, sp2: 0.28, neck: 0.38, shX: 0.3, shY: 0.3, upper: 0.33, hipX: 0.13, thigh: 0.42 };

function cartoon(spec) {
  const d = DIM_TOON, k = skeleton(d), c = spec.colors || {};
  const skin = new THREE.MeshPhysicalMaterial({ color: c.skin || SKIN[0], roughness: 0.55, sheen: 0.3, sheenColor: new THREE.Color("#ffb4a0"), envMapIntensity: 0.35 });
  const shirt = cloth(c.shirt || "#3b82f6"), pants = cloth(c.pants || "#334155"), shoe = plastic(c.shoe || "#f1f5f9", { rough: 0.45 });
  const hair = new THREE.MeshStandardMaterial({ color: c.hair || "#3a2418", roughness: 0.48, envMapIntensity: 0.6 });
  // torso: lathe profile (narrow waist -> chest -> shoulders)
  const prof = [[0.001, -0.02], [0.2, 0.0], [0.22, 0.12], [0.2, 0.26], [0.235, 0.42], [0.24, 0.52], [0.17, 0.6], [0.06, 0.64], [0.001, 0.645]].map(([x, y]) => new THREE.Vector2(x, y));
  const torsoG = geo("torso", () => new THREE.LatheGeometry(prof, 40));
  const t = mesh(torsoG, shirt, { s: [1.1, 1, 0.78] }); k.sp1.add(t);
  k.sp1.add(mesh(geo("belt", () => new THREE.CylinderGeometry(0.205, 0.215, 0.12, 40)), pants, { p: [0, 0.02, 0], s: [1.1, 1, 0.8] }));
  k.neck.add(mesh(geo("neckc", () => new THREE.CylinderGeometry(0.07, 0.08, 0.16, 20)), skin, { p: [0, 0.0, 0] }));
  const H = grp([0, 0.33, 0.01]); k.head.add(H);
  H.add(mesh(sph(0.34, 48, 36), skin, { s: [1, 1.04, 0.96] }));
  for (const sx of [-1, 1]) H.add(mesh(sph(0.075, 20, 14), skin, { p: [sx * 0.33, -0.02, -0.02], s: [0.55, 1, 0.8] }));
  H.add(mesh(sph(0.05, 20, 14), skin, { p: [0, -0.04, 0.33], s: [1, 0.85, 0.9] }));
  // hair
  const hs = spec.hair || "swoop";
  const clump = (p, s, r = [0, 0, 0]) => H.add(mesh(sph(0.2, 24, 18), hair, { p, s, r }));
  if (hs === "swoop" || hs === "hair") {
    clump([0, 0.16, -0.04], [1.72, 0.9, 1.68]);
    clump([-0.1, 0.2, 0.17], [1.1, 0.55, 0.8], [0.3, 0, 0.35]);
    clump([0.12, 0.2, 0.15], [0.95, 0.5, 0.7], [0.3, 0, -0.5]);
    clump([0, 0.02, -0.2], [1.6, 1.2, 0.8]);
  } else if (hs === "bob") {
    clump([0, 0.12, -0.04], [1.8, 1.05, 1.75]);
    clump([-0.25, -0.08, -0.02], [0.6, 1.2, 1.3]); clump([0.25, -0.08, -0.02], [0.6, 1.2, 1.3]);
    clump([0, 0.2, 0.18], [1.5, 0.45, 0.6], [0.4, 0, 0]);
  } else if (hs === "spiky") {
    clump([0, 0.12, -0.05], [1.7, 0.85, 1.65]);
    for (let i = 0; i < 7; i++) H.add(mesh(geo("tcone", () => new THREE.ConeGeometry(0.09, 0.26, 12)), hair, { p: [-0.24 + i * 0.08, 0.32 - Math.abs(i - 3) * 0.02, 0.05 - (i % 2) * 0.12], r: [-0.3, 0, (3 - i) * 0.18] }));
  } else if (hs === "cap") {
    const cap = plastic(c.cap || "#ef4444", { rough: 0.55 });
    H.add(mesh(geo("capdome", () => new THREE.SphereGeometry(0.36, 36, 18, 0, Math.PI * 2, 0, Math.PI / 2)), cap, { p: [0, 0.06, -0.01] }));
    H.add(mesh(geo("capbrim", () => new THREE.CylinderGeometry(0.22, 0.22, 0.025, 32, 1, false, -Math.PI / 2, Math.PI)), cap, { p: [0, 0.08, 0.26], s: [1.2, 1, 1] }));
  }
  // eyes: white, iris, pupil, highlight, lids (lids rotate to blink / emote)
  const white = new THREE.MeshStandardMaterial({ color: "#fbfbf8", roughness: 0.2, envMapIntensity: 0.8 });
  const iris = new THREE.MeshStandardMaterial({ color: c.eye || "#5b3a1e", roughness: 0.25 });
  const pupil = flat("#050505"), hi = flat("#ffffff");
  const lidG = geo("lid", () => new THREE.SphereGeometry(0.093, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2));
  const eyes = [-1, 1].map((sx) => {
    const g = grp([sx * 0.125, 0.04, 0.255]); H.add(g);
    g.add(mesh(sph(0.088, 28, 20), white, { s: [1, 1.15, 0.7], cast: false }));
    const ir = grp([0, 0, 0.055]); g.add(ir);
    ir.add(mesh(geo("iris", () => new THREE.CircleGeometry(0.048, 28)), iris, { cast: false }));
    ir.add(mesh(geo("pup", () => new THREE.CircleGeometry(0.026, 20)), pupil, { p: [0, 0, 0.002], cast: false }));
    ir.add(mesh(geo("eyehi", () => new THREE.CircleGeometry(0.012, 12)), hi, { p: [0.016, 0.02, 0.004], cast: false }));
    const lid = mesh(lidG, skin, { cast: false, s: [1.03, 1.2, 0.8] }); g.add(lid);
    const lowLid = mesh(lidG, skin, { cast: false, s: [1.03, 1.2, 0.8], r: [Math.PI, 0, 0] }); g.add(lowLid);
    return { g, ir, lid, lowLid };
  });
  const browM = new THREE.MeshStandardMaterial({ color: c.brow || c.hair || "#2b1a12", roughness: 0.6 });
  const brows = [-1, 1].map((sx) => { const b = mesh(caps(0.018, 0.1), browM, { p: [sx * 0.125, 0.15, 0.3], r: [0, 0, Math.PI / 2], cast: false }); H.add(b); return b; });
  for (const sx of [-1, 1]) H.add(mesh(geo("blush", () => new THREE.CircleGeometry(0.05, 20)), new THREE.MeshBasicMaterial({ color: "#ff8fa0", transparent: true, opacity: 0.35 }), { p: [sx * 0.2, -0.07, 0.29], r: [0, sx * 0.55, 0], cast: false }));
  // mouth
  const mouth = grp([0, -0.135, 0.305]); mouth.rotation.x = -0.32; H.add(mouth);
  const open = mesh(geo("tmo", () => new THREE.CircleGeometry(0.065, 40)), flat("#3a0c12"), { cast: false });
  const tongue = mesh(geo("tto", () => new THREE.CircleGeometry(0.04, 28)), flat("#e0606d"), { p: [0, -0.028, 0.001], cast: false });
  const teeth = mesh(geo("tte", () => new THREE.PlaneGeometry(0.08, 0.02)), flat("#fdfaf5"), { p: [0, 0.042, 0.002], cast: false });
  open.add(tongue, teeth);
  const arc = mesh(geo("tarc", () => new THREE.TorusGeometry(0.06, 0.009, 8, 32, Math.PI)), flat("#4a1a1a"), { cast: false });
  mouth.add(open, arc);
  const face = {
    set(f, m, blink, look) {
      const eo = clamp((f.eye ?? 1) * (1 - blink) - (f.squint || 0) * 0.25, 0, 1.3);
      for (const e of eyes) {
        e.lid.rotation.x = lerp(1.62, -1.15, clamp(eo));      // closed -> open (cap axis swings from front to up-back)
        e.lowLid.rotation.x = Math.PI + 0.95 - (f.squint || 0) * 0.6 - (blink || 0) * 0.5;
        if (look) { e.ir.position.x = clamp(look[0], -1, 1) * 0.025; e.ir.position.y = clamp(look[1], -1, 1) * 0.02; }
      }
      brows.forEach((b, i) => {
        const sx = i === 0 ? -1 : 1;
        b.position.y = 0.15 + (f.brow || 0) * 0.04;
        b.rotation.z = Math.PI / 2 + sx * (f.browAng || 0) * 0.4;
      });
      const op = clamp(Math.max(m.o, f.open || 0) * (m.o > 0.02 ? 1 : 0.6));
      const sm = f.smile || 0;
      if (op > 0.06) {
        open.visible = true; arc.visible = false;
        open.scale.set(0.75 + 0.5 * (m.w || 0) - 0.35 * (m.r || 0) + 0.2 * Math.max(0, sm), 0.18 + op * 0.9, 1);
        teeth.visible = op > 0.25 && (m.r || 0) < 0.6;
      } else {
        open.visible = false; arc.visible = true;
        arc.rotation.z = sm >= 0 ? Math.PI : 0;
        arc.position.y = sm >= 0 ? 0.02 * Math.abs(sm) : -0.025 * Math.abs(sm);
        arc.scale.set(0.9 + 0.25 * Math.abs(sm), Math.max(0.08, Math.abs(sm) * 0.75), 1);
      }
      mouth.rotation.z = (f.smirk || 0) * 0.2;
    },
  };
  if (spec.glasses) {
    const gM = plastic("#111827", { rough: 0.25 });
    for (const sx of [-1, 1]) H.add(mesh(geo("tlens", () => new THREE.TorusGeometry(0.1, 0.012, 8, 32)), gM, { p: [sx * 0.125, 0.04, 0.33], cast: false }));
    H.add(mesh(caps(0.01, 0.05), gM, { p: [0, 0.05, 0.345], r: [0, 0, Math.PI / 2], cast: false }));
  }
  for (let i = 0; i < 2; i++) {
    k.sh[i].add(mesh(sph(0.1, 20, 14), shirt, { p: [0, -0.02, 0] }));
    k.sh[i].add(mesh(caps(0.085, 0.2), shirt, { p: [0, -0.16, 0] }));
    k.el[i].add(mesh(caps(0.072, 0.2), spec.longSleeves ? shirt : skin, { p: [0, -0.13, 0] }));
    k.el[i].add(mesh(sph(0.075, 20, 14), skin, { p: [0, -0.3, 0.01], s: [0.9, 1.1, 0.75] }));
    k.el[i].add(mesh(caps(0.025, 0.04), skin, { p: [(i === 0 ? -1 : 1) * 0.05, -0.27, 0.04], r: [0.4, 0, (i === 0 ? 1 : -1) * 0.6] }));
    k.hp[i].add(mesh(caps(0.11, 0.24), pants, { p: [0, -0.2, 0] }));
    k.kn[i].add(mesh(caps(0.095, 0.24), pants, { p: [0, -0.2, 0] }));
    k.kn[i].add(mesh(caps(0.085, 0.16), shoe, { p: [0, -0.43, 0.06], r: [Math.PI / 2, 0, 0], s: [1.15, 1, 0.85] }));
  }
  return { k, d, face, height: 2.15, eyeY: 1.92 };
}

// ---------------------------------------------------------------- papercraft paper doll
const DIM_PAPER = DIM_BLOCKY;
function papercraft(spec) {
  const d = DIM_PAPER, k = skeleton(d), c = spec.colors || {};
  const T = 0.04; // card thickness
  const card = (w, h, color, o = {}) => {
    const m = new THREE.MeshLambertMaterial({ map: paperTexture(color, { edge: true, pattern: o.pattern, seed: o.seed }) });
    const side = new THREE.MeshLambertMaterial({ color: "#5a4636" });
    return mesh(new THREE.BoxGeometry(w, h, T), [side, side, side, side, m, m], o);
  };
  k.sp1.add(card(0.6, 0.36, c.shirt || "#3b82f6", { p: [0, 0.14, 0], pattern: "stripe" }));
  k.sp1.add(card(0.61, 0.1, c.pants || "#1f2937", { p: [0, 0, 0.005] }));
  k.sp2.add(card(0.66, 0.42, c.shirt || "#3b82f6", { p: [0, 0.16, 0], pattern: "dots" }));
  k.neck.add(card(0.18, 0.12, c.skin || SKIN[0], { p: [0, 0, -0.01] }));
  const headCard = card(0.58, 0.54, c.skin || SKIN[0], { p: [0, 0.27, 0] }); k.head.add(headCard);
  k.head.add(card(0.64, 0.2, c.hair || "#2b1a12", { p: [0, 0.52, 0.01], pattern: "hair" }));
  const face = flatFace(k.head, 0.27, T / 2 + 0.004, spec);
  if (spec.glasses) {
    const gM = flat("#1b1b1b");
    for (const sx of [-1, 1]) k.head.add(mesh(geo("plens", () => new THREE.RingGeometry(0.06, 0.078, 28)), gM, { p: [sx * 0.112, 0.32, T / 2 + 0.006], cast: false }));
  }
  for (let i = 0; i < 2; i++) {
    k.sh[i].add(card(0.2, 0.38, c.shirt || "#3b82f6", { p: [0, -0.15, -0.01] }));
    k.el[i].add(card(0.18, 0.46, c.skin || SKIN[0], { p: [0, -0.2, -0.015] }));
    k.hp[i].add(card(0.26, 0.46, c.pants || "#1f2937", { p: [0, -0.2, 0] }));
    k.kn[i].add(card(0.25, 0.42, c.pants || "#1f2937", { p: [0, -0.2, -0.005] }));
    k.kn[i].add(card(0.3, 0.13, c.shoe || "#f8fafc", { p: [0, -0.44, 0.01] }));
  }
  return { k, d, face, height: 2.2, eyeY: 1.95 };
}

const BUILDERS = { blocky, cartoon, papercraft };

export function buildCharacter(spec, style) {
  const ch = (BUILDERS[spec.style || style] || blocky)(spec);
  const s = spec.scale || 1;
  ch.k.root.scale.setScalar(s);
  ch.root = ch.k.root;
  ch.pose = (p) => applyPose(ch.k, p, ch.d);
  ch.headWorld = (v = new THREE.Vector3()) => { ch.k.head.updateWorldMatrix(true, false); return v.setFromMatrixPosition(ch.k.head.matrixWorld).add(new THREE.Vector3(0, 0.3 * s, 0)); };
  return ch;
}
