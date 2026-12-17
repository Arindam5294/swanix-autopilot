// Seeded RNG (mulberry32) + a scoped Math.random override so third-party code (three.quarks) is deterministic.
export const mulberry = (seed) => {
  let a = (seed >>> 0) || 1;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};

export function withRandom(rand, fn) {
  const orig = Math.random;
  Math.random = rand;
  try { return fn(); } finally { Math.random = orig; }
}
