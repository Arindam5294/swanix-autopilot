"""Small shared helpers for Motion Studio (paths, logging, subprocess, ffprobe). Never prints secrets."""
import json, os, pathlib, shutil, subprocess, sys, time

MS = pathlib.Path(__file__).resolve().parent          # motionstudio/
ROOT = MS.parent                                      # repo root
WORK = pathlib.Path(os.environ.get("MS_WORK", "/tmp/motionstudio"))
OUT = pathlib.Path(os.environ.get("MS_OUT", str(MS / "out")))
SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
REPORT = {"steps": [], "tools": {}}
_T0 = time.time()
SECRET_ENVS = ("TELEGRAM_BOT_TOKEN", "GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "PEXELS_API_KEY",
               "PIXABAY_API_KEY", "GH_TOKEN", "GITHUB_TOKEN", "OPENAI_API_KEY", "SCENARIO_API_KEY", "HF_TOKEN")


def scrub(s):
    s = str(s)
    for k in SECRET_ENVS:
        v = os.environ.get(k)
        if v and len(v) > 6:
            s = s.replace(v, "***")
    return s


def log(*a):
    print(f"[{time.time() - _T0:6.1f}s]", scrub(" ".join(str(x) for x in a)), flush=True)


def tool(name, status, note=""):
    """Record what each integrated tool actually did this run (shown in the job summary)."""
    REPORT["tools"][name] = {"status": status, "note": scrub(note)[:300]}
    log(f"tool {name}: {status}" + (f" - {note}" if note else ""))


def run(cmd, cwd=None, env=None, timeout=3600, check=True, quiet=False):
    if not quiet:
        log("$", " ".join(str(c) for c in cmd)[:400])
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, env={**os.environ, **(env or {})},
                       capture_output=True, text=True, timeout=timeout)
    if check and r.returncode:
        raise RuntimeError(scrub(f"{cmd[0]} exited {r.returncode}: {(r.stderr or r.stdout)[-1500:]}"))
    return r


def have(cmd):
    return shutil.which(cmd) is not None


def duration(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], quiet=True)
    return float(r.stdout.strip() or 0)


def silence(path, secs, rate=24000):
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"anullsrc=r={rate}:cl=mono", "-t", f"{secs:.3f}", path], quiet=True)


def save_json(path, obj):
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False))


def gpu_available():
    if os.environ.get("MS_RUNNER", "ubuntu-latest") != "self-hosted-gpu":
        return False
    try:
        return subprocess.run(["nvidia-smi"], capture_output=True).returncode == 0
    except FileNotFoundError:
        return False
