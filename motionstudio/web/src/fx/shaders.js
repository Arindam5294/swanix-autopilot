// Procedural shader backgrounds (selectable presets). Original GLSL written for Motion Studio.
// LYGIA was evaluated and NOT used: it is dual-licensed Prosperity (non-commercial; commercial use limited
// to a 30-day trial) / Patron, which is not compatible with free commercial use of this repo.
//
// Presets: aurora (fbm noise flow), gradient (animated mesh gradient), glitch (gradient + block shift,
// RGB split, scanlines), plasma (layered sine plasma), grid (synthwave horizon grid).
// The mesh draws straight to clip space behind everything, so it works in any three.js scene.
import * as THREE from "three";

const VS = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.99999, 1.0); }`;

const COMMON = `
varying vec2 vUv; uniform float uTime, uSeed, uAmount; uniform vec2 uRes; uniform vec3 uA, uB, uC;
float hash(vec2 p){ p = fract(p*vec2(123.34, 456.21) + uSeed); p += dot(p, p+45.32); return fract(p.x*p.y); }
float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); vec2 u = f*f*(3.0-2.0*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), u.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), u.x), u.y); }
float fbm(vec2 p){ float v = 0.0, a = 0.5; mat2 r = mat2(0.8, 0.6, -0.6, 0.8);
  for (int i = 0; i < 5; i++){ v += a*vnoise(p); p = r*p*2.03 + 7.1; a *= 0.5; } return v; }
vec3 pal(float t){ return t < 0.5 ? mix(uA, uB, smoothstep(0.0, 0.5, t)) : mix(uB, uC, smoothstep(0.5, 1.0, t)); }
vec2 aspectUv(){ vec2 p = vUv - 0.5; p.x *= uRes.x / uRes.y; return p; }
float dither(){ return (hash(gl_FragCoord.xy) - 0.5) / 255.0; }
`;

const FRAG = {
  aurora: `void main(){ vec2 p = aspectUv()*2.2; float t = uTime*0.12;
    vec2 q = vec2(fbm(p + t), fbm(p + vec2(5.2, 1.3) - t));
    float n = fbm(p + 2.5*q + vec2(t*0.7, -t*0.4));
    vec3 c = pal(clamp(n*1.25 - 0.1, 0.0, 1.0));
    c *= 0.55 + 0.6*smoothstep(0.2, 0.9, n);
    c *= 1.0 - 0.55*length(vUv - 0.5);
    gl_FragColor = vec4(c*uAmount + dither(), 1.0); }`,
  gradient: `void main(){ vec2 p = vUv; float t = uTime*0.25;
    vec2 c1 = vec2(0.3 + 0.2*sin(t*1.1), 0.25 + 0.15*cos(t*0.9));
    vec2 c2 = vec2(0.75 + 0.15*cos(t*0.7), 0.7 + 0.2*sin(t*1.3));
    vec2 c3 = vec2(0.2 + 0.2*cos(t*0.5), 0.85 + 0.1*sin(t));
    float w1 = 1.0/(0.02 + dot(p-c1, p-c1)), w2 = 1.0/(0.02 + dot(p-c2, p-c2)), w3 = 1.0/(0.02 + dot(p-c3, p-c3));
    vec3 c = (uA*w1 + uB*w2 + uC*w3) / (w1 + w2 + w3);
    c += 0.04*(fbm(p*3.0 + t) - 0.5);
    gl_FragColor = vec4(c*uAmount + dither(), 1.0); }`,
  glitch: `vec3 base(vec2 p){ float t = uTime*0.3; float g = p.y + 0.15*sin(p.x*3.0 + t);
    vec3 c = pal(fract(g*0.8 + t*0.1));
    float lines = smoothstep(0.48, 0.5, abs(fract(p.y*24.0 + t) - 0.5));
    return c*(0.85 + 0.15*lines); }
  void main(){ vec2 p = vUv; float t = floor(uTime*12.0);
    float burst = step(0.72, hash(vec2(t, 3.1)));
    float row = floor(p.y*28.0);
    float shift = (hash(vec2(row, t)) - 0.5) * 0.18 * burst * step(0.55, hash(vec2(row*1.7, t+1.0)));
    vec2 q = vec2(p.x + shift, p.y);
    float split = 0.004 + 0.02*burst;
    vec3 c = vec3(base(q + vec2(split, 0.0)).r, base(q).g, base(q - vec2(split, 0.0)).b);
    c *= 0.9 + 0.1*sin(gl_FragCoord.y*1.6);
    c += burst*0.08*step(0.97, hash(vec2(floor(p.y*90.0), t)));
    gl_FragColor = vec4(c*uAmount + dither(), 1.0); }`,
  plasma: `void main(){ vec2 p = aspectUv()*3.0; float t = uTime*0.6;
    float v = sin(p.x + t) + sin((p.y + t)*0.7) + sin((p.x + p.y + t)*0.5) + sin(length(p + vec2(sin(t*0.3), cos(t*0.4)))*2.0);
    vec3 c = pal(0.5 + 0.5*sin(v*1.2)); c *= 0.75 + 0.25*sin(v*3.0);
    gl_FragColor = vec4(c*uAmount + dither(), 1.0); }`,
  grid: `void main(){ vec2 p = vUv; float t = uTime;
    float hz = 0.42; vec3 sky = mix(uB, uA, smoothstep(hz, 1.0, p.y));
    float sun = smoothstep(0.16, 0.155, length((p - vec2(0.5, hz + 0.13))*vec2(uRes.x/uRes.y, 1.0)));
    sun *= step(0.0, sin((p.y - hz)*160.0 - 0.5) + (p.y - hz)*30.0 - 1.2);
    vec3 c = sky + uC*sun;
    if (p.y < hz){ float d = hz - p.y; float z = 0.25/d; float x = (p.x - 0.5)*z*2.0;
      float gx = smoothstep(0.06, 0.0, abs(fract(x) - 0.5) - 0.44), gz = smoothstep(0.06, 0.0, abs(fract(z + t*0.8) - 0.5) - 0.44);
      c = mix(uA*0.15, uC, max(gx, gz)*smoothstep(0.0, 0.25, d)) + uB*0.25*smoothstep(0.1, 0.0, d); }
    gl_FragColor = vec4(c*uAmount + dither(), 1.0); }`,
};
export const SHADERS = Object.keys(FRAG);

const DEFAULT_COLORS = {
  aurora: ["#050816", "#1fb6ff", "#b4ff6b"], gradient: ["#ff5e62", "#7f5af0", "#2cb1bc"], glitch: ["#0b0b14", "#ff2bd6", "#00f0ff"],
  plasma: ["#14002a", "#ff6a00", "#ffe259"], grid: ["#1a0033", "#ff2a6d", "#ffd319"],
};

export function shaderBackground(spec = {}) {
  const name = FRAG[spec.shader] ? spec.shader : "aurora";
  const cols = (spec.colors || DEFAULT_COLORS[name]).map((c) => new THREE.Color(c));
  const uniforms = { uTime: { value: 0 }, uSeed: { value: (spec.seed ?? 3) * 0.137 }, uAmount: { value: spec.intensity ?? 1 },
    uRes: { value: new THREE.Vector2(1080, 1920) }, uA: { value: cols[0] }, uB: { value: cols[1] }, uC: { value: cols[2] || cols[1] } };
  const material = new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: COMMON + FRAG[name], uniforms, depthTest: false, depthWrite: false });
  const geo = new THREE.PlaneGeometry(2, 2);
  const mesh = new THREE.Mesh(geo, material);
  mesh.frustumCulled = false; mesh.renderOrder = -1000;
  const speed = spec.speed ?? 1;
  return { mesh, name, update(t, w, h) { uniforms.uTime.value = t * speed; if (w) uniforms.uRes.value.set(w, h); }, dispose() { geo.dispose(); material.dispose(); } };
}
