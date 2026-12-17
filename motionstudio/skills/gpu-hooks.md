# GPU / interactive hooks

GitHub-hosted runners have no GPU, so these are skipped there and listed as `skipped` / `documented` in the job summary.
Choose `runner: self-hosted-gpu` in the Run workflow form once a self-hosted runner with labels `self-hosted, gpu`
(NVIDIA + CUDA) is online. Without such a runner that job waits in the queue until it times out.

| Hook | Where | What it does when enabled | Enable |
|---|---|---|---|
| ComfyUI | gpu_hooks.comfyui | post a saved workflow JSON to `$COMFYUI_URL/prompt`, poll `/history/<id>` | `COMFYUI_URL` secret |
| LTX-Video | gpu_hooks.ltx_clip | diffusers `LTXPipeline` text-to-video clip | GPU runner, `pip install diffusers transformers accelerate` |
| Chatterbox | gpu_hooks.chatterbox_tts | expressive TTS replacing Kokoro | GPU runner, `pip install chatterbox-tts` |
| stable-audio-tools | gpu_hooks.stable_audio | music bed from a text prompt (stable-audio-open-1.0, gated on HF) | GPU runner, `HF_TOKEN` |
| Magenta RealTime | documented | live music generation; Colab/TPU oriented | manual |
| MCP for Blender | documented | an agent drives a running Blender over MCP; render shots, import as clips | manual, desktop |
| Codex CLI | gpu_hooks.codex_polish | `codex exec` polish pass on the Remotion scenes | self-hosted + `OPENAI_API_KEY` |
| Scenario skills | documented | Scenario MCP assets (images/video/3D), paid | `SCENARIO_API_KEY`, agent session |
| Craft Flow | documented | Google Antigravity desktop studio using Flow credits | interactive only |
| Antigravity video skill | documented | Antigravity agent skill for faceless shorts | interactive only |

## Motion Cinema finishing hooks (`gpu_hooks.CINEMA_HOOKS`)
| Hook | Upstream | Runs when | CPU behaviour |
|---|---|---|---|
| `rife_interpolate` | [hzwer/ECCV2022-RIFE](https://github.com/hzwer/ECCV2022-RIFE) (MIT) | `quality=gpu` on a `self-hosted, gpu` runner and `RIFE_DIR` points at a checkout with `train_log/` weights | skipped; `--interp cpu` = ffmpeg `minterpolate` (opt-in, slow) |
| `realesrgan_upscale` | [xinntao/Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) (BSD-3) | a reduced-resolution render on a GPU runner (`realesr-animevideov3`) | lanczos + light unsharp |
| `humanoit-companion` | [azakhary/humanoit](https://github.com/azakhary/humanoit) (MIT code) | never on CI: MetaHuman Speech2Face (licensed private models), NeDO cloth (Metal/CUDA), AnyHair / SAFE-Hair | our amplitude+spectral lip-sync bake and procedural rigs |
| `chatterbox_tts` | resemble-ai/chatterbox | `tts=chatterbox` on a GPU runner (opt-in) | edge-tts |
