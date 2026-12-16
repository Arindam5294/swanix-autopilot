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
