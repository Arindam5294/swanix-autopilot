// Camera moves: static, dolly, push-in, pull-out, crane, track, orbit, plus whip-pan in/out, handheld
// shake, dutch roll and an fov punch for smash cuts. The director (motionstudio/cinema/director.py)
// writes concrete from/to positions; this file only evaluates them per (sub)frame.
import * as THREE from "three";
import { EASE, lerp, lerp3, fbm, clamp, expoIn, expoOut } from "./mathx";

const _p = new THREE.Vector3(), _t = new THREE.Vector3(), _d = new THREE.Vector3(), _up = new THREE.Vector3(0, 1, 0);

export function evalCamera(c, t, dur) {
  const ease = EASE[c.ease || "inout"] || EASE.inout;
  const k = ease(dur > 0 ? t / dur : 0);
  let pos, target, fov;
  if (c.move === "orbit") {
    const o = c.orbit;
    const a = lerp(o.a0, o.a1, k), r = lerp(o.r0, o.r1 ?? o.r0, k), h = lerp(o.h0, o.h1 ?? o.h0, k);
    pos = [o.center[0] + Math.sin(a) * r, o.center[1] + h, o.center[2] + Math.cos(a) * r];
    target = [o.center[0], o.center[1] + (o.lookY ?? 1.3), o.center[2]];
    fov = lerp(c.from?.fov ?? 35, c.to?.fov ?? c.from?.fov ?? 35, k);
  } else {
    const f = c.from, e = c.to || c.from;
    pos = lerp3(f.pos, e.pos, k);
    target = lerp3(f.target, e.target, k);
    fov = lerp(f.fov ?? 35, e.fov ?? f.fov ?? 35, k);
  }
  _p.set(...pos); _t.set(...target);
  // handheld: low-frequency fractal noise on position and aim
  const hh = c.shake || 0;
  if (hh > 0) {
    const s = c.seed || 1;
    _p.x += fbm(t * 1.1, s) * 0.06 * hh; _p.y += fbm(t * 1.3, s + 2) * 0.05 * hh; _p.z += fbm(t * 0.9, s + 4) * 0.04 * hh;
    _t.x += fbm(t * 1.6, s + 6) * 0.08 * hh; _t.y += fbm(t * 1.4, s + 8) * 0.07 * hh;
  }
  // whip pans: swing the aim around the camera (fast in, fast out); motion blur does the rest
  let yaw = 0;
  if (c.whipOut) { const d = c.whipOut.dur || 0.25; const q = clamp((t - (dur - d)) / d); yaw += (c.whipOut.dir || 1) * 1.25 * expoIn(q); }
  if (c.whipIn) { const d = c.whipIn.dur || 0.25; const q = clamp(t / d); yaw += -(c.whipIn.dir || 1) * 1.25 * (1 - expoOut(q)); }
  if (yaw) { _d.subVectors(_t, _p).applyAxisAngle(_up, yaw); _t.copy(_p).add(_d); }
  if (c.punch) { const q = clamp(t / (c.punch.dur || 0.3)); fov *= 1 - (c.punch.amt || 0.12) * (1 - expoOut(q)); }
  let roll = (c.roll || 0) + (hh > 0 ? fbm(t * 0.8, (c.seed || 1) + 10) * 0.01 * hh : 0);
  return { pos: _p.clone(), target: _t.clone(), fov, roll, speed: Math.abs(yaw) };
}

export function applyCamera(cam, e) {
  cam.position.copy(e.pos);
  cam.up.set(0, 1, 0);
  cam.lookAt(e.target);
  if (e.roll) cam.rotateZ(e.roll);
  if (Math.abs(cam.fov - e.fov) > 1e-4) { cam.fov = e.fov; cam.updateProjectionMatrix(); }
}
