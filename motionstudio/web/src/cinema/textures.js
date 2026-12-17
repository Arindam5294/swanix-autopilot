// Procedural canvas textures (drawn in code: no photos, no AI imagery). Cached per key.
import * as THREE from "three";
import { rng } from "./mathx";

const CACHE = new Map();
const FONT = '"Inter", "Helvetica Neue", "DejaVu Sans", Arial, sans-serif';

function canvasTex(key, w, h, draw, o = {}) {
  if (CACHE.has(key)) return CACHE.get(key);
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const g = c.getContext("2d");
  draw(g, w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = o.linear ? THREE.NoColorSpace : THREE.SRGBColorSpace;
  t.anisotropy = 4;
  if (o.repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...o.repeat); }
  CACHE.set(key, t);
  return t;
}

const shade = (hex, k) => {
  const c = new THREE.Color(hex);
  const hsl = {}; c.getHSL(hsl);
  c.setHSL(hsl.h, hsl.s, Math.max(0, Math.min(1, hsl.l * k)));
  return "#" + c.getHexString();
};

function fibre(g, w, h, seed, a = 0.06) {
  const r = rng(seed);
  for (let i = 0; i < (w * h) / 60; i++) {
    g.fillStyle = r() > 0.5 ? `rgba(255,255,255,${a * r()})` : `rgba(0,0,0,${a * r()})`;
    g.fillRect(r() * w, r() * h, 1 + r() * 2, 1);
  }
}

// printed cardstock: base ink, one quiet fibre, an optional motif, dark cut edge + pale lit lip
export function paperTexture(color, o = {}) {
  return canvasTex(`paper${color}${o.edge}${o.pattern}${o.seed}`, 256, 256, (g, w, h) => {
    g.fillStyle = color; g.fillRect(0, 0, w, h);
    const r = rng(o.seed || 3);
    if (o.pattern === "stripe") { g.fillStyle = shade(color, 1.25); for (let y = 30; y < h; y += 64) g.fillRect(0, y, w, 20); }
    if (o.pattern === "dots") { g.fillStyle = shade(color, 1.3); for (let i = 0; i < 18; i++) { g.beginPath(); g.arc(r() * w, r() * h, 10 + r() * 6, 0, 7); g.fill(); } }
    if (o.pattern === "hair") { g.strokeStyle = shade(color, 1.5); g.lineWidth = 6; for (let x = 10; x < w; x += 26) { g.beginPath(); g.moveTo(x, h); g.quadraticCurveTo(x + 14, h * 0.4, x + 4, 0); g.stroke(); } }
    if (o.pattern === "windows") { for (let y = 20; y < h - 30; y += 52) for (let x = 18; x < w - 30; x += 56) { g.fillStyle = r() > 0.45 ? "#ffd37a" : shade(color, 0.6); g.fillRect(x, y, 30, 34); } }
    fibre(g, w, h, (o.seed || 1) + 9, 0.09);
    if (o.edge) {
      g.strokeStyle = "rgba(60,40,28,0.95)"; g.lineWidth = 7; g.strokeRect(3, 3, w - 6, h - 6);
      g.strokeStyle = "rgba(255,250,235,0.55)"; g.lineWidth = 3; g.beginPath(); g.moveTo(9, h - 9); g.lineTo(9, 9); g.lineTo(w - 9, 9); g.stroke();
    }
  });
}

export function woodFloor() {
  return canvasTex("wood", 512, 512, (g, w, h) => {
    const r = rng(11);
    const ph = 64;
    for (let y = 0; y < h; y += ph) {
      let x = -r() * 200;
      while (x < w) {
        const len = 180 + r() * 220, base = 0.82 + r() * 0.3;
        const col = new THREE.Color().setRGB(0.48 * base, 0.3 * base, 0.18 * base, THREE.SRGBColorSpace);
        g.fillStyle = "#" + col.getHexString(); g.fillRect(x, y, len, ph);
        g.strokeStyle = "rgba(40,22,12,0.35)";
        for (let k = 0; k < 6; k++) { g.lineWidth = 1 + r(); g.beginPath(); const yy = y + 6 + r() * (ph - 12); g.moveTo(x, yy); g.bezierCurveTo(x + len * 0.3, yy + (r() - 0.5) * 10, x + len * 0.6, yy + (r() - 0.5) * 10, x + len, yy); g.stroke(); }
        g.fillStyle = "rgba(20,10,5,0.6)"; g.fillRect(x, y, 2, ph);
        x += len;
      }
      g.fillStyle = "rgba(20,10,5,0.65)"; g.fillRect(0, y, w, 2);
    }
  }, { repeat: [3, 3] });
}

export function asphalt() {
  return canvasTex("asphalt", 512, 512, (g, w, h) => {
    g.fillStyle = "#23252b"; g.fillRect(0, 0, w, h);
    fibre(g, w, h, 5, 0.25);
    const r = rng(8);
    g.strokeStyle = "rgba(10,10,12,0.5)"; g.lineWidth = 1.5;
    for (let i = 0; i < 8; i++) { g.beginPath(); let x = r() * w, y = r() * h; g.moveTo(x, y); for (let k = 0; k < 6; k++) { x += (r() - 0.5) * 60; y += (r() - 0.5) * 60; g.lineTo(x, y); } g.stroke(); }
  }, { repeat: [2, 16] });
}

export function tiles(color = "#6b7280") {
  return canvasTex("tiles" + color, 256, 256, (g, w, h) => {
    g.fillStyle = color; g.fillRect(0, 0, w, h);
    fibre(g, w, h, 3, 0.15);
    g.strokeStyle = "rgba(0,0,0,0.35)"; g.lineWidth = 3;
    for (let i = 0; i <= 4; i++) { g.beginPath(); g.moveTo(i * 64, 0); g.lineTo(i * 64, h); g.stroke(); g.beginPath(); g.moveTo(0, i * 64); g.lineTo(w, i * 64); g.stroke(); }
  }, { repeat: [3, 24] });
}

export function wallpaper(base = "#2f3b52", accent = "#3a4864") {
  return canvasTex("wall" + base, 256, 256, (g, w, h) => {
    g.fillStyle = base; g.fillRect(0, 0, w, h);
    g.fillStyle = accent; for (let x = 0; x < w; x += 32) g.fillRect(x, 0, 12, h);
    fibre(g, w, h, 21, 0.05);
  }, { repeat: [4, 2] });
}

// text card (poster, book cover, sign). lines: [{t, size, color, weight}]
export function textCard(key, w, h, bg, lines, o = {}) {
  return canvasTex("txt" + key, w, h, (g) => {
    if (bg) { g.fillStyle = bg; g.fillRect(0, 0, w, h); }
    if (o.border) { g.strokeStyle = o.border; g.lineWidth = Math.max(4, w / 60); g.strokeRect(g.lineWidth, g.lineWidth, w - 2 * g.lineWidth, h - 2 * g.lineWidth); }
    let y = o.top ?? h * 0.18;
    g.textAlign = "center"; g.textBaseline = "top";
    for (const L of lines) {
      g.font = `${L.weight || 800} ${L.size}px ${FONT}`;
      g.fillStyle = L.color || "#fff";
      if (L.glow) { g.shadowColor = L.color; g.shadowBlur = L.size * 0.4; }
      g.fillText(L.t, w / 2, y);
      g.shadowBlur = 0;
      y += L.size * (L.gap || 1.25);
    }
    if (o.noise) fibre(g, w, h, 4, o.noise);
  });
}

// open notebook / textbook pages with ruled lines and scribbled "notes"
export function pages(seed = 1) {
  return canvasTex("pages" + seed, 512, 256, (g, w, h) => {
    g.fillStyle = "#fbf6ea"; g.fillRect(0, 0, w, h);
    g.strokeStyle = "rgba(80,120,200,0.35)"; g.lineWidth = 1.5;
    for (let y = 30; y < h; y += 16) { g.beginPath(); g.moveTo(10, y); g.lineTo(w - 10, y); g.stroke(); }
    const r = rng(seed);
    g.strokeStyle = "rgba(30,30,60,0.75)"; g.lineWidth = 1.6;
    for (let y = 26; y < h - 10; y += 16) {
      let x = 24 + (y > 120 && y < 140 ? 40 : 0);
      const end = w / 2 - 20 - r() * 70;
      g.beginPath(); g.moveTo(x, y);
      while (x < end) { x += 3 + r() * 5; g.lineTo(x, y - r() * 6); }
      g.stroke();
      if (y > 60) { let x2 = w / 2 + 24; const e2 = w - 30 - r() * 90; g.beginPath(); g.moveTo(x2, y); while (x2 < e2) { x2 += 3 + r() * 5; g.lineTo(x2, y - r() * 6); } g.stroke(); }
    }
    g.fillStyle = "rgba(0,0,0,0.12)"; g.fillRect(w / 2 - 3, 0, 6, h);
    g.strokeStyle = "rgba(220,60,60,0.8)"; g.lineWidth = 2.5; g.beginPath(); g.ellipse(w * 0.72, h * 0.55, 46, 18, -0.1, 0, 7); g.stroke();
  });
}

// soft radial gradient sprite (glows, light pools, beam ends)
export function glowSprite() {
  return canvasTex("glow", 128, 128, (g, w, h) => {
    const gr = g.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, w / 2);
    gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(0.25, "rgba(255,255,255,0.45)"); gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr; g.fillRect(0, 0, w, h);
  });
}
