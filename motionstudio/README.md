<div align="center">

<img src="assets/banner.svg" alt="SWANIX MOTION STUDIOS" width="100%"/>

# 🎬 Swanix Motion Studios

### Every Motion Studio tool. One workflow. One prompt in, a finished film in your Telegram.

[![Run Swanix Motion Studios](https://img.shields.io/badge/▶_Run-Swanix_Motion_Studios-8b5cf6?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/Arindam5294/swanix-autopilot/actions/workflows/swanix-motion-studios.yml)
[![Workflow](https://github.com/Arindam5294/swanix-autopilot/actions/workflows/swanix-motion-studios.yml/badge.svg)](https://github.com/Arindam5294/swanix-autopilot/actions/workflows/swanix-motion-studios.yml)
![Tools](https://img.shields.io/badge/tools-7-ff5e3a?style=for-the-badge)
![Engines](https://img.shields.io/badge/engines-9-1e90ff?style=for-the-badge)
![Cost](https://img.shields.io/badge/cost-%240-3cf2a6?style=for-the-badge)
![Delivery](https://img.shields.io/badge/delivery-Telegram-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)

<img src="assets/readme/hero.gif" alt="Hero shot rendered from a JSON brief" width="300"/>

</div>

## ✨ What's new

Seven separate Motion workflows are now **one master tool, Swanix Motion Studios**:

- **One workflow** (`swanix-motion-studios.yml`) replaces `motion-studio`, `motion-cinema`, `motion-fx`, `motion-human`, `motion-human-director`, `motion-human-spec` and `motion-human-inspect`.
- **`tool: auto`** reads your prompt and picks the right tool: explainers go to Studio, skits and memes to Cinema, shatter / fire / lightning to FX, realistic people to Human Director, JSON briefs to the tool that reads them.
- **One set of inputs** for everything (prompt, engine, style, aspect, duration, quality, voice, music, extra). The router translates them into each tool's own options.
- **Every finished file goes to Telegram**: the film, contact sheets, stills, shot lists. Over 50 MB you get the download link instead. A run that fails sends you its log link.
- **Mix and match**: any engine with any voice, any look, any music, any aspect. Human Director can stop at the script for review or go straight to the multi-shot film.

## 🧰 The tools

| Tool | Makes | Best for | Picks from your prompt when it says… |
|---|---|---|---|
| 🎞️ **studio** | voiced, captioned MP4 | explainers, facts, maths, space, footage stories | how, why, explain, facts, top 10 |
| 🎭 **cinema** | character film with cinematography | skits, memes, relatable reels, Hinglish stories | story, skit, meme, bhai, dost, party |
| 💥 **fx** | physics + particles + film post | hero shots, glass shatter, lightning, fire, smoke | shatter, explosion, lightning, fire, slow motion |
| 🧍 **human** | one realistic Blender human shot | a single shot from a human JSON brief | a JSON brief with `human` / `mocap` |
| 🎬 **human-director** | script → multi-shot human film | real-looking people acting out a story | ladka, ladki, walks, street, realistic |
| 📜 **human-spec** | multi-shot film from a spec.json | rendering a reviewed Director script | a JSON spec with `characters` + `scenes` |
| 🔍 **human-inspect** | QA stills, sheets, measurements | checking hands, faces, cameras before a long render | (pick it yourself) |

### Engines inside the tools

| Engine | Tool | Best for |
|---|---|---|
| `remotion` | studio | punchy explainers and shorts (default, universal fallback) |
| `threejs` | studio | space, science, products |
| `manim` | studio | maths, diagrams, proofs |
| `motion-canvas` | studio | crisp vector motion |
| `hyperframes` | studio | HTML/CSS motion graphics |
| `montage` | studio | stock footage / Commons photo stories |
| `veo` | studio | photoreal AI clips (paid Gemini tier) |
| `fx` | fx | Remotion + three.js physics, particles, shaders |
| `blender` | fx | Blender 4.3 Cycles hero shots (slow, opt-in) |

## 🚀 How to run (phone works)

1. **Actions → Swanix Motion Studios → Run workflow**.
2. Type your **prompt** (or paste a JSON brief / repo path). Leave **tool = auto**, or pick one.
3. Tap **Run workflow**. Telegram tells you it started, then sends the finished film.

| Input | What it does |
|---|---|
| `tool` | auto · studio · cinema · fx · human · human-director · human-spec · human-inspect |
| `prompt` | the idea, a script, or a JSON brief / repo path |
| `engine` | studio: auto, remotion, manim, motion-canvas, threejs, hyperframes, montage, veo · fx: fx, blender |
| `style` | cinema characters: blocky, cartoon, papercraft |
| `aspect` | 9:16, 16:9, 1:1 |
| `duration` | target seconds (0 = follow the script) |
| `quality` | auto, draft, standard, high (fx hero / human final), gpu (self-hosted GPU runner) |
| `voice` | auto, kokoro, edge-tts, chatterbox, none |
| `music` | auto, none, a catalog key, or a URL |
| `extra` | advanced JSON, e.g. `{"captions": false, "look": "noir", "sfx": "on", "render": false, "jobs": [...]}` |

<details>
<summary><b>Examples</b></summary>

| Prompt | Goes to |
|---|---|
| `How black holes bend time, in 30 seconds` | studio |
| `In this town, everybody is partying... except me. Kyunki mera GATE hai bhai.` | cinema |
| `Glass shatters in slow motion with lightning` | fx (the free LLM chain writes the FX brief) |
| `Ek ladka red jacket mein gali mein chalta hai, phir dost ko wave karta hai` | human-director |
| `motionstudio/examples/human_walk.json` | human |
| `motionstudio/examples/human_demo_spec.json` | human-spec |

</details>

### Run it locally

```bash
python motionstudio/swanix_studios.py list                                  # every tool and its options
python motionstudio/swanix_studios.py route --prompt "Glass shatters"       # which tool + settings it would use
python motionstudio/swanix_studios.py run --tool studio --prompt "How black holes bend time"
```

## 🗺️ How it fits together

```mermaid
flowchart LR
    P([📝 Prompt / JSON]) --> R{🧭 route<br/>tool = auto?}
    R -->|explainer| S[🎞️ Studio<br/>7 engines]
    R -->|story / meme| C[🎭 Cinema]
    R -->|vfx| F[💥 FX<br/>fx / blender]
    R -->|human brief| H[🧍 Human]
    R -->|human story| D[🎬 Human Director] --> HS[📜 Human Spec]
    R -->|spec.json| HS
    R -->|QA| I[🔍 Human Inspect]
    S & C & F & H & HS & I & D --> T([📲 Telegram + 📦 Artifact])
```

## ✨ The effects

| | Effect | Brief |
|:-:|---|---|
| <img src="assets/readme/fx-shake.gif" width="150"/> | **Camera shake** | `"shake": {"style": "run", "amount": 0.7}` |
| <img src="assets/readme/fx-afterimage.gif" width="150"/> | **Afterimage trail** | `"fx": {"afterimage": {"every": 2, "count": 7, "color": "#22e6ff"}}` |
| <img src="assets/readme/fx-lightning.gif" width="150"/> | **Lightning** | `"fx": {"lightning": {"strikes": [0.7, 2.35, 4.1], "arcs": true}}` |
| <img src="assets/readme/fx-shatter.gif" width="150"/> | **Glass shatter** | `"physics": [{"type": "shatter", "at": 2.35, "pieces": 56}]` |
| <img src="assets/readme/fx-character.gif" width="150"/> | **Character** | `"character": {"body": "male", "style": "neon", "action": "run"}` |
| <img src="assets/readme/fx-smoke-fire.gif" width="150"/> | **Fire, smoke, sparks** | `"particles": [{"preset": "fire"}, {"preset": "smoke"}]` |
| <img src="assets/readme/fx-post.gif" width="150"/> | **Film post** | `"post": {"bloom": 1.0, "dof": {"focus": 8}, "vignette": 0.5}` |

## 🔐 Secrets

`TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` (delivery), `GEMINI_API_KEY` / `GROQ_API_KEY` / `OPENROUTER_API_KEY` (free LLM chain, optional: a built-in fallback always works), `PEXELS_API_KEY` / `PIXABAY_API_KEY` (montage, optional), `COMFYUI_URL` (GPU hooks, optional).

---

# 📚 Reference (tool internals)

## 🎞️ Pipeline

<img src="assets/pipeline.svg" alt="Animated pipeline: prompt → storyboard → voice → render → captions → mix → deliver" width="100%"/>

```mermaid
flowchart LR
    P([📝 Prompt]) --> SB[🧠 Storyboard JSON<br/>Gemini → Groq → OpenRouter → demo]
    SB --> EX[(✏️ storyboard.excalidraw)]
    SB --> VO[🎙️ Voice per scene<br/>Kokoro → edge-tts]
    VO --> AE[✂️ auto-editor trim<br/>scene length = voice length]
    AE --> R{🎬 Engine}
    R -->|remotion| RM[Remotion + GSAP + anime.js<br/>pixi.js + rough.js]
    R -->|threejs| TJ[@remotion/three + R3F]
    R -->|manim| MN[Manim CE]
    R -->|motion-canvas| MC[Motion Canvas API via Revideo]
    R -->|hyperframes| HF[HyperFrames HTML → MP4]
    R -->|montage| MO[Stock clips / Commons photos]
    R -->|veo| VE[Gemini Omni / Veo + Nano Banana]
    MN & MC & HF & MO & VE -. any failure .-> RM
    RM & TJ & MN & MC & HF & MO & VE --> CAP[💬 Captions<br/>WhisperX → faster-whisper → whisper]
    CAP --> MIX[🎚️ ffmpeg mix<br/>music bed + sidechain ducking]
    MIX --> OUT([📦 MP4 → Artifact · Telegram · Release])
```

<img src="assets/divider.svg" width="100%" alt=""/>

## 🎬 Engines

| Engine | Best for | Built with | Free runner | Notes |
|---|---|---|:-:|---|
| `remotion` | punchy explainers, shorts | Remotion 4 · GSAP · anime.js · pixi.js · rough.js | ✅ | default and universal fallback |
| `threejs` | space, science, products | three.js · @react-three/fiber · @remotion/three | ✅ | software WebGL (SwiftShader), slower |
| `manim` | maths, diagrams, proofs | Manim Community | ✅ | Text only, no LaTeX install needed |
| `motion-canvas` | crisp vector motion | Motion Canvas 2D API via Revideo renderer | ✅ | upstream MC renders only from its editor |
| `hyperframes` | HTML/CSS motion graphics | HeyGen HyperFrames + GSAP | ✅ | `npx hyperframes render` |
| `montage` | footage-style stories | Pexels / Pixabay / Wikimedia Commons + ffmpeg | ✅ | free keys optional, Commons needs none |
| `veo` | photoreal AI clips | Gemini Omni Flash / Veo · Nano Banana | 💳 | paid Gemini tier; falls back to Remotion |
| `auto` | — | picks from the prompt (maths → manim, 3D/space → threejs, footage → montage, else the planner's choice) | ✅ | |

Every engine renders the **same storyboard**, so switching engines never changes the script, voice or captions.

<img src="assets/divider.svg" width="100%" alt=""/>

## 🎛️ Inputs

| Input | Values | Default | What it does |
|---|---|---|---|
| `prompt` | text | *black holes…* | what the video is about |
| `engine` | auto · remotion · manim · motion-canvas · threejs · hyperframes · montage · veo | `auto` | visual engine |
| `voice` | kokoro · edge-tts · none | `kokoro` | Kokoro-82M on CPU; edge-tts fallback |
| `aspect` | 9:16 · 16:9 · 1:1 | `9:16` | Shorts/Reels, YouTube, square |
| `duration` | 5–180 | `30` | target seconds (final length follows the voice) |
| `music` | ✓ / ✗ | ✓ | generated music bed, ducked under the voice |
| `captions` | ✓ / ✗ | ✓ | burned-in word-highlight captions + `captions.srt` |
| `deliver` | telegram · artifact · release | `telegram` | artifact is always uploaded too |
| `audio_url` | URL | — | your track; Spleeter strips the vocals, used as the bed |
| `runner` | ubuntu-latest · self-hosted-gpu | `ubuntu-latest` | GPU hooks need a runner labelled `self-hosted,gpu` |

**Secrets** (Settings → Secrets → Actions): `GEMINI_API_KEY` (storyboard; already set) · optional `GROQ_API_KEY`, `OPENROUTER_API_KEY` (planner fallbacks) · `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` (delivery) · `PEXELS_API_KEY` / `PIXABAY_API_KEY` (free, montage) · `COMFYUI_URL` (GPU hook).

## 📦 Outputs (artifact `motion-studio-<run id>`)

| File | What |
|---|---|
| `motion-studio.mp4` | the finished video (H.264 + AAC, faststart) |
| `captions.srt` | captions for YouTube / Instagram upload |
| `plan.json` | the storyboard that was rendered (re-render it with `--plan`) |
| `storyboard.excalidraw` | editable storyboard: open at excalidraw.com → Open |
| `report.json` | what every tool did this run (also in the job summary) |

<img src="assets/divider.svg" width="100%" alt=""/>

## 🧰 The toolbox

**Status key:** 🟢 works on the free runner · 🔑 needs a key/secret · 🟣 GPU / self-hosted optional · 📘 prompt notes or reference only · ⛔ not included

### Engines & animation
| Tool | Status | Used for |
|---|:-:|---|
| [Remotion](https://github.com/remotion-dev/remotion) | 🟢 | main renderer (`web/`) |
| [remotion-dev/skills](https://github.com/remotion-dev/skills) | 📘 | distilled into `skills/director-notes.md` |
| [Motion Canvas](https://github.com/motion-canvas/motion-canvas) | 🟢 | `motion-canvas` engine (rendered via [Revideo](https://github.com/redotvideo/revideo)) |
| [Manim Community](https://github.com/ManimCommunity/manim) | 🟢 | `manim` engine |
| [three.js](https://github.com/mrdoob/three.js) + [react-three-fiber](https://github.com/pmndrs/react-three-fiber) | 🟢 | `threejs` engine, 3D scenes |
| [anime.js](https://github.com/juliangarnier/anime) | 🟢 | bullet list choreography |
| [GSAP](https://github.com/greensock/GSAP) | 🟢 | title, quote, CTA timelines; HyperFrames |
| [pixi.js](https://github.com/pixijs/pixijs) | 🟢 | particle field behind every scene |
| [rough.js](https://github.com/rough-stuff/rough) | 🟢 | hand-drawn charts, rings, diagrams |
| [Excalidraw](https://github.com/excalidraw/excalidraw) | 🟢 | `storyboard.excalidraw` export |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | 🟢 | `hyperframes` engine |
| [FFmpeg](https://github.com/FFmpeg/FFmpeg) | 🟢 | montage, mix, ducking, captions burn-in |

### AI video studios & pipelines
| Tool | Status | Used for |
|---|:-:|---|
| [video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft) | 📘 | shot vocabulary in the planner prompt |
| [OpenMontage](https://github.com/OpenMontageInc/OpenMontage) | 📘 | pipeline ideas only (AGPL, no code used) |
| [OpenReels](https://github.com/tsensei/OpenReels) | 📘 | hook / pacing rules, stage layout |
| [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo)-style montage | 🟢 / 🔑 | `montage` engine (Commons free; Pexels/Pixabay free keys) |
| [gemini-skills](https://github.com/google-gemini/gemini-skills) | 🟢 🔑 | storyboard via Gemini JSON mode (`GEMINI_API_KEY`) |
| [Veo + Nano Banana quickstart](https://github.com/google-gemini/veo-3-nano-banana-gemini-api-quickstart) | 🔑 💳 | `veo` engine + Nano Banana keyframes (paid tier) |
| Groq / OpenRouter | 🔑 | planner fallbacks |

### Voice, captions, audio
| Tool | Status | Used for |
|---|:-:|---|
| [Kokoro-82M](https://github.com/hexgrad/kokoro) | 🟢 | default voice, CPU |
| [edge-tts](https://github.com/rany2/edge-tts) | 🟢 | voice fallback |
| [WhisperX](https://github.com/m-bain/whisperX) | 🟢 | word-timed captions (CPU, int8) |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | 🟢 | caption fallback |
| [openai/whisper](https://github.com/openai/whisper) | 🟢 | last ASR fallback if `openai-whisper` is installed |
| [auto-editor](https://github.com/WyattBlue/auto-editor) | 🟢 | trims dead air in each voice clip |
| [Spleeter](https://github.com/deezer/spleeter) | 🟢 | removes vocals from `audio_url` (own Py3.10 venv) |
| generated music bed | 🟢 | built-in synth, no samples, no licences |

### GPU & interactive hooks (`gpu_hooks.py`, `skills/gpu-hooks.md`)
| Tool | Status | Hook |
|---|:-:|---|
| [ComfyUI](https://github.com/comfyanonymous/ComfyUI) | 🟣 🔑 | `COMFYUI_URL` server |
| [LTX-Video](https://github.com/Lightricks/LTX-Video) | 🟣 | diffusers text-to-video |
| [Chatterbox](https://github.com/resemble-ai/chatterbox) | 🟣 | expressive TTS |
| [stable-audio-tools](https://github.com/Stability-AI/stable-audio-tools) | 🟣 | music bed |
| [Magenta RealTime](https://github.com/magenta/magenta-realtime) | 🟣 📘 | live music (TPU/GPU) |
| [MCP for Blender](https://github.com/ahujasid/mcp-for-blender) | 🟣 📘 | agent-driven Blender shots |
| [Codex CLI](https://github.com/openai/codex) | 📘 | polish-pass hook, documented (needs an OpenAI key, not wired in) |
| [Scenario skills](https://github.com/scenario-labs/skills) | 📘 🔑 | Scenario MCP assets |
| [Craft Flow](https://github.com/ZSeven-W/craft-flow) | 📘 | Antigravity desktop studio |
| [Antigravity video skill](https://github.com/monu564100/ai-antigravity-video-skill) | 📘 | Antigravity agent skill |
| [motion-design-skill](https://github.com/LottieFiles/motion-design-skill) | 📘 | timing/easing rules in director notes |
| [gsap-skills](https://github.com/greensock/gsap-skills) | 📘 | seek-safe GSAP rules in director notes |

### From the third list (references & optional)
| Tool | Status | Notes |
|---|:-:|---|
| [blender-cinematic-loops](https://github.com/amirmushichge/blender-cinematic-loops) | 📘 | Blender skill; a headless Blender engine is a future option |
| [anime-game-builder](https://github.com/amirmushichge/anime-game-builder) | 📘 | skill doc reference |
| [motion-remix](https://github.com/MaksZeD/motion-remix) | 📘 | frame-drawn Python launch film; not vendored (licence not reviewed) |
| [tokyo-platform](https://github.com/norio/tokyo-platform) | 📘 | three.js scene reference |
| [2.5d](https://github.com/earthtojake/2.5d) | 📘 | three.js 2.5D reference |
| [above-the-forgotten-kingdom](https://github.com/pradeepxkapoor/above-the-forgotten-kingdom) | 📘 | C#/D3D11, Windows only |
| [openai/plugins](https://github.com/openai/plugins) | 📘 | Remotion / HyperFrames / game-studio notes in `skills/codex-plugins.md` |
| [openai/skills](https://github.com/openai/skills) imagegen + speech | ⛔ | needs an OpenAI key, intentionally left out |
| [openai-sora-sample-app](https://github.com/openai/openai-sora-sample-app) | ⛔ | Sora API needs an OpenAI key, intentionally left out |

<img src="assets/divider.svg" width="100%" alt=""/>

## 🎥 Motion Cinema

**A second button for character films:** rigged 3D characters, lip-sync, a director that plans real camera work,
and a film-grade picture pipeline. Workflow: **Actions → Motion Cinema (characters + cinematography → MP4)**
([`.github/workflows/swanix-motion-studios.yml`](../.github/workflows/swanix-motion-studios.yml)). CPU-only free runner, zero paid APIs,
no AI imagery, no generated music. Motion Studio's own button and engines are unchanged.

[![Run Motion Cinema](https://img.shields.io/badge/▶_Run-Swanix_Motion_Studios_(tool=cinema)-ff2bd6?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/Arindam5294/swanix-autopilot/actions/workflows/swanix-motion-studios.yml)

```
brief / JSON script
  → design system (palette · film look · lighting key · camera grammar)      cinema/design.py
  → script lines → voice: your recording, or opt-in free TTS (edge-tts/Kokoro) cinema/voice.py
  → licensed music (Kevin MacLeod, CC BY 4.0) → beat grid                      cinema/music.py, beats.py
  → director: shot list on the beat (sizes, moves, focus, transitions, titles)  cinema/director.py
  → lip-sync bake (per-frame open/wide/round mouth channels)                   cinema/voice.py
  → Remotion + three.js render: characters, sets, lights, shadows,            web/src/cinema/*
    motion blur, depth of field, bloom, lens flare, light leak, film look, grain
  → music edit (muffled through the wall indoors) + ducking + loudness → MP4   cinema/finish.py
```

| Input | Values | Default |
|---|---|---|
| `brief` | text, or a JSON script ([schema](skills/cinematography.md#json-script-paste-into-the-brief-input)) | *In this town, everybody is partying… except me. Kyunki mera GATE hai bhai.* |
| `style` | `blocky` (toy-brick, generic) · `cartoon` (smooth avatars) · `papercraft` (pop-up paper) | `blocky` |
| `aspect` | `9:16` · `16:9` (letterboxed 2:1) | `9:16` |
| `duration` | seconds, `0` = follow the voice | `14` |
| `voiceover` | on/off | on |
| `voice_url` | your own recording (URL); lines are timed on its speech | — |
| `tts` | `edge-tts` · `kokoro` · `chatterbox` (GPU runner only, else edge-tts) — only used when no recording is given | `edge-tts` |
| `music` | `none` · `auto` · `funkorama` · `disco-con-tutti` · `monkeys-spinning-monkeys` · `local-forecast` · `sneaky-snitch` · `fluffing-a-duck` · `investigations` · `inspired` · a URL | `auto` |
| `look` | `auto` · `clean` · `teal-orange` · `neon-night` · `warm-tungsten` · `pastel-print` · `bleach-bypass` · `kodak-70s` · `moonlight` · `noir` · `toon-pop` | `auto` |
| `quality` | `draft` (half-res + lanczos) · `standard` (camera motion blur, 2× MSAA) · `high` (+ object motion blur from shutter samples, 4× MSAA, ~3× slower) · `gpu` (self-hosted GPU runner: RIFE 60 fps + Real-ESRGAN) | `standard` |

**Artifact `motion-cinema-<run id>`:** `motion-cinema.mp4`, `shotlist.md`, `film.json` (re-renderable), `design.json`,
`credits.txt` (music attribution you must keep when posting), `report.json`.

Local: `cd motionstudio/web && npm ci && cd ../.. && pip install -r motionstudio/requirements-cinema.txt && python motionstudio/cinema_run.py --help`.

Docs: [characters](skills/characters.md) · [cinematography](skills/cinematography.md) · [In-this-town template](skills/in-this-town.md).

**Split render (CI):** the Motion Cinema workflow runs as `plan` (voice, music, shot list, lip-sync, `segments.json` cut on
shot boundaries) → `render` (one parallel job per segment, each with its own timeout) → `stitch` (FFmpeg concat, upscale or
RIFE on the GPU runner, music edit, mux, SFX). Locally, `cinema_run.py` still does everything in one go (`--stage all`).

### What was borrowed, and from where

| Source | Licence | What Motion Cinema uses |
|---|---|---|
| [azakhary/humanoit](https://github.com/azakhary/humanoit) | MIT (code); MetaHuman data separately licensed | **Ideas, re-implemented:** torso rotation spread over spine segments and the "Sitting" template as reference for our sit/study poses (`rig.js`); the voice "bake" concept — voice turned into fixed-rate face-channel curves sampled by the renderer (`voice.py bake_mouth`). Face controls (lids, brows, jaw-driven mouth) inform the cartoon face. **Not included (GPU / licence gated):** MetaHuman Speech2Face voice-to-face (needs licensed private models), NeDO cloth (Metal/CUDA), AnyHair strand solver, SAFE-Hair portrait hair (GPU, non-commercial), the Companion app. Listed in `gpu_hooks.CINEMA_HOOKS`. |
| [Leonxlnx/cinetic](https://github.com/Leonxlnx/cinetic) | MIT | Spectral-flux onset + tempo + pulse-phase beat tracking adapted into `cinema/beats.py`; directing rules (start in action, internal rhythm, cut on music, shutter per shot, clean ending) in `skills/cinematography.md`. |
| [lemomo-ai/lemo-opuscar](https://github.com/lemomo-ai/lemo-opuscar) | code MIT; style docs CC BY-NC 4.0 | Physical depth of field (CoC ∝ \|1/f − 1/z\|, spiral gather, no background bleed over a sharp foreground) adapted from `core/three/post.js` into `post.js`; the "named film looks" idea for the `look` input. Its CC BY-NC style docs are **not** copied; our looks are original values. |
| [storytold/effectcraft](https://github.com/storytold/effectcraft) | MIT OR Apache-2.0 | Effect families mirrored in our own GLSL: glow/bloom, light leak, lens flare (ghosts + halo), film grain, chromatic aberration. No Rust/WGSL code copied. |
| [alexgreensh/anidoodle](https://github.com/alexgreensh/anidoodle) | Apache-2.0 | Self-drawing doodle overlay idea (draw-on strokes with line boil) — implemented with rough.js in `Overlays.jsx`. |
| [xikhar/papercraft](https://github.com/xikhar/papercraft) | MIT | `papercraft` style rules: printed card with thickness, dark cut edge + pale lit lip, dead-matte material, hinge rise with springy overshoot, long lens + tilt-shift focus band. |
| [nexu-io/open-design](https://github.com/nexu-io/open-design) | Apache-2.0 | Workflow idea: pick the design system before building — `cinema/design.py` commits palette/look/lighting/camera grammar before the director plans shots. |
| [hzwer/ECCV2022-RIFE](https://github.com/hzwer/ECCV2022-RIFE) | MIT | `gpu_hooks.rife_interpolate` (GPU only, needs `RIFE_DIR` with weights). CPU fallback `--interp cpu` (ffmpeg minterpolate) is opt-in because it is slow. |
| [xinntao/Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) | BSD-3-Clause | `gpu_hooks.realesrgan_upscale` for `quality=draft/gpu` renders on a GPU runner; CPU fallback is a lanczos upscale. |
| Kevin MacLeod, [incompetech.com](https://incompetech.com) | CC BY 4.0 | Music catalogue, downloaded at run time; credit line written to `credits.txt` and the job summary. |
| three.js, @react-three/fiber, Remotion, rough.js, edge-tts, Kokoro | MIT / MIT / [Remotion licence](https://www.remotion.dev/license) / MIT / LGPL-3.0 / Apache-2.0 | renderer, doodles, opt-in TTS |

Skipped on purpose: ComfyUI / LTX-Video (AI imagery, GPU), any generated music. Chatterbox stays an opt-in GPU hook.

<img src="assets/divider.svg" width="100%" alt=""/>

## 💥 Motion FX

A third button, **Motion FX** (`.github/workflows/swanix-motion-studios.yml`), plus an FX layer that Motion Cinema shots can use.
It runs on the free CPU-only GitHub runner and costs nothing: no paid APIs, no AI imagery and no generated music.

```bash
python motionstudio/fx_run.py --brief motionstudio/examples/fx_demo.json      # -> motionstudio/out/fx/motion-fx.mp4
python motionstudio/fx_run.py --brief '{"engine":"blender","duration":3,"physics":[{"type":"shatter","at":0.8}]}'
```

| Tool | What it does here | Version (pinned) | Licence |
|---|---|---|---|
| [Rapier](https://rapier.rs) `@dimforge/rapier3d-compat` | rigid-body physics (shatter, collapse, crates, debris). Runs once with a fixed step of 4 substeps per video frame and stores every pose per frame, so out-of-order and parallel renders get identical frames | 0.21.0 | Apache-2.0 |
| [three.quarks](https://github.com/Alchemist0823/three.quarks) | particles: `fire`, `sparks`, `smoke`, `magic` (a glowing trail that follows a path). Seeded RNG, one video frame per step, rebuilt and re-simulated when a render goes back to an earlier frame | 0.16.0 (the last release that supports three 0.180) | MIT |
| [pmndrs/postprocessing](https://github.com/pmndrs/postprocessing) | film post for the FX engine: bloom, depth of field, chromatic aberration, film grain, vignette, ACES tone mapping. Motion Cinema shots keep their own `post.js` / `looks.js` pipeline | 6.39.6 | Zlib |
| Shader backgrounds (`web/src/fx/shaders.js`) | `aurora` (fbm noise), `gradient` (mesh gradient), `glitch` (block shift + RGB split + scanlines), `plasma`, `grid` (synthwave horizon). Original GLSL written for this repo | – | same as the repo |
| [Tone.js](https://tonejs.github.io) | **sound effects only**: whoosh, hit, click, impact, riser, shatter. Rendered offline (`Tone.Offline`) in the headless Chromium that Remotion already downloads (driven by puppeteer-core), seeded, then mixed under the licensed music. Off unless the brief sets `"sfx"` | tone 15.1.22, puppeteer-core 24.22.0 | MIT, Apache-2.0 |
| [Blender](https://www.blender.org) (headless) | opt-in `engine: "blender"`: `blender/scene.py` builds the scene and Cycles renders on the CPU with OpenImageDenoise, motion blur and an AgX grade. The workflow downloads Blender 4.3 only when this engine is picked and renders 12-frame chunks in parallel jobs, then one job encodes. See **Blender engine v2** below | 4.3.2 (official build) | GPL-2.0-or-later (run as a separate program; nothing linked) |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | already available as the `hyperframes` engine of Motion Studio (HTML + GSAP → MP4, headless Chrome, CPU) | 0.10.46 | Apache-2.0 |

### Blender engine v2 (shake, afterimage, lightning, shatter, character)

```bash
python motionstudio/fx_run.py --brief motionstudio/examples/blender_hero.json     # 5 s hero shot (slow on CPU)
python motionstudio/fx_run.py --brief motionstudio/examples/blender_shatter.json  # 3 s glass shatter, draft quality
python motionstudio/fx_run.py --brief motionstudio/examples/blender_shatter_physika.json  # same shot, Physika bake (opt-in)
python motionstudio/fx_run.py --brief motionstudio/examples/blender_shatter_manifold.json  # same shot, shards cut with Manifold (opt-in)
```

Free tools added to the Blender engine. Everything GPL/AGPL is **fetched at run time** (`blender/setup_tools.py`, the workflow's
pip step) and never committed here; versions are pinned to commits.

| Tool | Brief option | What it does | Licence |
|---|---|---|---|
| [Camera Shakify](https://github.com/EatTheFuture/camera_shakify) shake data | `"shake": "handheld" \| "run" \| "subtle" \| "walk" \| "car" \| "closeup"` or `{"style": "run", "amount": 0.7}` | real captured handheld camera motion (its CC0 `shake_data.py`, parsed as data with `ast.literal_eval`) layered on the camera as delta transforms, plus a sharp decaying kick on every impact / lightning strike | data CC0 1.0; add-on code GPL-3.0 (not used; it also needs Blender 4.4+) |
| own code (`blender/fxlib.py`) | `"fx": {"afterimage": {"every": 2, "count": 7, "color": "#22e6ff", "opacity": 0.6}}` | speed afterimages: the deformed mesh is snapshotted every N frames; each ghost glows on its silhouette and fades out | repo |
| own code | `"fx": {"lightning": {"strikes": [0.7, 2.35, 4.1], "arcs": true}}` | branching bolts (midpoint displacement), flicker on/off/on, flash light + sky flash, debris and sparks at the strike point; small electric arcs crawl between the hero's joints every frame | repo |
| own code | `"fx": {"sparks": {"count": 12, "color": "#ffb347"}}` | footfall sparks: foot contacts are found from the rig, then emissive sparks are thrown ballistically (motion blur turns them into streaks) | repo |
| [PyMeshFix](https://github.com/pyvista/pymeshfix) + [PyMeshLab](https://github.com/cnr-isti-vclab/PyMeshLab) | `"physics": [{"type": "shatter", "pieces": 56, "impact": [0, 1.3]}]` | `blender/fracture.py` cuts the pane into Voronoi cells (small near the impact, big at the rim), PyMeshFix closes/repairs every piece and PyMeshLab merges close vertices, drops duplicate/null faces and re-orients normals, so shards are clean solids | GPL-3.0 / GPL-3.0 (pip at run time) |
| [Physika](https://github.com/voyager-so/physika) 0.2.1 (opt-in) | `"physics": [{"type": "shatter", "engine": "physika", "mode": "precut" \| "impact", "pieces": 48, "force": 6}]` (optional `striker`, `min_size`, `strength`, `debris`, `max_chips`, `chip_scale`, `show_striker`) | `blender/physika_bake.py` bakes the shatter outside Blender with Physika's plain-Python API (Jolt-based): the glass pane is precut into bonded Voronoi cells (or split where it is hit in `impact` mode), a hidden striker breaks the glass bonds, and chips fly from the breaks. `blender/fxlib.py` keyframes the take, so no add-on and no Bullet bake are needed (works on the pinned Blender 4.3; the add-on itself needs 4.5+). Classic stage only; the storm-road hero shatter stays analytic. If the pip install or the bake fails, the shatter falls back to the Bullet path. Local test (48 pieces): 0 shards through the floor vs 9 of 48 for Bullet on the identical scene; bake speed is the same at 48 pieces (~0.18 s), 3x faster at 400 and 5x at 1,500 (one thread) | engine MIT OR Apache-2.0 (pip at run time, only in that job). The PyPI wheel also ships its GPL-3.0 Blender add-on files; we never install or import the add-on |
| [Manifold](https://github.com/elalish/manifold) 4.0.0 (`manifold3d`, opt-in) | `"physics": [{"type": "shatter", "fracture": "manifold", ...}]` | `blender/fracture.py` cuts the same Voronoi cells (same seeds, small shards near the hit) by trimming a Manifold solid of the pane with each cell's bisector planes, nearest seeds first, so every shard is watertight by construction and the PyMeshFix/PyMeshLab clean-up is skipped. The default fracture is unchanged when the option is absent; if `manifold3d` is not installed or fails, it falls back to the default SciPy + clean-up path. Local test (one process, 2-core arm64): 48 pieces 0.04 s either way, 400 pieces 0.29 s vs 0.91 s, 1,500 pieces 1.17 s vs 10.7 s; all shards watertight in both paths. Most of the gain comes from cutting each cell only with nearby seeds, not from the boolean kernel alone. Shard shapes match the default path, so the shot looks essentially the same | Apache-2.0 (pip at run time, only when the brief asks for it) |
| own code | `"slowmo": [{"from": 2.1, "to": 3.4, "rate": 0.28}]` | speed ramp: a story clock drives the character, shards, sparks and ghosts, so slow motion is exact | repo |
| [MakeHuman](https://github.com/makehumancommunity/makehuman) bundled assets | `"character": {"body": "male", "build": "athletic", "style": "neon", "action": "run"}` | base mesh + macro targets + default skeleton/weights (CC0) become a rigged body; `blender/character.py` builds the rig and animates `idle`, `walk`, `point`, `run` procedurally. Styles: `neon` (dark armoured suit, carved panel seams, glowing energy lines, visor, fresnel rim), `toon` (toon shading + ink outline), `silhouette` (black body with a glowing rim) | assets CC0 1.0; MakeHuman/MPFB code AGPL-3.0 (not used) |
| [blender-procedural-animation-skill](https://github.com/remi-kailli/blender-procedural-animation-skill) | ideas only | animation principles used in the run cycle (anticipation, overlapping spine/head motion) and the self-review checks after render (black-frame check, contact sheet) | MIT |
| [Open Image Denoise](https://github.com/RenderKit/oidn) | automatic | Blender's own OIDN when the build has it (official builds do); `blender/denoise.py` runs the `oidnDenoise` CLI with albedo + normal passes otherwise, and ffmpeg `hqdn3d` is the last fallback | Apache-2.0 |

Stage `"stage": "storm-road"` (default whenever a brief has `character` or `fx`): wet asphalt with mirror puddles, rows of light
pylons, distant towers, stormy sky, warm key + cool rims that follow the hero, low-angle tracking camera with depth of field,
mist-pass haze, fog glow, light streaks and lens dispersion in the compositor, AgX view transform. Other briefs use the classic
physics stage (Bullet rigid bodies), now slower (`"physics_speed": 0.55`), with Voronoi shards, real glass and neon tubes behind it.

Quality presets: `"blender": {"quality": "draft" | "standard" | "hero"}` = 24 / 64 / 128 samples at 0.35 / 0.5 / 0.6 scale
(then a lanczos upscale), or set `samples`, `scale`, `motion_blur`, `fps` yourself.

Skipped on purpose: Blender MCP (interactive desktop session), GameRig and Expy Kit (rig conversion tools for game rigs we do not
use), Motion Trail (viewport display only, renders nothing), [geonodes](https://github.com/al1brn/geonodes) (no licence file in the
repo, so all rights reserved by default, and it targets Blender 5.x; afterimages and lightning are written directly against `bpy`).

### FX brief (JSON)

```json
{
  "engine": "fx",                       // fx (default) | blender
  "aspect": "4:5",                      // 9:16 | 4:5 | 1:1 | 16:9   (or "size": [w, h])
  "duration": 10, "seed": 7,
  "background": {"shader": "aurora", "colors": ["#04060f", "#2a7fff", "#ff4fd8"], "intensity": 0.75, "speed": 1},
  "camera": [{"t": 0, "pos": [0, 1.6, 11], "target": [0, 2.2, 0], "fov": 42}, {"t": 4, "pos": [3.5, 2.4, 7], "target": [0, 1.4, 0]}],
  "physics": [
    {"type": "shatter",  "at": 3.0, "pos": [0, 0, 0], "size": [3.2, 4.2, 0.18], "pieces": [7, 9], "force": 7, "material": "glass"},
    {"type": "collapse", "at": 6.6, "pos": [3, 0, -2], "grid": [3, 5], "crate": 0.75, "dir": -1},
    {"type": "crates",   "at": 1.0, "count": 8, "every": 0.18},
    {"type": "debris",   "at": 2.0, "pos": [0, 0, 0], "count": 40, "force": 5}
  ],
  "particles": [
    {"preset": "fire",   "pos": [-2, 0, -1], "start": 3.6, "end": 9, "size": 1.3},
    {"preset": "sparks", "pos": [0, 2.3, 0.3], "start": 3.0, "burst": true, "size": 2.5},
    {"preset": "smoke",  "pos": [-2, 0.8, -1], "start": 3.9, "rate": 0.8},
    {"preset": "magic",  "pos": [0, 1.6, 1.5], "start": 0, "end": 3, "radius": 1.6}
  ],
  "post": {"bloom": 1.0, "bloomThreshold": 0.6, "grain": 0.1, "vignette": 0.5, "ca": 0.0012, "dof": {"focus": 8, "range": 5, "bokeh": 2.5}},
  "titles": [{"kicker": "Motion Studio", "text": "Real physics.", "at": 0.4, "dur": 2.4, "y": 0.12}],
  "sfx": true,                          // false (default) | true (all cues) | "impacts" | [{"t": 1.2, "kind": "impact", "gain": 0.9}]
  "music": "none",                      // none | auto | catalog key | URL (licensed recordings only)
  "blender": {"samples": 24, "scale": 0.5, "fps": 24, "max_seconds": 3}
}
```

Materials for physics: `glass`, `crate`, `concrete`, `neon` (plus `color`). Set any post value to `0` to turn that effect off.
Every physics hit also adds a short camera shake unless the brief gives its own `"shakes"`.

**In Motion Cinema**, paste a JSON brief with `"fx"` (applies to every shot) and/or `"shot_fx": {"<shot index>": {...}}`
(the indices from `shotlist.md`) using the same `physics` / `particles` / `background` keys, and `"sfx": true` or `"impacts"`
for Tone.js sound effects on cuts, titles and physics hits.

### Evaluated and not used

| Tool | Why not |
|---|---|
| LYGIA shader library | Dual-licensed Prosperity 3.0 (commercial use only as a 30-day trial) / Patron. That does not fit a public repo whose videos may be used commercially, so the shader backgrounds are original GLSL instead |
| `@react-three/postprocessing` | v3.2 needs `@react-three/fiber` ≥ 9.7 and this repo pins 9.3.0; the `postprocessing` library is driven directly instead (same effects) |
| Jolt Physics | Rapier already gives deterministic rigid bodies in WebAssembly inside the same Remotion render; a second physics engine adds weight and no new result |
| Godot | a game engine with its own editor and export pipeline; frame-exact headless video export would need a separate project per video |
| Unreal Engine MCP | needs a desktop Unreal Editor with a GPU and an interactive MCP session; cannot run on a free CPU runner |

### AI generators (GPU, off by default)

`gpu_hooks.AI_HOOKS` documents ComfyUI, Wan2.2, LTX-2, TRELLIS.2, ACE-Step, MMAudio and Chatterbox. None is called by any
workflow. `gpu_hooks.ai_hook(name, brief_hooks)` returns True only when the brief lists the hook in `"ai_hooks"`, the runner has
`MS_ALLOW_AI_HOOKS=1`, and a CUDA GPU is present. Check each model's licence before commercial use (several have non-commercial weights).

## 🧍 Motion Human (opt-in realistic human test)

A separate **Motion Human** workflow (`.github/workflows/swanix-motion-studios.yml`) renders a believable person in Blender instead of
the code-built primitive characters. It is opt-in only: no existing engine, workflow or default changes.

- **Human**: MakeHuman base mesh + default skeleton/weights and MakeHuman system assets (skin `young_caucasian_male2`, high-poly
  eyes, eyebrow001, eyelashes01, hair short02, clothes male_casualsuit06 + shoes05), all **CC0 1.0**, fetched at run time by
  `blender/human_setup.py` (each file must state CC0 or it is refused). Our own readers fit the `.mhclo` proxies and
  interpolate skin weights; no MakeHuman/MPFB (AGPL) code is used. Skin: Principled random-walk subsurface + micro bump.
- **Motion**: CMU Graphics Lab Motion Capture Database, BVH conversion by B. Hahne (clip `39_11`, walk forward then turn
  around). CMU: "free for use in research and commercial projects worldwide"; B. Hahne adds no restrictions. Credit:
  *The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217.*
  `blender/human.py` retargets by world-space rotation deltas (limbs swing-aligned T-pose -> A-pose), spreads forearm/shin
  twist over the twist bones, keeps the wrists in a relaxed rest (CMU hand data reads as bent-back hands), adds a relaxed
  finger curl, and foot-locks stance phases with 2-bone IK.
- **Set**: cyclorama studio, Poly Haven `studio_small_08` HDRI + `concrete_floor_worn_001` (**CC0**), key/fill/rim area lights,
  50 mm camera with slow push + subtle handheld, f/2.8 DoF, motion blur, AgX, Cycles CPU + OIDN (official Blender 4.3.2).
- **Staged previews** (opt-in): `"preview": ["workbench", "eevee"]` in the brief, or the workflow's `preview` input
  (`workbench,eevee`, `workbench`, `eevee`, `none`). Stage 1 Workbench (layout/camera, every 6th frame) and stage 2 EEVEE
  (light/material, every 2nd frame) land in the `human-preview-<run>` artifact as `preview_1_workbench.mp4/.jpg` and
  `preview_2_eevee.mp4/.jpg` while stage 3 Cycles renders in parallel chunks. Close-up stills of elbow, knee, hand and face are
  rendered too. If no OpenGL context opens, the preview is skipped with a warning; the Cycles render is unaffected.
- **Run**: Actions -> *Motion Human* -> brief `motionstudio/examples/human_test.json`, quality `draft|standard|final`.
  Locally: `python motionstudio/human_run.py --brief motionstudio/examples/human_test.json` (needs `blender` or `$MS_BLENDER`).
- **Evaluated, not used**: azakhary/humanoit (MIT). Its skin path relies on Jimenez & Gutierrez's Separable SSS (BSD-style,
  attribution required), a real-time screen-space technique; Cycles' random-walk subsurface already does this physically
  in an offline render, so no code was borrowed and no extra notice is needed. Its character models, face/body data,
  presets and artwork are excluded from its MIT grant and were not touched.

## 🛠️ Troubleshooting

| Symptom | Fix |
|---|---|
| Job summary says `ENGINE FALLBACK` | the chosen engine failed (quota, install, render); the video was still made with Remotion. The reason is in the log line. |
| `veo` always falls back | Veo/Omni video needs a **paid** Gemini tier. Veo 3.1 preview ids were shut down on 2026-10-22; the engine uses `gemini-omni-1.2-flash`. |
| Planned by `demo` | no LLM key worked: check `GEMINI_API_KEY` (or add `GROQ_API_KEY`). |
| No Telegram message | add `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`; videos over 50 MB are artifact-only (Telegram bot limit). |
| `self-hosted-gpu` run stuck in "Queued" | no runner with labels `self-hosted, gpu` is online. Cancel and use `ubuntu-latest`. |
| Captions say "timed from the script" | WhisperX and faster-whisper both failed to install; captions are still synced per scene. |
| `threejs` is slow | 3D uses software WebGL on CPU; keep it under ~45 s or use `remotion`. |
| Motion Cinema is slow | it renders real 3D with motion blur + DoF in software WebGL: about 1-2 s per frame on a 4-core runner. Use `quality=draft` for previews. |
| Motion Cinema `quality=gpu` stuck in "Queued" | it needs a self-hosted runner labelled `self-hosted, gpu`; cancel and use `standard`. |
| Montage looks generic | add a free `PEXELS_API_KEY` for real stock video instead of Commons photos. |

## 📁 Layout

```
motionstudio/
├── run.py            # orchestrator (CLI = workflow inputs)
├── plan.py           # storyboard: Gemini → Groq → OpenRouter → demo
├── tts.py audio.py captions.py storyboard.py deliver.py gpu_hooks.py util.py
├── engines/          # remotion · threejs · manim_engine · motioncanvas · hyperframes · montage · veo
├── web/              # Remotion project (GSAP, anime.js, pixi.js, rough.js, three.js scenes)
├── mc/               # Motion Canvas-style scene + Revideo headless renderer
├── manim/scenes.py   # Manim scene that plays a plan
├── cinema/           # Motion Cinema: design · director · voice/lip-sync · beats · music · finish
├── cinema_run.py     # Motion Cinema CLI (= swanix-motion-studios.yml inputs)
├── fx_run.py         # Motion FX CLI (= swanix-motion-studios.yml): physics, particles, shaders, film post, SFX
├── blender/scene.py  # opt-in Blender headless engine (Cycles CPU + Bullet; Physika shatter opt-in via blender/physika_bake.py)
├── examples/         # fx_demo.json
├── web/src/fx/       # Rapier physics · three.quarks particles · shader backgrounds · FX composition
├── web/sfx/          # Tone.js offline SFX renderer
├── skills/           # distilled prompt notes with attribution (+ characters, cinematography, in-this-town)
└── assets/           # animated SVGs for this README
```

## 🙏 Credits & licences

Motion Studio is glue code. It installs the tools above from npm/PyPI at run time and vendors none of them.
Remotion has its own [licence](https://www.remotion.dev/license) (free for individuals and small teams; companies may need a licence).
Manim (MIT), Motion Canvas / Revideo (MIT), three.js (MIT), GSAP ([standard licence](https://gsap.com/standard-license), free), anime.js (MIT), pixi.js (MIT), rough.js (MIT),
HyperFrames (Apache-2.0), Kokoro (Apache-2.0), WhisperX (BSD-2), faster-whisper (MIT), openai/whisper (MIT), auto-editor (Unlicense), Spleeter (MIT),
edge-tts (LGPL-3.0, used as a package), FFmpeg (LGPL/GPL).
Motion FX: Rapier `@dimforge/rapier3d-compat` 0.21.0 (Apache-2.0), three.quarks 0.16.0 (MIT), postprocessing 6.39.6 (Zlib), Tone.js 15.1.22 (MIT),
puppeteer-core 24.22.0 (Apache-2.0), Blender (GPL-2.0-or-later, run as a separate program).
Blender engine v2, all fetched at run time, none vendored: Camera Shakify shake data (CC0 1.0; code GPL-3.0 not used), MakeHuman bundled assets
(CC0 1.0; code AGPL-3.0 not used), PyMeshFix (GPL-3.0), PyMeshLab (GPL-3.0), SciPy (BSD-3), Open Image Denoise (Apache-2.0),
Physika 0.2.1 (opt-in; engine MIT OR Apache-2.0, plain-Python API only; its GPL-3.0 Blender add-on is not installed or imported);
Manifold / manifold3d 4.0.0 (opt-in Voronoi fracture, Apache-2.0, pip at run time);
ideas from blender-procedural-animation-skill (MIT). LYGIA (Prosperity/Patron) is not used. OpenMontage is AGPL-3.0: only ideas are referenced, no code.
Skill notes in `skills/` are our own summaries with links to their sources. Wikimedia Commons media keep their own licences.
Banner, dividers and pipeline art are hand-written SVG in this folder.
