// Motion Studio SFX: render sound effects (whoosh, hit, click, impact, riser, shatter) OFFLINE with Tone.js
// (MIT, https://github.com/Tonejs/Tone.js) inside the headless Chromium that Remotion already downloads.
// Sound effects only - never music. Deterministic: Math.random is seeded before rendering.
//
//   node sfx/render_sfx.mjs events.json out.wav
//   events.json = {"duration": 10, "sampleRate": 44100, "seed": 7, "events": [{"t": 1.2, "kind": "impact", "gain": 0.9}, ...]}
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer-core";

const here = path.dirname(fileURLToPath(import.meta.url));
const web = path.resolve(here, "..");
export const KINDS = ["whoosh", "hit", "click", "impact", "riser", "shatter"];

function findBrowser() {
  if (process.env.SFX_BROWSER && fs.existsSync(process.env.SFX_BROWSER)) return process.env.SFX_BROWSER;
  const root = path.join(web, "node_modules", ".remotion");
  const stack = [root];
  while (stack.length) {
    const d = stack.pop();
    if (!fs.existsSync(d)) continue;
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) stack.push(p);
      else if (e.name === "chrome-headless-shell" || e.name === "headless_shell") return p;
    }
  }
  throw new Error("Remotion headless browser not found: run `npx remotion browser ensure` in motionstudio/web");
}

function wav(chs, sr) {
  const n = chs[0].length, nc = chs.length, buf = Buffer.alloc(44 + n * nc * 2);
  buf.write("RIFF", 0); buf.writeUInt32LE(36 + n * nc * 2, 4); buf.write("WAVEfmt ", 8);
  buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(nc, 22); buf.writeUInt32LE(sr, 24);
  buf.writeUInt32LE(sr * nc * 2, 28); buf.writeUInt16LE(nc * 2, 32); buf.writeUInt16LE(16, 34);
  buf.write("data", 36); buf.writeUInt32LE(n * nc * 2, 40);
  let o = 44;
  for (let i = 0; i < n; i++) for (let c = 0; c < nc; c++) { buf.writeInt16LE(Math.round(Math.max(-1, Math.min(1, chs[c][i])) * 32767), o); o += 2; }
  return buf;
}

// Runs in the page. Each recipe schedules one effect at time t (seconds) with gain g.
function pageRender(spec) {
  let s = spec.seed >>> 0 || 7;
  Math.random = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
  const T = window.Tone;
  return T.Offline(() => {
    const bus = new T.Compressor({ threshold: -14, ratio: 3, attack: 0.003, release: 0.15 }).toDestination();
    const verb = new T.Reverb({ decay: 1.4, wet: 0.18 }).connect(bus);
    const noise = (type, t, dur, env, chain) => {
      const n = new T.Noise(type); const a = new T.AmplitudeEnvelope(env);
      n.chain(...chain, a, verb); n.start(t).stop(t + dur + 1); a.triggerAttackRelease(dur, t); return n;
    };
    const R = {
      whoosh(t, g) {
        const f = new T.Filter({ type: "bandpass", frequency: 300, Q: 2.5 });
        f.frequency.setValueAtTime(250, t); f.frequency.exponentialRampToValueAtTime(4200, t + 0.28); f.frequency.exponentialRampToValueAtTime(600, t + 0.5);
        const p = new T.Panner(-0.6); p.pan.linearRampToValueAtTime(0.6, t + 0.5);
        noise("pink", t, 0.32, { attack: 0.18, decay: 0.2, sustain: 0.2, release: 0.18 }, [f, p, new T.Gain(1.6 * g)]);
      },
      hit(t, g) {
        const m = new T.MembraneSynth({ pitchDecay: 0.04, octaves: 5, envelope: { attack: 0.001, decay: 0.25, sustain: 0 } }).connect(new T.Gain(0.9 * g).connect(verb));
        m.triggerAttackRelease("C2", 0.2, t);
        noise("white", t, 0.03, { attack: 0.001, decay: 0.05, sustain: 0, release: 0.02 }, [new T.Filter(2500, "highpass"), new T.Gain(0.35 * g)]);
      },
      click(t, g) {
        noise("white", t, 0.008, { attack: 0.0005, decay: 0.012, sustain: 0, release: 0.005 }, [new T.Filter(3000, "highpass"), new T.Gain(0.7 * g)]);
      },
      impact(t, g) {
        const m = new T.MembraneSynth({ pitchDecay: 0.12, octaves: 7, envelope: { attack: 0.001, decay: 0.9, sustain: 0, release: 0.4 } }).connect(new T.Gain(1.1 * g).connect(verb));
        m.triggerAttackRelease("A0", 0.6, t);
        noise("brown", t, 0.25, { attack: 0.002, decay: 0.5, sustain: 0, release: 0.3 }, [new T.Filter(900, "lowpass"), new T.Gain(1.2 * g)]);
        noise("white", t, 0.05, { attack: 0.001, decay: 0.08, sustain: 0, release: 0.05 }, [new T.Filter(1800, "highpass"), new T.Gain(0.4 * g)]);
      },
      riser(t, g, dur = 1.6) {
        const f = new T.Filter({ type: "highpass", frequency: 200 }); f.frequency.setValueAtTime(200, t); f.frequency.exponentialRampToValueAtTime(6000, t + dur);
        noise("white", t, dur, { attack: dur * 0.9, decay: 0.05, sustain: 1, release: 0.06 }, [f, new T.Gain(0.55 * g)]);
        const o = new T.Oscillator(110, "sawtooth"); const lp = new T.Filter(1200, "lowpass"); const a = new T.AmplitudeEnvelope({ attack: dur * 0.9, decay: 0.05, sustain: 1, release: 0.06 });
        o.frequency.setValueAtTime(110, t); o.frequency.exponentialRampToValueAtTime(880, t + dur);
        o.chain(lp, a, new T.Gain(0.12 * g), verb); o.start(t).stop(t + dur + 0.5); a.triggerAttackRelease(dur, t);
      },
      shatter(t, g) {
        R.impact(t, g * 0.7);
        for (let i = 0; i < 9; i++) {
          const tt = t + 0.01 + Math.random() * 0.35, fr = 2500 + Math.random() * 5000;
          const m = new T.MetalSynth({ envelope: { attack: 0.001, decay: 0.08 + Math.random() * 0.15, release: 0.05 }, harmonicity: 3.1 + Math.random() * 3, modulationIndex: 18, resonance: fr, octaves: 1.2 });
          m.chain(new T.Gain(0.05 * g), verb); m.triggerAttackRelease(fr / 8, 0.05, tt);
        }
        noise("white", t, 0.4, { attack: 0.002, decay: 0.45, sustain: 0, release: 0.2 }, [new T.Filter(4000, "highpass"), new T.Gain(0.45 * g)]);
      },
    };
    for (const e of spec.events) (R[e.kind] || R.hit)(Math.max(0, e.t), e.gain ?? 0.8, e.dur);
  }, spec.duration, 2, spec.sampleRate).then((b) => [0, 1].map((c) => Array.from(b.getChannelData(c))));
}

export async function renderSfx(spec, out) {
  spec = { duration: 10, sampleRate: 44100, seed: 7, events: [], ...spec };
  const browser = await puppeteer.launch({ executablePath: findBrowser(), headless: true, args: ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"] });
  try {
    const page = await browser.newPage();
    await page.setContent("<html><body></body></html>");
    await page.addScriptTag({ path: path.join(web, "node_modules", "tone", "build", "Tone.js") });
    const chs = await page.evaluate(pageRender, spec);
    // peak-normalise to -3 dBFS so it sits under the music bed when mixed
    let peak = 1e-6; for (const c of chs) for (const x of c) peak = Math.max(peak, Math.abs(x));
    const k = 0.708 / peak; const f32 = chs.map((c) => Float32Array.from(c, (x) => x * k));
    fs.writeFileSync(out, wav(f32, spec.sampleRate));
    return { out, peak, events: spec.events.length };
  } finally { await browser.close(); }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [, , inp, out] = process.argv;
  const spec = JSON.parse(fs.readFileSync(inp, "utf8"));
  renderSfx(spec, out || "sfx.wav").then((r) => console.log(JSON.stringify(r))).catch((e) => { console.error(e); process.exit(1); });
}
