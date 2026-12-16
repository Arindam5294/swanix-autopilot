"""Optional GPU / interactive integrations. On GitHub-hosted runners (no GPU) every hook reports 'skipped'.
They run only when the workflow input runner=self-hosted-gpu AND `nvidia-smi` works (util.gpu_available),
or, for service-style tools, when their URL/key env var is set. Each hook returns a path or None; never raises."""
import os, pathlib, shutil, subprocess

from util import gpu_available, log, tool, REPORT

HOOKS = {
    "comfyui": ("https://github.com/comfyanonymous/ComfyUI", "COMFYUI_URL", "image/video gen through a ComfyUI server's /prompt API"),
    "ltx-video": ("https://github.com/Lightricks/LTX-Video", None, "text/image-to-video clips via diffusers LTXPipeline"),
    "chatterbox": ("https://github.com/resemble-ai/chatterbox", None, "expressive TTS / voice cloning (replaces Kokoro)"),
    "stable-audio-tools": ("https://github.com/Stability-AI/stable-audio-tools", None, "music bed generation"),
    "magenta-realtime": ("https://github.com/magenta/magenta-realtime", None, "live music generation (TPU/GPU)"),
    "mcp-for-blender": ("https://github.com/ahujasid/mcp-for-blender", "BLENDER_MCP", "3D shots via a running Blender + MCP"),
    "codex-cli": ("https://github.com/openai/codex", None, "agentic polish pass on the Remotion scenes (needs an OpenAI key; not wired into the workflow)"),
    "scenario-skills": ("https://github.com/scenario-labs/skills", "SCENARIO_API_KEY", "Scenario MCP assets (paid)"),
    "craft-flow": ("https://github.com/ZSeven-W/craft-flow", None, "Antigravity desktop studio (interactive only)"),
    "antigravity-video-skill": ("https://github.com/monu564100/ai-antigravity-video-skill", None, "Antigravity agent skill (interactive only)"),
}


def _skip(name, why):
    tool(name, "skipped", why)
    return None


def ltx_clip(prompt, out, w=704, h=1216, frames=121):
    if not gpu_available():
        return _skip("ltx-video", "needs runner=self-hosted-gpu with CUDA")
    try:
        import torch
        from diffusers import LTXPipeline
        from diffusers.utils import export_to_video
        pipe = LTXPipeline.from_pretrained(os.environ.get("LTX_MODEL", "Lightricks/LTX-Video"), torch_dtype=torch.bfloat16).to("cuda")
        vid = pipe(prompt=prompt, width=w, height=h, num_frames=frames, num_inference_steps=40).frames[0]
        export_to_video(vid, out, fps=24)
        tool("ltx-video", "used")
        return out
    except Exception as e:
        return _skip("ltx-video", f"failed: {e}")


def chatterbox_tts(text, out):
    if not gpu_available():
        return _skip("chatterbox", "needs runner=self-hosted-gpu")
    try:
        import torchaudio
        from chatterbox.tts import ChatterboxTTS
        m = ChatterboxTTS.from_pretrained(device="cuda")
        torchaudio.save(out, m.generate(text), m.sr)
        tool("chatterbox", "used")
        return out
    except Exception as e:
        return _skip("chatterbox", f"failed: {e}")


def stable_audio(prompt, seconds, out):
    if not gpu_available():
        return _skip("stable-audio-tools", "needs runner=self-hosted-gpu (and HF access to stable-audio-open)")
    try:
        import torch, torchaudio
        from stable_audio_tools import get_pretrained_model
        from stable_audio_tools.inference.generation import generate_diffusion_cond
        model, cfg = get_pretrained_model("stabilityai/stable-audio-open-1.0")
        model = model.to("cuda")
        audio = generate_diffusion_cond(model, steps=100, cfg_scale=7, conditioning=[{"prompt": prompt, "seconds_start": 0, "seconds_total": seconds}],
                                        sample_size=cfg["sample_size"], device="cuda")
        audio = audio[0].to(torch.float32).clamp(-1, 1).cpu()
        torchaudio.save(out, audio, cfg["sample_rate"])
        tool("stable-audio-tools", "used")
        return out
    except Exception as e:
        return _skip("stable-audio-tools", f"failed: {e}")


def comfyui(prompt):
    url = os.environ.get("COMFYUI_URL")
    if not url:
        return _skip("comfyui", "set COMFYUI_URL (a reachable ComfyUI server) to enable")
    tool("comfyui", "available", f"server {url}: post your saved workflow JSON to /prompt (template in skills/gpu-hooks.md)")
    return None


def codex_polish(web_dir):
    if not (shutil.which("codex") and os.environ.get("OPENAI_API_KEY") and os.environ.get("MS_RUNNER") == "self-hosted-gpu"):
        return _skip("codex-cli", "needs codex CLI + OPENAI_API_KEY on a self-hosted runner")
    r = subprocess.run(["codex", "exec", "--full-auto", "Polish the Remotion scenes in src/scenes for smoother easing; keep props API unchanged."],
                       cwd=web_dir, capture_output=True, text=True, timeout=900)
    tool("codex-cli", "used" if r.returncode == 0 else "failed")


def report_all():
    """Mark every hook that did not run, so the job summary lists all of them."""
    gpu = gpu_available()
    for name, (url, env, what) in HOOKS.items():
        if name in REPORT["tools"] or (env and os.environ.get(env)):
            continue
        if name in ("craft-flow", "antigravity-video-skill", "magenta-realtime", "mcp-for-blender", "scenario-skills", "codex-cli"):
            tool(name, "documented", f"{what} - not runnable on CI; see skills/gpu-hooks.md")
        elif not gpu:
            tool(name, "skipped", f"{what} - GPU runner only")
