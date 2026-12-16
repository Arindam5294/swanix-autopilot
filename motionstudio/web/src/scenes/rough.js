// rough.js (hand-drawn) shapes as SVG path data, plus a draw-on helper (stroke-dashoffset).
import rough from "roughjs/bin/rough";
const gen = rough.generator();
export const roughPaths = (drawable) => gen.toPaths(drawable);
export const rect = (x, y, w, h, o = {}) => roughPaths(gen.rectangle(x, y, w, h, { roughness: 1.6, bowing: 1.2, seed: 7, ...o }));
export const ellipse = (x, y, w, h, o = {}) => roughPaths(gen.ellipse(x, y, w, h, { roughness: 1.4, seed: 3, ...o }));
export const line = (x1, y1, x2, y2, o = {}) => roughPaths(gen.line(x1, y1, x2, y2, { roughness: 1.3, seed: 5, ...o }));
export const Paths = ({ paths, progress = 1, len = 4000 }) => paths.map((p, i) => (
  <path key={i} d={p.d} stroke={p.stroke} strokeWidth={p.strokeWidth} fill={p.fill || "none"}
    strokeDasharray={len} strokeDashoffset={len * (1 - Math.max(0, Math.min(1, progress)))} strokeLinecap="round" />
));
