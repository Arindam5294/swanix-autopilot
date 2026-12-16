// Palettes shared with studio/motion.py so Motion Studio looks like the rest of Swanix.
export const THEMES = {
  violet: { bg: "#090814", bg2: "#140c2a", g1: "#8b5cf6", g2: "#3cf2a6", acc: "#3cf2a6", acc2: "#966eff" },
  ocean: { bg: "#040c1a", bg2: "#061e34", g1: "#1e90ff", g2: "#00d4c8", acc: "#00e5ff", acc2: "#ffc400" },
  ember: { bg: "#120706", bg2: "#2c0e0a", g1: "#ff5e3a", g2: "#ffb032", acc: "#ffcc40", acc2: "#ff6848" },
  forest: { bg: "#040f0b", bg2: "#082418", g1: "#22c55e", g2: "#a3e635", acc: "#bef264", acc2: "#22d378" },
  rose: { bg: "#100610", bg2: "#280a26", g1: "#ec4899", g2: "#8b5cf6", acc: "#ffd60a", acc2: "#f472b6" },
};
export const theme = (name) => THEMES[name] || THEMES.violet;
