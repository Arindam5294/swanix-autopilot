// Named film looks for the grade stage (lift/gamma/gain + split tone + saturation/contrast + temperature,
// bloom, grain, vignette, chromatic aberration). Original values written for Motion Cinema; the idea of
// shipping a menu of named, code-only film styles comes from Lemo-Opuscar (code MIT; its style docs are
// CC BY-NC 4.0 and are NOT copied here). Mirrored in motionstudio/cinema/design.py (LOOKS).
export const LOOKS = {
  // clean, neutral, Apple-keynote-like
  clean: { lift: [0, 0, 0], gamma: [1, 1, 1], gain: [1, 1, 1], sat: 1.05, contrast: 0.06, grain: 0.02, vignette: 0.22, bloom: 0.55, ca: 0.01 },
  // blockbuster teal shadows / orange skin
  "teal-orange": { lift: [-0.01, 0.01, 0.03], gamma: [1.02, 1, 0.97], gain: [1.05, 1, 0.93], shadowTint: [-0.02, 0.015, 0.045], highTint: [0.04, 0.015, -0.03], sat: 1.12, contrast: 0.14, grain: 0.03, vignette: 0.35, bloom: 0.8, ca: 0.02 },
  // night club / party neon: deep blacks, magenta-cyan, strong glow
  "neon-night": { lift: [0.0, -0.01, 0.02], gamma: [1, 0.97, 1.04], gain: [1.06, 0.98, 1.08], shadowTint: [0.015, -0.01, 0.05], highTint: [0.03, 0, 0.02], sat: 1.25, contrast: 0.18, grain: 0.035, vignette: 0.42, bloom: 1.25, ca: 0.035, exposure: 1.05 },
  // warm tungsten interior, gentle film
  "warm-tungsten": { lift: [0.02, 0.01, 0.0], gamma: [1.03, 1, 0.95], gain: [1.07, 1.0, 0.88], shadowTint: [0.01, 0.0, 0.025], highTint: [0.04, 0.02, -0.02], sat: 1.05, contrast: 0.1, grain: 0.04, vignette: 0.45, bloom: 0.75, ca: 0.02, temp: 0.3 },
  // printed-film pastel (soft, lifted blacks), good for cartoon + papercraft
  "pastel-print": { lift: [0.04, 0.035, 0.045], gamma: [1.05, 1.03, 1.0], gain: [1.0, 0.99, 0.96], highTint: [0.02, 0.01, 0.0], sat: 0.92, contrast: -0.02, grain: 0.03, vignette: 0.25, bloom: 0.5, ca: 0.008, fadeBlack: 0.035 },
  // bleach bypass: desaturated, crunchy contrast
  "bleach-bypass": { lift: [0, 0, 0.005], gamma: [0.98, 0.98, 0.98], gain: [1.04, 1.04, 1.04], sat: 0.62, contrast: 0.28, grain: 0.05, vignette: 0.45, bloom: 0.45, ca: 0.02 },
  // 70s Kodak-style warm stock with green-ish shadows
  "kodak-70s": { lift: [0.03, 0.035, 0.0], gamma: [1.02, 1.02, 0.94], gain: [1.06, 0.98, 0.84], shadowTint: [0.0, 0.02, 0.0], highTint: [0.05, 0.02, -0.03], sat: 0.95, contrast: 0.06, grain: 0.06, vignette: 0.5, bloom: 0.6, ca: 0.025, fadeBlack: 0.03, temp: 0.25 },
  // cold moonlit blue
  "moonlight": { lift: [0.0, 0.01, 0.035], gamma: [0.97, 1.0, 1.05], gain: [0.93, 1.0, 1.1], shadowTint: [-0.01, 0.0, 0.04], sat: 0.9, contrast: 0.12, grain: 0.04, vignette: 0.45, bloom: 0.9, ca: 0.02, temp: -0.3 },
  // high-contrast black & white noir
  noir: { lift: [0, 0, 0], gamma: [0.95, 0.95, 0.95], gain: [1.1, 1.1, 1.1], sat: 0.0, contrast: 0.32, grain: 0.07, vignette: 0.6, bloom: 0.5, ca: 0.0 },
  // saturated Saturday-morning cartoon
  "toon-pop": { lift: [0.01, 0.01, 0.02], gamma: [1.02, 1.02, 1.0], gain: [1.04, 1.03, 1.0], sat: 1.3, contrast: 0.1, grain: 0.015, vignette: 0.2, bloom: 0.6, ca: 0.008 },
};

export const look = (name) => LOOKS[name] || LOOKS["teal-orange"];
