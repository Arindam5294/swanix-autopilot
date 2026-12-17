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


# ---------------------------------------------------------------- Motion Cinema finishing hooks (GPU only)
# Kept out of HOOKS so Motion Studio's job summary is unchanged; motionstudio/cinema_run.py reports them.
CINEMA_HOOKS = {
    "rife": ("https://github.com/hzwer/ECCV2022-RIFE", "MIT", "frame interpolation 30 -> 60 fps"),
    "real-esrgan": ("https://github.com/xinntao/Real-ESRGAN", "BSD-3-Clause", "upscale a reduced-resolution render (realesr-animevideov3)"),
    "humanoit-companion": ("https://github.com/azakhary/humanoit", "MIT code; licensed MetaHuman data", "MetaHuman Speech2Face voice-to-face, NeDO cloth, SAFE-Hair strands"),
}


def rife_interpolate(src, out, fps=60):
    """RIFE (hzwer/ECCV2022-RIFE, MIT) on CUDA. Needs RIFE_DIR = a checkout with its train_log/ weights
    (Practical-RIFE releases). Returns out or None (caller keeps the 30 fps master)."""
    rdir = os.environ.get("RIFE_DIR")
    if not gpu_available():
        return _skip("rife", "GPU runner only (runner=self-hosted-gpu); CPU fallback is ffmpeg minterpolate, opt-in")
    if not rdir or not os.path.exists(os.path.join(rdir, "inference_video.py")):
        return _skip("rife", "set RIFE_DIR to an ECCV2022-RIFE checkout with train_log weights")
    try:
        subprocess.run(["python", "inference_video.py", "--exp=1", f"--video={src}", f"--output={out}", f"--fps={fps}"], cwd=rdir, check=True, timeout=3600)
        tool("rife", "used", f"{fps} fps")
        return out
    except Exception as e:
        return _skip("rife", f"failed: {e}")


def realesrgan_upscale(src, out, w, h):
    """Real-ESRGAN (xinntao/Real-ESRGAN, BSD-3-Clause) realesr-animevideov3 on CUDA via its Python package."""
    if not gpu_available():
        return _skip("real-esrgan", "GPU runner only; CPU fallback is a lanczos upscale")
    try:
        import cv2, numpy as np, torch  # noqa: F401
        from realesrgan import RealESRGANer
        from realesrgan.archs.srvgg_arch import SRVGGNetCompact
        model = SRVGGNetCompact(num_in_ch=3, num_out_ch=3, num_feat=64, num_conv=16, upscale=4, act_type="prelu")
        up = RealESRGANer(scale=4, model_path="https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-animevideov3.pth",
                          model=model, half=True, device="cuda")
        cap = cv2.VideoCapture(src)
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
                                "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            o, _ = up.enhance(fr, outscale=max(w / fr.shape[1], h / fr.shape[0]))
            enc.stdin.write(cv2.resize(o, (w, h), interpolation=cv2.INTER_AREA).tobytes())
        enc.stdin.close(); enc.wait()
        tool("real-esrgan", "used", f"-> {w}x{h}")
        return out
    except Exception as e:
        return _skip("real-esrgan", f"failed: {e}")


# ---------------------------------------------------------------- AI / GPU generators (OFF by default)
# Documented stubs only. Motion Studio's rule is no AI-generated imagery and no generated music by default,
# so none of these is called by any workflow. A hook can only run when ALL of these hold:
#   1. the brief JSON names it, e.g. "ai_hooks": ["mmaudio"]
#   2. the env var MS_ALLOW_AI_HOOKS=1 is set on the runner (never set in the shipped workflows)
#   3. the runner has a CUDA GPU (util.gpu_available) and the tool is installed there by you
# Otherwise ai_hook() records "off" in the job summary and returns None. Licences: check each model's card
# before commercial use (several have non-commercial weights).
AI_HOOKS = {
    "comfyui": ("https://github.com/comfyanonymous/ComfyUI", "GPL-3.0 (app); per-model weights", "node-graph image/video generation server"),
    "wan2.2": ("https://github.com/Wan-Video/Wan2.2", "Apache-2.0 (code + weights)", "text/image-to-video, needs 24 GB+ VRAM for 720p"),
    "ltx-2": ("https://github.com/Lightricks/LTX-2", "LTX-2 Community License (check revenue limits)", "audio+video generation model"),
    "trellis.2": ("https://github.com/microsoft/TRELLIS.2", "MIT (code); check weights", "image-to-3D asset generation"),
    "ace-step": ("https://github.com/ace-step/ACE-Step", "Apache-2.0", "music generation (AI music - never default)"),
    "mmaudio": ("https://github.com/hkchengrex/MMAudio", "MIT (code); weights CC BY-NC 4.0", "video-to-audio foley generation"),
    "chatterbox": ("https://github.com/resemble-ai/chatterbox", "MIT", "expressive TTS / voice cloning"),
}


def ai_hook(name, brief_hooks=()):
    """Gate for the AI generators above. Returns True only when the brief, the env and a GPU all allow it;
    the caller then runs the tool itself. This repo ships no call that passes the gate."""
    if name not in AI_HOOKS:
        return False
    url, lic, what = AI_HOOKS[name]
    if name not in (brief_hooks or ()):
        tool(name, "off", f"{what} ({lic}) - AI generator, off by default")
        return False
    if os.environ.get("MS_ALLOW_AI_HOOKS") != "1":
        tool(name, "off", "named in the brief but MS_ALLOW_AI_HOOKS=1 is not set")
        return False
    if not gpu_available():
        tool(name, "skipped", "needs a CUDA GPU runner")
        return False
    tool(name, "available", f"gate open: install and call {url} on this runner")
    return True
