// Motion Cinema post pipeline (WebGL, runs headless on SwiftShader / CPU).
//
//   scene x N shutter samples (motion blur, accumulated in HDR)
//     -> circle-of-confusion + spiral-gather depth of field
//     -> bloom (threshold, 1/4 + 1/8 res separable blur)
//     -> final: pseudo lens flare (ghosts + halo), light leak, chromatic aberration,
//        exposure + ACES filmic, named film look (lift/gamma/gain, split tone, saturation,
//        contrast, temperature), vignette, film grain, fades/flash.
//
// The physical DoF (CoC = aperture * |1/focus - 1/z|, golden-angle spiral gather, background never
// bleeding over a sharp foreground) is adapted from Lemo-Opuscar core/three/post.js
// (MIT, (c) 2026 SecondFirst Pty Ltd t/a LemoLab, https://github.com/lemomo-ai/lemo-opuscar).
// Glow / light-leak / lens-flare / grain / CA families follow the effect list of EffectCraft
// (MIT OR Apache-2.0, https://github.com/storytold/effectcraft); the GLSL here is written for this project.
import * as THREE from "three";

const VS = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }`;

const quad = (() => {
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute([-1, 3, 0, -1, -1, 0, 3, -1, 0], 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute([0, 2, 0, 0, 2, 0], 2));
  return g;
})();

class FSQ {
  constructor(material) {
    this.mesh = new THREE.Mesh(quad, material);
    this.cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    this.material = material;
  }
  render(renderer, target) {
    renderer.setRenderTarget(target);
    renderer.render(this.mesh, this.cam);
  }
}

const mat = (fs, uniforms, extra = {}) =>
  new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: fs, uniforms, depthTest: false, depthWrite: false, ...extra });

const ACCUM = `varying vec2 vUv; uniform sampler2D tIn; uniform float w; void main(){ gl_FragColor = vec4(texture2D(tIn, vUv).rgb * w, w); }`;

const COC = `
#include <packing>
varying vec2 vUv; uniform sampler2D tColor, tDepth; uniform float focus, aper, maxCoc, near, far;
void main(){
  float d = texture2D(tDepth, vUv).x;
  float z = -perspectiveDepthToViewZ(d, near, far);
  float c = clamp(aper * (1.0/focus - 1.0/z), -maxCoc, maxCoc);
  gl_FragColor = vec4(texture2D(tColor, vUv).rgb, c);
}`;

const GATHER = `
varying vec2 vUv; uniform sampler2D tIn; uniform vec2 res; uniform float maxCoc;
void main(){
  vec4 c0 = texture2D(tIn, vUv); float a0 = abs(c0.a);
  vec3 acc = c0.rgb / (a0*a0*0.25 + 1.); float wsum = 1. / (a0*a0*0.25 + 1.);
  const int N = 48;
  for (int i = 0; i < N; i++) {
    float r = maxCoc * sqrt((float(i) + .5) / float(N));
    float th = float(i) * 2.39996;
    vec2 off = vec2(cos(th), sin(th)) * r / res;
    vec4 s = texture2D(tIn, vUv + off);
    float sa = abs(s.a);
    if (s.a > c0.a) sa = min(sa, max(a0, 0.));
    float w = smoothstep(r - 1.5, r + .5, sa) / (sa*sa*0.25 + 1.);
    acc += s.rgb * w; wsum += w;
  }
  gl_FragColor = vec4(acc / wsum, 1.);
}`;

// camera motion blur: reproject each pixel with last frame's camera, blur along the screen-space velocity
const VEL = `
varying vec2 vUv; uniform sampler2D tColor, tDepth; uniform mat4 invVP, prevVP; uniform float amount, maxLen;
void main(){
  float d = texture2D(tDepth, vUv).x;
  vec4 ndc = vec4(vUv * 2.0 - 1.0, d * 2.0 - 1.0, 1.0);
  vec4 wp = invVP * ndc; wp /= wp.w;
  vec4 pp = prevVP * wp; vec2 puv = pp.xy / pp.w * 0.5 + 0.5;
  vec2 v = (vUv - puv) * amount;
  float L = length(v); if (L > maxLen) v *= maxLen / L;
  vec3 acc = vec3(0.); const int N = 12;
  for (int i = 0; i < N; i++) { float k = float(i) / float(N - 1) - 0.5; acc += texture2D(tColor, vUv + v * k).rgb; }
  gl_FragColor = vec4(acc / float(N), 1.0);
}`;

const BRIGHT = `varying vec2 vUv; uniform sampler2D tIn; uniform float thr; uniform vec2 px;
void main(){
  vec3 c = vec3(0.);
  for (int x=-1; x<=1; x++) for (int y=-1; y<=1; y++) c += texture2D(tIn, vUv + vec2(float(x), float(y))*px).rgb;
  c /= 9.;
  float l = max(c.r, max(c.g, c.b));
  gl_FragColor = vec4(c * smoothstep(thr, thr + 0.6, l), 1.);
}`;

const BLUR = `varying vec2 vUv; uniform sampler2D tIn; uniform vec2 dir;
void main(){
  vec3 c = texture2D(tIn, vUv).rgb * 0.2270270270;
  c += texture2D(tIn, vUv + dir*1.3846153846).rgb * 0.3162162162;
  c += texture2D(tIn, vUv - dir*1.3846153846).rgb * 0.3162162162;
  c += texture2D(tIn, vUv + dir*3.2307692308).rgb * 0.0702702703;
  c += texture2D(tIn, vUv - dir*3.2307692308).rgb * 0.0702702703;
  gl_FragColor = vec4(c, 1.);
}`;

const FINAL = `
varying vec2 vUv;
uniform sampler2D tImg, tB1, tB2;
uniform float time, exposure, bloom, flare, leak, leakSeed, ca, grain, vignette, fade, flash, aspect;
uniform vec3 lift, gamma, gain, shadowTint, highTint, flash3;
uniform float sat, contrast, temp, tint, fadeBlack;
float hash(vec2 p){ p = fract(p*vec2(123.34, 456.21)); p += dot(p, p+45.32); return fract(p.x*p.y); }
vec3 aces(vec3 x){ const float a=2.51, b=0.03, c=2.43, d=0.59, e=0.14; return clamp((x*(a*x+b))/(x*(c*x+d)+e), 0., 1.); }
vec3 sampleImg(vec2 uv){
  vec2 d = uv - .5; float k = ca * dot(d, d);
  return vec3(texture2D(tImg, uv - d*k).r, texture2D(tImg, uv).g, texture2D(tImg, uv + d*k).b);
}
vec3 bloomAt(vec2 uv){ return texture2D(tB1, uv).rgb * 0.6 + texture2D(tB2, uv).rgb * 0.9; }
void main(){
  vec2 uv = vUv;
  vec3 col = sampleImg(uv) + bloomAt(uv) * bloom;
  // pseudo lens flare: ghosts mirrored through the centre + a thin halo, chroma-shifted
  if (flare > 0.0) {
    vec2 g = vec2(1.0) - uv; vec2 gv = (vec2(.5) - g) * 0.42; vec3 fl = vec3(0.);
    for (int i = 0; i < 4; i++) {
      vec2 o = fract(g + gv * float(i));
      float wgt = pow(1.0 - length(vec2(.5) - o) / 0.7071, 6.0);
      fl += vec3(texture2D(tB2, o + gv*0.02).r, texture2D(tB2, o).g, texture2D(tB2, o - gv*0.02).b) * wgt;
    }
    vec2 hv = normalize(vec2(.5) - g + 1e-5) * 0.46; float hw = pow(1.0 - length(vec2(.5) - fract(g + hv)) / 0.7071, 5.0);
    fl += texture2D(tB2, fract(g + hv)).rgb * hw * 0.8;
    col += fl * flare * vec3(1.0, 0.85, 1.1);
  }
  // light leak: two slow warm blobs drifting in from the frame edge (additive, like a film burn)
  if (leak > 0.0) {
    vec2 p = vec2((uv.x - .5) * aspect, uv.y - .5);
    vec2 c1 = vec2(sin(time*0.7 + leakSeed)*0.6*aspect - 0.2, cos(time*0.5 + leakSeed*1.7)*0.55 + 0.35);
    vec2 c2 = vec2(cos(time*0.43 + leakSeed*2.1)*0.7*aspect + 0.4, sin(time*0.61 + leakSeed)*0.6 - 0.3);
    float l1 = exp(-dot(p-c1, p-c1) * 3.2), l2 = exp(-dot(p-c2, p-c2) * 4.5);
    col += (vec3(1.0, 0.42, 0.12) * l1 + vec3(1.0, 0.75, 0.35) * l2) * leak;
  }
  col *= exposure;
  // temperature / tint in linear light
  col *= vec3(1.0 + temp*0.10, 1.0 + tint*0.05, 1.0 - temp*0.10);
  col = aces(col);
  // look: lift / gamma / gain, split toning, contrast, saturation (display-referred)
  col = pow(max(col, 0.0), vec3(1.0/2.2));
  col = gain * (col + lift * (1.0 - col));
  col = pow(max(col, 0.0), 1.0 / max(gamma, vec3(0.05)));
  float l = dot(col, vec3(.2126, .7152, .0722));
  col += shadowTint * (1.0 - smoothstep(0.0, 0.5, l)) + highTint * smoothstep(0.5, 1.0, l);
  col = (col - 0.5) * (1.0 + contrast) + 0.5;
  l = dot(col, vec3(.2126, .7152, .0722));
  col = mix(vec3(l), col, sat);
  col = max(col, vec3(fadeBlack));
  // vignette (aspect-aware)
  vec2 d = uv - .5; d.x *= aspect;
  col *= 1.0 - vignette * smoothstep(0.35, 1.05, length(d) * 1.25);
  // grain: luminance-weighted, new every frame
  float n = hash(uv * vec2(1931.0, 2741.0) + fract(time * 13.37)) - 0.5;
  col += n * grain * (0.6 + 0.4 * (1.0 - l));
  col = mix(col, flash3, flash);
  col *= fade;
  gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}`;

export class CinemaPost {
  constructor(renderer, w, h, msaa = 4) {
    this.r = renderer;
    this.w = w; this.h = h;
    const hf = { type: THREE.HalfFloatType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false };
    this.rtS = new THREE.WebGLRenderTarget(w, h, { type: THREE.HalfFloatType, samples: msaa, depthTexture: new THREE.DepthTexture(w, h, THREE.FloatType) });
    this.rtV = new THREE.WebGLRenderTarget(w, h, hf);
    this.rtA = new THREE.WebGLRenderTarget(w, h, hf);
    this.rtC = new THREE.WebGLRenderTarget(w, h, hf);
    this.rtD = new THREE.WebGLRenderTarget(w, h, hf);
    const q = (d) => [Math.max(2, Math.round(w / d)), Math.max(2, Math.round(h / d))];
    this.b4a = new THREE.WebGLRenderTarget(...q(4), hf); this.b4b = new THREE.WebGLRenderTarget(...q(4), hf);
    this.b8a = new THREE.WebGLRenderTarget(...q(8), hf); this.b8b = new THREE.WebGLRenderTarget(...q(8), hf);
    this.accum = new FSQ(mat(ACCUM, { tIn: { value: null }, w: { value: 1 } }, {
      blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, transparent: true,
    }));
    this.vel = new FSQ(mat(VEL, { tColor: { value: null }, tDepth: { value: null }, invVP: { value: new THREE.Matrix4() }, prevVP: { value: new THREE.Matrix4() }, amount: { value: 0.5 }, maxLen: { value: 0.08 } }));
    this.coc = new FSQ(mat(COC, { tColor: { value: null }, tDepth: { value: null }, focus: { value: 5 }, aper: { value: 0 }, maxCoc: { value: 18 }, near: { value: 0.1 }, far: { value: 200 } }));
    this.gather = new FSQ(mat(GATHER, { tIn: { value: null }, res: { value: new THREE.Vector2(w, h) }, maxCoc: { value: 18 } }));
    this.bright = new FSQ(mat(BRIGHT, { tIn: { value: null }, thr: { value: 0.9 }, px: { value: new THREE.Vector2(1 / w, 1 / h) } }));
    this.blur = new FSQ(mat(BLUR, { tIn: { value: null }, dir: { value: new THREE.Vector2() } }));
    this.final = new FSQ(mat(FINAL, {
      tImg: { value: null }, tB1: { value: null }, tB2: { value: null }, time: { value: 0 }, exposure: { value: 1 }, bloom: { value: 0.8 },
      flare: { value: 0 }, leak: { value: 0 }, leakSeed: { value: 0 }, ca: { value: 0.02 }, grain: { value: 0.035 }, vignette: { value: 0.35 },
      fade: { value: 1 }, flash: { value: 0 }, flash3: { value: new THREE.Vector3(1, 1, 1) }, aspect: { value: w / h },
      lift: { value: new THREE.Vector3() }, gamma: { value: new THREE.Vector3(1, 1, 1) }, gain: { value: new THREE.Vector3(1, 1, 1) },
      shadowTint: { value: new THREE.Vector3() }, highTint: { value: new THREE.Vector3() }, sat: { value: 1 }, contrast: { value: 0 },
      temp: { value: 0 }, tint: { value: 0 }, fadeBlack: { value: 0 },
    }));
  }

  // update(tt) moves everything in the scene to time tt (seconds). samples = shutter samples.
  render(scene, camera, update, t, fps, o) {
    const r = this.r;
    const n = Math.max(1, Math.round(o.samples || 1));
    const shutter = o.shutter ?? 0.5; // fraction of a frame the shutter is open (180 degrees = 0.5)
    // centre sample last, so rtS keeps its depth for the DoF pass
    const offs = [];
    for (let i = 0; i < n; i++) offs.push(n === 1 ? 0 : (i / (n - 1) - 0.5) * shutter / fps);
    offs.sort((a, b) => Math.abs(b) - Math.abs(a));
    const prevAuto = r.autoClear;
    r.setRenderTarget(this.rtA); r.setClearColor(0x000000, 0); r.clear();
    for (const dt of offs) {
      update(t + dt);
      r.autoClear = true;
      r.setRenderTarget(this.rtS); r.render(scene, camera);
      r.autoClear = false;
      this.accum.material.uniforms.tIn.value = this.rtS.texture;
      this.accum.material.uniforms.w.value = 1 / n;
      this.accum.render(r, this.rtA);
    }
    r.autoClear = prevAuto;
    let img = this.rtA;
    // camera motion blur (screen-space reprojection with last frame's camera)
    if (o.prevVP && (o.cameraBlur ?? 0) > 0) {
      const v = this.vel.material.uniforms;
      v.tColor.value = this.rtA.texture; v.tDepth.value = this.rtS.depthTexture;
      v.invVP.value.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).invert();
      v.prevVP.value.copy(o.prevVP); v.amount.value = o.cameraBlur; v.maxLen.value = o.maxBlur ?? 0.08;
      this.vel.render(r, this.rtV);
      img = this.rtV;
    }
    // depth of field
    if ((o.aperture || 0) > 0.01) {
      const u = this.coc.material.uniforms;
      u.tColor.value = img.texture; u.tDepth.value = this.rtS.depthTexture;
      u.focus.value = Math.max(0.05, o.focus || 5); u.aper.value = o.aperture * (this.h / 1080);
      u.maxCoc.value = (o.maxCoc || 16) * (this.h / 1080); u.near.value = camera.near; u.far.value = camera.far;
      this.coc.render(r, this.rtC);
      const g = this.gather.material.uniforms; g.tIn.value = this.rtC.texture; g.maxCoc.value = u.maxCoc.value;
      this.gather.render(r, this.rtD);
      img = this.rtD;
    }
    // bloom
    const b = this.bright.material.uniforms; b.tIn.value = img.texture; b.thr.value = o.bloomThreshold ?? 1.0;
    this.bright.render(r, this.b4a);
    const bl = this.blur.material.uniforms;
    const pass = (src, dst, dx, dy) => { bl.tIn.value = src.texture; bl.dir.value.set(dx, dy); this.blur.render(r, dst); };
    for (let k = 0; k < 2; k++) { pass(this.b4a, this.b4b, 1 / this.b4a.width, 0); pass(this.b4b, this.b4a, 0, 1 / this.b4a.height); }
    pass(this.b4a, this.b8a, 1 / this.b8a.width, 0); pass(this.b8a, this.b8b, 0, 1 / this.b8a.height);
    pass(this.b8b, this.b8a, 2 / this.b8a.width, 0); pass(this.b8a, this.b8b, 0, 2 / this.b8a.height);
    // final grade to the canvas
    const f = this.final.material.uniforms;
    f.tImg.value = img.texture; f.tB1.value = this.b4a.texture; f.tB2.value = this.b8b.texture; f.time.value = t;
    const L = o.look || {};
    f.exposure.value = (o.exposure ?? 1) * (L.exposure ?? 1);
    f.bloom.value = o.bloom ?? L.bloom ?? 0.8;
    f.flare.value = o.flare ?? 0; f.leak.value = o.leak ?? 0; f.leakSeed.value = o.leakSeed ?? 0;
    f.ca.value = o.ca ?? L.ca ?? 0.02; f.grain.value = o.grain ?? L.grain ?? 0.035; f.vignette.value = o.vignette ?? L.vignette ?? 0.35;
    f.fade.value = o.fade ?? 1; f.flash.value = o.flash ?? 0;
    f.lift.value.fromArray(L.lift || [0, 0, 0]); f.gamma.value.fromArray(L.gamma || [1, 1, 1]); f.gain.value.fromArray(L.gain || [1, 1, 1]);
    f.shadowTint.value.fromArray(L.shadowTint || [0, 0, 0]); f.highTint.value.fromArray(L.highTint || [0, 0, 0]);
    f.sat.value = L.sat ?? 1; f.contrast.value = L.contrast ?? 0; f.temp.value = L.temp ?? 0; f.tint.value = L.tint ?? 0; f.fadeBlack.value = L.fadeBlack ?? 0;
    this.final.render(r, null);
  }

  dispose() {
    for (const k of ["rtS", "rtA", "rtV", "rtC", "rtD", "b4a", "b4b", "b8a", "b8b"]) this[k].dispose();
  }
}
