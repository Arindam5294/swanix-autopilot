// Sets: town street at night, block party, bedroom/study, plus a neutral stage. All geometry, lights and
// textures are procedural. Each builder returns { group, update(t, ctx), anchors, shadowBox }.
// paper=true turns a set into a pop-up papercraft diorama: matte printed card, pieces rise on hinges
// with a springy overshoot (motion rules from xikhar/papercraft, MIT).
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { rng, clamp, spring, smooth } from "./mathx";
import { asphalt, tiles, woodFloor, wallpaper, textCard, pages, glowSprite, paperTexture } from "./textures";

const NEON = ["#ff2bd6", "#22d3ee", "#a3e635", "#facc15", "#8b5cf6", "#fb7185"];

function M(o) { return new THREE.MeshStandardMaterial({ roughness: 0.7, metalness: 0, envMapIntensity: 0.3, ...o }); }
function box(w, h, d, mat, p, o = {}) {
  const g = o.round ? new RoundedBoxGeometry(w, h, d, 2, o.round) : new THREE.BoxGeometry(w, h, d);
  const m = new THREE.Mesh(g, mat);
  m.position.set(...p); m.castShadow = o.cast ?? true; m.receiveShadow = true;
  return m;
}
const emissive = (c, k = 3) => new THREE.MeshStandardMaterial({ color: "#000", emissive: new THREE.Color(c), emissiveIntensity: k, roughness: 1 });

// volumetric light cone (additive, fades with length and at the silhouette)
const beamMat = (color, k = 0.5) => new THREE.ShaderMaterial({
  uniforms: { color: { value: new THREE.Color(color) }, k: { value: k } },
  vertexShader: `varying float vY; varying vec3 vN; varying vec3 vV;
    void main(){ vY = uv.y; vec4 mv = modelViewMatrix * vec4(position,1.); vN = normalize(normalMatrix*normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix*mv; }`,
  fragmentShader: `uniform vec3 color; uniform float k; varying float vY; varying vec3 vN; varying vec3 vV;
    void main(){ float edge = pow(abs(dot(normalize(vN), normalize(vV))), 1.6); float a = pow(vY, 1.4) * edge * k; gl_FragColor = vec4(color * a, 1.0); }`,
  transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
});

function skyDome(top, bottom, stars = true, seed = 1) {
  const g = new THREE.Group();
  const sky = new THREE.Mesh(new THREE.SphereGeometry(300, 32, 16), new THREE.ShaderMaterial({
    uniforms: { top: { value: new THREE.Color(top) }, bottom: { value: new THREE.Color(bottom) } },
    vertexShader: `varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: `uniform vec3 top, bottom; varying vec3 vP; void main(){ float h = clamp(vP.y*1.4+0.1, 0., 1.); gl_FragColor = vec4(mix(bottom, top, pow(h, 0.7)), 1.); }`,
    side: THREE.BackSide, depthWrite: false, fog: false,
  }));
  g.add(sky);
  if (stars) {
    const r = rng(seed), n = 700, pos = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const th = r() * Math.PI * 2, ph = Math.acos(0.15 + r() * 0.85), R = 280;
      pos.set([R * Math.sin(ph) * Math.cos(th), R * Math.cos(ph), R * Math.sin(ph) * Math.sin(th)], i * 3);
    }
    const geo = new THREE.BufferGeometry(); geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.add(new THREE.Points(geo, new THREE.PointsMaterial({ color: "#dfe8ff", size: 1.3, sizeAttenuation: false, fog: false })));
  }
  return g;
}

// buildings with instanced windows along one side of a street
function buildingRow(group, side, z0, z1, r, o) {
  const winGeo = new THREE.PlaneGeometry(1.1, 1.4);
  const wins = [], cols = [];
  const pal = o.paper ? ["#e9c46a", "#f4a261", "#e76f51", "#8ab17d", "#2a9d8f", "#b5838d"] : ["#3b3f52", "#4a3f55", "#2f4858", "#514b45", "#3d4a5c", "#5a4a42"];
  let z = z0;
  const risers = [];
  while (z > z1) {
    const w = 7 + r() * 5, h = 9 + r() * 16, d = 9;
    const x = side * (9 + d / 2);
    const col = pal[Math.floor(r() * pal.length)];
    const mat = o.paper ? new THREE.MeshLambertMaterial({ map: paperTexture(col, { edge: true, pattern: "windows", seed: Math.floor(r() * 99) }) }) : M({ color: col, roughness: 0.85 });
    const b = new THREE.Group(); b.position.set(x, 0, z - w / 2);
    const m = box(d, h, w - 0.4, mat, [0, h / 2, 0]); b.add(m);
    if (!o.paper) {
      b.add(box(d + 0.4, 0.4, w - 0.1, M({ color: "#1c1d24" }), [0, h + 0.2, 0]));
      const fx = -side * (d / 2 + 0.02);
      for (let y = 3; y < h - 1.5; y += 2.6) for (let zz = -w / 2 + 1.6; zz < w / 2 - 1.2; zz += 1.9) {
        wins.push([x + fx, y, z - w / 2 + zz, side]);
        cols.push(r());
      }
      // shopfront at street level
      const shop = emissive(r() > 0.5 ? "#ffcf8a" : "#9fd8ff", 1.6);
      b.add(box(0.1, 1.8, w * 0.55, shop, [-side * (d / 2 + 0.03), 1.3, 0], { cast: false }));
      if (r() > 0.45) { // neon sign
        const nc = NEON[Math.floor(r() * NEON.length)];
        b.add(box(0.15, 0.5, 2.6, emissive(nc, 6), [-side * (d / 2 + 0.25), 3.4 + r() * 2, (r() - 0.5) * 2], { cast: false }));
      }
    }
    group.add(b); risers.push(b);
    z -= w;
  }
  if (wins.length) {
    const im = new THREE.InstancedMesh(winGeo, new THREE.MeshStandardMaterial({ color: "#111", emissive: "#ffffff", emissiveIntensity: 1, roughness: 0.3 }), wins.length);
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), c = new THREE.Color();
    wins.forEach(([x, y, z, s], i) => {
      q.setFromEuler(new THREE.Euler(0, -s * Math.PI / 2, 0));
      m4.compose(new THREE.Vector3(x, y, z), q, new THREE.Vector3(1, 1, 1));
      im.setMatrixAt(i, m4);
      const v = cols[i];
      c.set(v > 0.55 ? (v > 0.85 ? "#9fd0ff" : "#ffc777") : "#0c0e14");
      if (v > 0.55) c.multiplyScalar(0.9 + (v - 0.55) * 1.2);
      im.setColorAt(i, c);
    });
    group.add(im);
  }
  return risers;
}

function streetLamp(group, x, z, light = false) {
  const pole = M({ color: "#2a2d35", metalness: 0.6, roughness: 0.4 });
  group.add(box(0.18, 6, 0.18, pole, [x, 3, z]));
  group.add(box(1.4, 0.14, 0.14, pole, [x - Math.sign(x) * 0.6, 6, z]));
  group.add(box(0.6, 0.12, 0.4, emissive("#ffd9a0", 8), [x - Math.sign(x) * 1.2, 5.9, z], { cast: false }));
  if (light) {
    const l = new THREE.PointLight("#ffc98a", 40, 22, 1.6); l.position.set(x - Math.sign(x) * 1.2, 5.6, z); group.add(l);
  }
}

function stringLights(group, a, b, sag, n, colors, size = 0.09) {
  const pts = [];
  for (let i = 0; i <= n; i++) {
    const t = i / n;
    pts.push(new THREE.Vector3(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t - sag * 4 * t * (1 - t), a[2] + (b[2] - a[2]) * t));
  }
  const wire = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: "#111" }));
  group.add(wire);
  const im = new THREE.InstancedMesh(new THREE.SphereGeometry(size, 10, 8), new THREE.MeshBasicMaterial({ color: "#fff" }), n + 1);
  const m4 = new THREE.Matrix4(), c = new THREE.Color();
  pts.forEach((p, i) => { m4.makeTranslation(p.x, p.y - 0.08, p.z); im.setMatrixAt(i, m4); c.set(colors[i % colors.length]).multiplyScalar(2.2); im.setColorAt(i, c); });
  group.add(im);
  return im;
}

// --------------------------------------------------------------- street (night town)
export function street(o = {}) {
  const g = new THREE.Group(), r = rng(o.seed || 7);
  const road = new THREE.Mesh(new THREE.PlaneGeometry(10, 200), o.paper ? new THREE.MeshLambertMaterial({ map: paperTexture("#4b5563", { seed: 2 }) }) : M({ map: asphalt(), roughness: 0.55, metalness: 0.05 }));
  road.rotation.x = -Math.PI / 2; road.position.set(0, 0, -60); road.receiveShadow = true; g.add(road);
  for (let z = 30; z > -150; z -= 6) g.add(box(0.25, 0.02, 2.6, emissive("#e9e2c6", 0.6), [0, 0.012, z], { cast: false }));
  for (const s of [-1, 1]) {
    const walk = new THREE.Mesh(new THREE.BoxGeometry(4, 0.22, 200), o.paper ? new THREE.MeshLambertMaterial({ map: paperTexture("#cbbfa8", { seed: 4 }) }) : M({ map: tiles("#5b5e66"), roughness: 0.8 }));
    walk.position.set(s * 7, 0.11, -60); walk.receiveShadow = true; g.add(walk);
  }
  const risers = [...buildingRow(g, -1, 20, -140, r, o), ...buildingRow(g, 1, 20, -140, r, o)];
  for (let z = 14, i = 0; z > -120; z -= 15, i++) { streetLamp(g, -5.6, z, i < 3); streetLamp(g, 5.6, z - 7, i < 2); }
  // the party at the end of the street: a glowing house + bunting
  const party = new THREE.Group(); party.position.set(0, 0, -78); g.add(party);
  party.add(box(16, 9, 8, M({ color: "#2c2340" }), [0, 4.5, -6]));
  const pw = [];
  for (let i = 0; i < 6; i++) { const m = box(1.8, 2.2, 0.1, emissive(NEON[i % 6], 4), [-6 + i * 2.4, 3 + (i % 2) * 3, -1.9], { cast: false }); party.add(m); pw.push(m); }
  stringLights(party, [-9, 6, 2], [9, 6, 2], 1.4, 26, ["#ffd166", "#ff4fd8", "#4cc9f0"]);
  const pl = new THREE.PointLight("#ff3fd0", 120, 40, 1.4); pl.position.set(0, 4, 2); party.add(pl);
  const pl2 = new THREE.PointLight("#29d4ff", 90, 40, 1.4); pl2.position.set(4, 3, 3); party.add(pl2);
  g.add(skyDome(o.paper ? "#a6c1e8" : "#070b1f", o.paper ? "#f3d6c4" : "#2a1b48", !o.paper, o.seed));
  const moon = new THREE.Mesh(new THREE.SphereGeometry(5, 24, 16), new THREE.MeshBasicMaterial({ color: "#f4f1e8", fog: false }));
  moon.position.set(-60, 95, -220); g.add(moon);
  const hemi = new THREE.HemisphereLight(o.paper ? "#dfe9ff" : "#3a4a8a", o.paper ? "#c9a27e" : "#140d18", o.paper ? 1.4 : 0.9); g.add(hemi);
  const key = new THREE.DirectionalLight(o.paper ? "#fff1d6" : "#9fb4ff", o.paper ? 2.6 : 1.1);
  key.position.set(-18, 30, 14); key.castShadow = true; g.add(key); g.add(key.target);
  return {
    group: g, key, fog: new THREE.FogExp2(o.paper ? "#e9dccb" : "#0d1030", o.paper ? 0.006 : 0.016), risers: o.paper ? risers : [],
    anchors: { center: [0, 0, 0], party: [0, 0, -78] },
    update(t, ctx) {
      const b = ctx.beat || 0;
      pw.forEach((m, i) => { m.material.emissiveIntensity = 2 + 3 * Math.max(0, Math.sin((b + i * 0.25) * Math.PI)); });
      pl.intensity = 80 + 60 * Math.abs(Math.sin(b * Math.PI)); pl2.intensity = 60 + 50 * Math.abs(Math.cos(b * Math.PI * 0.5));
    },
  };
}

// --------------------------------------------------------------- block party
export function party(o = {}) {
  const g = new THREE.Group(), r = rng(o.seed || 3);
  const N = 9, S = 1.3;
  const tile = new THREE.InstancedMesh(new RoundedBoxGeometry(S * 0.96, 0.08, S * 0.96, 2, 0.03),
    new THREE.MeshBasicMaterial({ color: "#ffffff" }), N * N);
  const m4 = new THREE.Matrix4();
  for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) { m4.makeTranslation((i - (N - 1) / 2) * S, 0.04, (j - (N - 1) / 2) * S); tile.setMatrixAt(i * N + j, m4); tile.setColorAt(i * N + j, new THREE.Color("#000")); }
  tile.receiveShadow = true; g.add(tile);
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(120, 120), o.paper ? new THREE.MeshLambertMaterial({ map: paperTexture("#cdb9a0", { seed: 6 }) }) : M({ map: tiles("#2b2d33"), roughness: 0.6 }));
  ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; g.add(ground);
  // DJ booth + speakers
  const booth = new THREE.Group(); booth.position.set(0, 0, -7.5); g.add(booth);
  booth.add(box(4.2, 1.2, 1.2, M({ color: "#15151c", roughness: 0.4, metalness: 0.3 }), [0, 0.6, 0], { round: 0.05 }));
  booth.add(box(4.0, 0.12, 1.0, emissive("#8b5cf6", 3), [0, 0.9, 0.62], { cast: false }));
  for (const sx of [-1, 1]) {
    booth.add(box(1.3, 2.6, 1.1, M({ color: "#101015", roughness: 0.5 }), [sx * 3.4, 1.3, 0], { round: 0.06 }));
    for (const y of [0.75, 1.85]) {
      const cone = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, 0.05, 32), M({ color: "#2a2a33", roughness: 0.3, metalness: 0.4 }));
      cone.rotation.x = Math.PI / 2; cone.position.set(sx * 3.4, y, 0.56); booth.add(cone);
    }
  }
  // back wall with a big LED panel
  const led = box(16, 5, 0.3, emissive("#2a0a3f", 1.4), [0, 3.5, -10], { cast: false }); g.add(led);
  g.add(box(28, 9, 1, M({ color: "#191624", roughness: 0.9 }), [0, 4.5, -10.8]));
  // string lights overhead
  const bulbs = [];
  for (let k = 0; k < 4; k++) bulbs.push(stringLights(g, [-10, 6.2, -8 + k * 4], [10, 6.2, -6 + k * 4], 1.0, 30, ["#ffd166", "#ff7ad9", "#7ee7ff", "#b9fbc0"], 0.07));
  // moving spotlights with volumetric beams
  const spots = [];
  const cols = ["#ff2bd6", "#22d3ee", "#facc15"];
  cols.forEach((c, i) => {
    const s = new THREE.SpotLight(c, 70, 40, 0.3, 0.6, 1.2); s.position.set(-6 + i * 6, 9, -6); g.add(s); g.add(s.target);
    const beam = new THREE.Mesh(new THREE.ConeGeometry(2.6, 11, 32, 1, true), beamMat(c, 0.16));
    beam.visible = !o.paper; g.add(beam); spots.push({ s, beam, i });
  });
  // disco ball
  const ball = new THREE.Mesh(new THREE.IcosahedronGeometry(0.7, 3), new THREE.MeshStandardMaterial({ color: "#d8dde6", metalness: 1, roughness: 0.12, flatShading: true, envMapIntensity: 1.6 }));
  ball.position.set(0, 6.6, -2); g.add(ball);
  // confetti
  const CN = 420, conf = new THREE.InstancedMesh(new THREE.PlaneGeometry(0.09, 0.14), new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.5, emissive: "#ffffff", emissiveIntensity: 0.08 }), CN);
  const seeds = [];
  for (let i = 0; i < CN; i++) { seeds.push([r() * 18 - 9, r() * 7, r() * 14 - 9, r() * 6, r() * 6, 0.6 + r() * 0.8]); conf.setColorAt(i, new THREE.Color(NEON[i % NEON.length])); }
  conf.castShadow = false; g.add(conf);
  // background city silhouettes + sky
  for (let i = 0; i < 14; i++) g.add(box(6 + r() * 6, 10 + r() * 22, 6, M({ color: "#120f1d", roughness: 1 }), [-45 + i * 7, 8, -30 - r() * 10], { cast: false }));
  g.add(skyDome(o.paper ? "#b9c7f0" : "#05030f", o.paper ? "#f5d3c8" : "#2b1150", !o.paper, 9));
  const hemi = new THREE.HemisphereLight(o.paper ? "#e8ecff" : "#4b2a7a", o.paper ? "#b48c6a" : "#0a0510", o.paper ? 1.3 : 0.45); g.add(hemi);
  const key = new THREE.DirectionalLight(o.paper ? "#fff3dc" : "#c7b2ff", o.paper ? 2.4 : 0.55); key.position.set(8, 16, 10); key.castShadow = true; g.add(key); g.add(key.target);
  const fill = new THREE.PointLight("#ff4fd8", 14, 25, 1.6); fill.position.set(-6, 3, 6); g.add(fill);
  const fill2 = new THREE.PointLight("#3dd6ff", 12, 25, 1.6); fill2.position.set(7, 3, 4); g.add(fill2);
  const dummy = new THREE.Object3D(), col = new THREE.Color();
  return {
    group: g, key, fog: new THREE.FogExp2(o.paper ? "#ead8c8" : "#120a24", o.paper ? 0.008 : 0.028), risers: [],
    anchors: { center: [0, 0, 0], booth: [0, 0, -7.5] },
    update(t, ctx) {
      const b = ctx.beat || 0, bi = Math.floor(b);
      // dance floor: a different pattern every bar, flashes on the beat
      const pulse = Math.pow(1 - (b - bi), 2.2);
      for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) {
        const h = Math.sin(i * 12.9898 + j * 78.233 + Math.floor(bi / 2) * 3.1) * 43758.5;
        const v = h - Math.floor(h);
        const on = ((i + j + bi) % 3 === 0) || v > 0.72;
        col.set(NEON[(i * 3 + j + Math.floor(bi / 4)) % NEON.length]).multiplyScalar(o.paper ? (on ? 0.55 + 0.25 * pulse : 0.3) : on ? 0.45 + 1.1 * pulse : 0.025);
        tile.setColorAt(i * N + j, col);
      }
      tile.instanceColor.needsUpdate = true;
      led.material.emissive.setHSL((0.75 + b * 0.03) % 1, 0.85, 0.12); led.material.emissiveIntensity = 0.5 + 0.6 * pulse;
      spots.forEach(({ s, beam, i }) => {
        const a = t * (0.6 + i * 0.17) + i * 2.1;
        const tx = Math.sin(a) * 5, tz = Math.cos(a * 0.8) * 4 - 1;
        s.target.position.set(tx, 0, tz); s.target.updateMatrixWorld();
        const from = s.position, dir = new THREE.Vector3(tx - from.x, -from.y, tz - from.z);
        const len = dir.length(); dir.normalize();
        beam.position.copy(from).addScaledVector(dir, len * 0.5 * 0.95);
        beam.scale.set(1, (len * 0.95) / 11, 1);
        beam.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), dir);
        s.intensity = 45 + 45 * pulse;
      });
      ball.rotation.y = t * 0.9;
      for (let i = 0; i < CN; i++) {
        const [x, y0, z, a, bb, sp] = seeds[i];
        const y = 7.5 - ((y0 + t * sp) % 7.5);
        dummy.position.set(x + Math.sin(t * 1.3 + a) * 0.4, y, z + Math.cos(t + bb) * 0.3);
        dummy.rotation.set(t * 3 + a, t * 2.1 + bb, t * 1.7);
        dummy.updateMatrix(); conf.setMatrixAt(i, dummy.matrix);
      }
      conf.instanceMatrix.needsUpdate = true;
      fill.intensity = 8 + 12 * pulse; fill2.intensity = 7 + 9 * (1 - pulse);
    },
  };
}

// --------------------------------------------------------------- bedroom / study
export function room(o = {}) {
  const g = new THREE.Group();
  const P = !!o.paper;
  const W = 9, D = 8, H = 4.2;
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(W, D), P ? new THREE.MeshLambertMaterial({ map: paperTexture("#c79a6b", { seed: 12 }) }) : M({ map: woodFloor(), roughness: 0.45, envMapIntensity: 0.5 }));
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; g.add(floor);
  const wallM = P ? new THREE.MeshLambertMaterial({ map: paperTexture("#8fb3d9", { seed: 13 }) }) : M({ map: wallpaper("#2b3550", "#313c5b"), roughness: 0.9 });
  const back = box(W, H, 0.2, wallM, [0, H / 2, -D / 2]); g.add(back);
  g.add(box(0.2, H, D, wallM, [-W / 2, H / 2, 0]));
  g.add(box(0.2, H, D, wallM, [W / 2, H / 2, 0]));
  g.add(box(W, 0.22, 0.06, M({ color: "#e8e2d6" }), [0, 0.11, -D / 2 + 0.13]));
  // front wall as one-sided planes facing into the room: visible in reverse shots, invisible to cameras outside it
  const front = new THREE.Group(); front.position.set(0, 0, D / 2); front.rotation.y = Math.PI; g.add(front);
  const fw = new THREE.Mesh(new THREE.PlaneGeometry(W, H), wallM); fw.position.y = H / 2; fw.receiveShadow = true; front.add(fw);
  const plane = (w, h, mat, p) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat); m.position.set(...p); m.receiveShadow = true; front.add(m); return m; };
  plane(1.4, 3.0, P ? new THREE.MeshLambertMaterial({ map: paperTexture("#8d5a3b", { edge: true, seed: 41 }) }) : M({ color: "#6b4430", roughness: 0.55 }), [-2.6, 1.5, 0.01]);
  plane(1.6, 0.16, M({ color: "#e8e2d6" }), [-2.6, 3.06, 0.012]);
  const tt = textCard("timetable", 512, 640, "#f8fafc", [{ t: "STUDY PLAN", size: 56, color: "#0f172a" }, { t: "06:00  Maths", size: 40, color: "#334155", weight: 600 }, { t: "09:00  Soil & Water", size: 40, color: "#334155", weight: 600 }, { t: "14:00  Farm Machinery", size: 40, color: "#334155", weight: 600 }, { t: "18:00  PYQs", size: 40, color: "#334155", weight: 600 }, { t: "23:00  Revision", size: 40, color: "#dc2626", weight: 700 }], { top: 60, border: "#0f172a" });
  plane(1.2, 1.5, M({ map: tt, roughness: 0.7 }), [0.4, 2.4, 0.01]);
  const pf = textCard("frame", 256, 256, "#1e293b", [{ t: "KEEP", size: 60, color: "#facc15" }, { t: "GOING", size: 52, color: "#e2e8f0" }], { top: 70, border: "#facc15" });
  plane(0.8, 0.8, M({ map: pf, roughness: 0.5 }), [2.3, 2.6, 0.01]);
  plane(W, 0.22, M({ color: "#e8e2d6" }), [0, 0.11, 0.012]);
  // window with the party outside (emissive glass that pulses with the party lights)
  const winX = 1.45;
  g.add(box(3.0, 2.3, 0.18, M({ color: "#e9e4da", roughness: 0.6 }), [winX, 2.55, -D / 2 + 0.12]));
  const glass = box(2.7, 2.0, 0.05, emissive("#5a2a7a", 0.8), [winX, 2.55, -D / 2 + 0.22], { cast: false }); g.add(glass);
  const city = box(2.7, 0.9, 0.04, emissive("#120a22", 1), [winX, 1.95, -D / 2 + 0.25], { cast: false }); g.add(city);
  g.add(box(0.08, 2.0, 0.08, M({ color: "#e9e4da" }), [winX, 2.55, -D / 2 + 0.27]));
  g.add(box(2.7, 0.08, 0.08, M({ color: "#e9e4da" }), [winX, 2.55, -D / 2 + 0.27]));
  const curtain = M({ color: "#7a2e3a", roughness: 0.95 });
  for (const sx of [-1, 1]) for (let k = 0; k < 4; k++) g.add(box(0.22, 2.9, 0.12, curtain, [winX + sx * (1.75 + k * 0.17), 2.4, -D / 2 + 0.38 + (k % 2) * 0.05]));
  const winLight = new THREE.SpotLight("#ff40d0", 10, 14, 0.7, 0.8, 1.3); winLight.position.set(winX, 2.6, -D / 2 + 0.5); winLight.target.position.set(0.5, 0.8, 0.5); g.add(winLight, winLight.target);
  // desk, chair, lamp, books
  const wood = P ? new THREE.MeshLambertMaterial({ map: paperTexture("#a0714f", { edge: true, seed: 14 }) }) : M({ color: "#7a5236", roughness: 0.5, envMapIntensity: 0.4 });
  const desk = new THREE.Group(); desk.position.set(0, 0, -1.2); g.add(desk);
  desk.add(box(3.2, 0.1, 1.4, wood, [0, 1.05, 0], { round: 0.02 }));
  for (const [x, z] of [[-1.5, -0.6], [1.5, -0.6], [-1.5, 0.6], [1.5, 0.6]]) desk.add(box(0.1, 1.0, 0.1, wood, [x, 0.5, z]));
  desk.add(box(0.9, 0.7, 1.2, wood, [1.0, 0.45, 0]));
  const chair = new THREE.Group(); chair.position.set(0, 0, 0.15); g.add(chair);
  const chairM = M({ color: "#1f2937", roughness: 0.55 });
  chair.add(box(0.95, 0.1, 0.9, chairM, [0, 0.5, 0], { round: 0.03 }));
  chair.add(box(0.95, 0.55, 0.1, chairM, [0, 0.86, 0.45], { round: 0.03 }));
  for (const sx of [-1, 1]) chair.add(box(0.06, 0.36, 0.06, chairM, [sx * 0.4, 0.62, 0.45]));
  for (const [x, z] of [[-0.4, -0.38], [0.4, -0.38], [-0.4, 0.38], [0.4, 0.38]]) chair.add(box(0.07, 0.5, 0.07, chairM, [x, 0.25, z]));
  // lamp
  const lampM = M({ color: "#e2e8f0", metalness: 0.5, roughness: 0.3 });
  desk.add(box(0.34, 0.06, 0.34, lampM, [-1.15, 1.13, -0.35]));
  desk.add(box(0.05, 0.9, 0.05, lampM, [-1.15, 1.58, -0.35]));
  const shade = new THREE.Mesh(new THREE.ConeGeometry(0.28, 0.32, 24, 1, true), M({ color: "#f59e0b", side: THREE.DoubleSide, roughness: 0.5 }));
  shade.position.set(-0.85, 1.98, -0.25); shade.rotation.z = -0.35; shade.castShadow = true; desk.add(shade);
  const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.07, 12, 8), emissive("#fff2c4", 3.5)); bulb.position.set(-0.82, 1.88, -0.24); desk.add(bulb);
  const lamp = new THREE.SpotLight("#ffc98a", 9, 9, 0.95, 0.65, 1.4); lamp.position.set(-0.8, 1.85, -1.42); lamp.target.position.set(-0.1, 1.0, -1.0);
  lamp.castShadow = true; lamp.shadow.mapSize.set(1024, 1024); lamp.shadow.bias = -0.0008; lamp.shadow.radius = 4; g.add(lamp, lamp.target);
  const lampGlow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowSprite(), color: "#ffcf8a", transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, opacity: 0.22 }));
  lampGlow.scale.set(1.1, 1.1, 1); lampGlow.position.set(-0.82, 1.86, -1.44); g.add(lampGlow);
  // books + the GATE book
  const bookCols = ["#1d4ed8", "#b91c1c", "#047857", "#7c3aed", "#ea580c", "#0f766e"];
  for (let i = 0; i < 6; i++) desk.add(box(0.75 - i * 0.04, 0.09, 0.55, M({ color: bookCols[i], roughness: 0.6 }), [1.1, 1.15 + i * 0.09, -0.25], { round: 0.01 }));
  const cover = textCard("gatebook", 512, 512, "#0b3a75", [{ t: "GATE", size: 150, color: "#ffd166" }, { t: "AGRICULTURAL", size: 44, color: "#fff" }, { t: "ENGINEERING", size: 44, color: "#fff" }, { t: "2027", size: 90, color: "#7dd3fc" }], { border: "#ffd166", top: 70, noise: 0.05 });
  const gateBook = box(0.62, 0.11, 0.82, [M({ color: "#f3efe3" }), M({ color: "#f3efe3" }), M({ map: cover, roughness: 0.55 }), M({ color: "#0b3a75" }), M({ color: "#f3efe3" }), M({ color: "#0b3a75" })], [0.55, 1.16, 0.1], { round: 0 });
  gateBook.rotation.y = -0.35; desk.add(gateBook);
  const open = new THREE.Mesh(new THREE.PlaneGeometry(1.0, 0.5), M({ map: pages(3), roughness: 0.8 }));
  open.rotation.x = -Math.PI / 2 + 0.06; open.position.set(-0.3, 1.112, 0.25); open.receiveShadow = true; desk.add(open);
  const mug = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.08, 0.2, 20), M({ color: "#f8fafc", roughness: 0.3 })); mug.position.set(-1.25, 1.2, 0.35); mug.castShadow = true; desk.add(mug);
  // poster + sticky notes + clock
  const poster = textCard("poster", 512, 720, "#111827", [{ t: "GATE", size: 170, color: "#facc15" }, { t: "2027", size: 150, color: "#f8fafc" }, { t: "FOCUS MODE: ON", size: 46, color: "#38bdf8" }, { t: "no party till Feb", size: 38, color: "#94a3b8", weight: 600 }], { border: "#facc15", top: 90 });
  g.add(box(1.5, 2.1, 0.04, M({ map: poster, roughness: 0.6 }), [-1.05, 2.6, -D / 2 + 0.13], { cast: false }));
  const noteCols = ["#fde047", "#f9a8d4", "#86efac", "#7dd3fc"];
  for (let i = 0; i < 7; i++) { const n = box(0.36, 0.36, 0.02, M({ color: noteCols[i % 4], roughness: 0.8 }), [-3.5 + (i % 4) * 0.42, 2.25 + Math.floor(i / 4) * 0.45, -D / 2 + 0.12], { cast: false }); n.rotation.z = (i * 0.37 % 0.4) - 0.2; g.add(n); }
  const clockFace = textCard("clock", 256, 256, "#f8fafc", [{ t: "2:47", size: 80, color: "#0f172a" }, { t: "AM", size: 40, color: "#ef4444" }], { top: 60, border: "#0f172a" });
  const clock = box(0.7, 0.7, 0.05, M({ map: clockFace }), [-W / 2 + 0.14, 3.0, -1.2], { cast: false }); clock.rotation.y = Math.PI / 2; g.add(clock);
  // bed + shelf
  const bed = new THREE.Group(); bed.position.set(-3.1, 0, 1.6); g.add(bed);
  bed.add(box(2.4, 0.55, 3.6, wood, [0, 0.28, 0]));
  bed.add(box(2.3, 0.3, 3.5, M({ color: "#e2e8f0", roughness: 0.9 }), [0, 0.68, 0], { round: 0.1 }));
  bed.add(box(2.3, 0.22, 2.0, M({ color: "#4f46e5", roughness: 0.9 }), [0, 0.86, 0.7], { round: 0.08 }));
  bed.add(box(1.0, 0.25, 0.6, M({ color: "#f1f5f9", roughness: 0.95 }), [0, 0.95, -1.3], { round: 0.1 }));
  for (let i = 0; i < 9; i++) g.add(box(0.14 + (i % 3) * 0.03, 0.5 + (i % 4) * 0.08, 0.4, M({ color: bookCols[i % 6] }), [3.2 + i * 0.2, 3.25 + (0.25 + (i % 4) * 0.04), -D / 2 + 0.35]));
  g.add(box(2.2, 0.08, 0.5, wood, [3.95, 3.25, -D / 2 + 0.35]));
  // dust motes in the lamp beam
  const DN = 160, dust = new THREE.InstancedMesh(new THREE.SphereGeometry(0.008, 6, 4), new THREE.MeshBasicMaterial({ color: "#ffe7b8", transparent: true, opacity: 0.8 }), DN);
  const rr = rng(77), ds = []; for (let i = 0; i < DN; i++) ds.push([rr() * 1.6 - 1.2, rr() * 1.0 + 1.1, rr() * 1.4 - 2.0, rr() * 6]);
  g.add(dust);
  const hemi = new THREE.HemisphereLight(P ? "#eef2ff" : "#33406b", P ? "#b88a62" : "#1a1210", P ? 1.3 : 0.55); g.add(hemi);
  const key = new THREE.DirectionalLight(P ? "#fff4df" : "#5b6fd6", P ? 2.2 : 0.35); key.position.set(6, 9, 6); key.castShadow = true; g.add(key, key.target);
  const rim = new THREE.PointLight("#5a7cff", 18, 10, 1.6); rim.position.set(3.5, 3.2, 2.5); g.add(rim);
  const dummy = new THREE.Object3D();
  return {
    group: g, key, lamp, fog: new THREE.FogExp2(P ? "#efe3d3" : "#0a0c18", P ? 0.01 : 0.025), risers: [],
    anchors: { center: [0, 0, 0], chair: [0, 0, 0.15], desk: [0, 1.1, -1.2], book: [0.45, 1.2, -1.05], window: [winX, 2.5, -D / 2] },
    update(t, ctx) {
      const b = ctx.beat || 0, pulse = Math.pow(1 - (b - Math.floor(b)), 2);
      const hue = (Math.floor(b) * 0.27) % 1;
      glass.material.emissive.setHSL(hue, 0.85, 0.3); glass.material.emissiveIntensity = 0.5 + 1.1 * pulse;
      winLight.color.setHSL(hue, 0.9, 0.55); winLight.intensity = 5 + 16 * pulse;
      for (let i = 0; i < DN; i++) {
        const [x, y, z, a] = ds[i];
        dummy.position.set(x + Math.sin(t * 0.3 + a) * 0.15, y + Math.sin(t * 0.21 + a * 2) * 0.12, z + Math.cos(t * 0.25 + a) * 0.12);
        dummy.updateMatrix(); dust.setMatrixAt(i, dummy.matrix);
      }
      dust.instanceMatrix.needsUpdate = true;
    },
  };
}

// --------------------------------------------------------------- neutral stage (generic briefs)
export function stage(o = {}) {
  const g = new THREE.Group();
  const floor = new THREE.Mesh(new THREE.CircleGeometry(30, 64), o.paper ? new THREE.MeshLambertMaterial({ map: paperTexture("#d8c3a5", { seed: 31 }) }) : M({ color: "#1b1e2b", roughness: 0.35, metalness: 0.1, envMapIntensity: 0.6 }));
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; g.add(floor);
  const cyc = new THREE.Mesh(new THREE.CylinderGeometry(22, 22, 16, 64, 1, true, Math.PI * 0.75, Math.PI * 1.5), M({ color: o.paper ? "#e8d9c4" : "#262a3d", side: THREE.BackSide, roughness: 1 }));
  cyc.position.y = 8; g.add(cyc);
  const hemi = new THREE.HemisphereLight("#d9e1ec", "#1c1d22", 0.8); g.add(hemi);
  const key = new THREE.DirectionalLight("#fff0dc", 2.2); key.position.set(-6, 10, 8); key.castShadow = true; g.add(key, key.target);
  const rim = new THREE.SpotLight("#cfd8e6", 70, 30, 0.5, 0.7, 1.4);   // neutral rim: the old violet rim tinted every stage film pink rim.position.set(5, 7, -6); g.add(rim, rim.target);
  return { group: g, key, fog: new THREE.FogExp2(o.paper ? "#eadbc8" : "#0b0d16", 0.02), risers: [], anchors: { center: [0, 0, 0] }, update() {} };
}

export const SETS = { street, party, room, stage };

// pop-up hinge rise for papercraft risers (pieces rise from flat with a spring overshoot, staggered)
export function riseUpdate(risers, t) {
  risers.forEach((p, i) => {
    const k = spring(clamp((t - 0.05 * (i % 14)) / 0.7));
    p.rotation.z = (1 - k) * (Math.PI / 2) * (p.position.x < 0 ? -1 : 1);
    p.visible = t > 0.05 * (i % 14) - 0.01;
  });
}
