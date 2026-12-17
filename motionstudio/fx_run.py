#!/usr/bin/env python3
"""Motion Studio FX: JSON brief -> MP4 with real physics, particles, shader backgrounds, film post and SFX.
CPU only, free, no paid APIs, no AI imagery, no generated music.

  python motionstudio/fx_run.py --brief motionstudio/examples/fx_demo.json
  python motionstudio/fx_run.py --brief '{"engine":"blender","duration":3,"physics":[{"type":"shatter","at":0.8}]}'

Engines: "fx" (default; Remotion + three.js: Rapier physics, three.quarks particles, shader backgrounds,
pmndrs postprocessing) and "blender" (opt-in, slow: Blender headless + Cycles CPU + Bullet rigid bodies).
SFX (Tone.js offline: whoosh, hit, click, impact, riser, shatter) are added only when the brief says
"sfx": true (all cues), "sfx": "impacts" (physics hits only) or gives an explicit list.
Outputs in motionstudio/out/fx/: motion-fx.mp4, fx.json, sfx.json, credits.txt, report.json.
"""
import argparse, json, os, pathlib, shutil, subprocess, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from util import MS, log, tool, REPORT, save_json, duration  # noqa: E402

SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}
PHYSICS = ("shatter", "collapse", "crates", "debris")
PARTICLES = ("fire", "sparks", "smoke", "magic")
SHADERS = ("aurora", "gradient", "glitch", "plasma", "grid")
SFX_KINDS = ("whoosh", "hit", "click", "impact", "riser", "shatter")
IMPACT_SFX = {"shatter": "shatter", "collapse": "impact", "crates": "hit", "debris": "impact"}


def load_brief(s):
    s = (s or "").strip()
    if s and not s.startswith("{") and pathlib.Path(s).exists():
        s = pathlib.Path(s).read_text()
    return json.loads(s or "{}")


def validate(fx):
    """Drop unknown presets with a warning instead of failing the whole render."""
    fx.setdefault("fps", 30); fx.setdefault("duration", 8); fx.setdefault("seed", 7)
    fx["size"] = list(SIZES.get(fx.get("aspect", "9:16"), SIZES["9:16"])) if "size" not in fx else fx["size"]
    for k, allowed, key in (("physics", PHYSICS, "type"), ("particles", PARTICLES, "preset")):
        keep = []
        for x in fx.get(k, []) or []:
            (keep.append(x) if x.get(key) in allowed else log(f"warning: unknown {k} {key} {x.get(key)!r}; allowed: {', '.join(allowed)}"))
        fx[k] = keep
    bg = fx.get("background")
    if isinstance(bg, str):
        fx["background"] = bg = {"shader": bg}
    if bg and bg.get("shader") not in SHADERS:
        log(f"warning: unknown shader {bg.get('shader')!r}; using aurora. Allowed: {', '.join(SHADERS)}")
        bg["shader"] = "aurora"
    # camera shake on every physics hit unless the brief sets its own
    if "shakes" not in fx:
        fx["shakes"] = [{"t": p.get("at", 1), "amount": 0.35 if p["type"] in ("shatter", "collapse", "debris") else 0.15} for p in fx["physics"]]
    return fx


def sfx_events(fx):
    """Cue list from the brief: explicit list, or derived from physics hits, camera moves and titles."""
    mode = fx.get("sfx", False)
    if isinstance(mode, list):
        return [e for e in mode if e.get("kind") in SFX_KINDS]
    if not mode:
        return []
    ev = [{"t": p.get("at", 1), "kind": IMPACT_SFX[p["type"]], "gain": 0.95} for p in fx["physics"]]
    for p in fx["physics"]:
        if p["type"] == "crates":  # each crate lands ~1 s after release
            ev += [{"t": p.get("at", 1) + 0.95 + i * p.get("every", 0.18), "kind": "hit", "gain": 0.45} for i in range(min(p.get("count", 8), 6))]
    for s in fx["particles"]:
        if s["preset"] == "sparks" and s.get("burst"):
            ev.append({"t": s.get("start", 0), "kind": "click", "gain": 0.5})
    if mode != "impacts":
        cams = fx.get("camera") or []
        for a, b in zip(cams, cams[1:]):
            dist = sum((x - y) ** 2 for x, y in zip(a["pos"], b["pos"])) ** 0.5
            if dist > 2.5 and b["t"] - a["t"] < 2.5:
                ev.append({"t": max(0, a["t"] + (b["t"] - a["t"]) * 0.35), "kind": "whoosh", "gain": 0.7})
        ev += [{"t": t["at"], "kind": "click", "gain": 0.4} for t in fx.get("titles", [])]
        hits = sorted(p.get("at", 1) for p in fx["physics"])
        if hits and hits[0] >= 1.8:
            ev.append({"t": hits[0] - 1.6, "kind": "riser", "dur": 1.55, "gain": 0.6})
    return sorted(ev, key=lambda e: e["t"])


def remotion_env():
    return {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}


def render_fx(fx, out, work):
    web = MS / "web"
    props = work / "fx_props.json"; props.write_text(json.dumps({"fx": fx}))
    conc = str(fx.get("concurrency") or max(1, (os.cpu_count() or 2)))
    cmd = ["npx", "remotion", "render", "src/index.jsx", "FX", str(out), f"--props={props}", "--gl=swangle", f"--concurrency={conc}",
           "--codec=h264", "--crf=17", "--x264-preset=medium", "--pixel-format=yuv420p", "--log=info", "--timeout=300000"]
    if fx.get("scale"):
        cmd.append(f"--scale={fx['scale']}")
    log("$ " + " ".join(cmd)[:300])
    p = subprocess.run(cmd, cwd=web, env=remotion_env(), capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError("remotion FX render failed: " + (p.stdout + p.stderr)[-2500:])
    return out


def render_blender(fx, out, work):
    exe = shutil.which("blender")
    if not exe:
        raise RuntimeError("blender not found (the workflow installs it only when engine=blender)")
    frames = work / "blender_frames"; shutil.rmtree(frames, ignore_errors=True); frames.mkdir(parents=True)
    spec = work / "blender_spec.json"; spec.write_text(json.dumps(fx))
    cmd = [exe, "-b", "--factory-startup", "-noaudio", "-P", str(MS / "blender" / "scene.py"), "--", str(spec), str(frames)]
    log("$ " + " ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=3 * 3600)
    if p.returncode or "BLENDER_DONE" not in p.stdout:
        raise RuntimeError("blender render failed: " + (p.stdout + p.stderr)[-2500:])
    fps = fx.get("blender", {}).get("fps", 24)
    W, H = fx["size"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(frames / "f_%04d.png"),
                    "-vf", f"scale={W}:{H}:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-crf", "17", "-r", str(fps), str(out)], check=True)
    return out


def render_sfx(events, seconds, path, seed):
    spec = path.with_suffix(".json")
    spec.write_text(json.dumps({"duration": seconds, "sampleRate": 44100, "seed": seed, "events": events}))
    p = subprocess.run(["node", "sfx/render_sfx.mjs", str(spec), str(path)], cwd=MS / "web", env=remotion_env(), capture_output=True, text=True, timeout=900)
    if p.returncode:
        raise RuntimeError("Tone.js SFX render failed: " + (p.stdout + p.stderr)[-1500:])
    return path


def mix(video, music, sfx, out, seconds):
    """Music bed (licensed recording) under the SFX; loudness-normalised. Video stream copied."""
    ins, filt, labels = ["-i", str(video)], [], []
    if music:
        ins += ["-i", str(music)]; i = len(ins) // 2 - 1
        filt.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{seconds:.3f},afade=t=in:d=0.3,afade=t=out:st={max(0, seconds - 1.2):.3f}:d=1.2,volume=0.55[mu]"); labels.append("[mu]")
    if sfx:
        ins += ["-i", str(sfx)]; i = len(ins) // 2 - 1
        filt.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.9[fx]"); labels.append("[fx]")
    if not labels:
        shutil.copy(video, out); return out
    filt.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:normalize=0,alimiter=limit=0.89,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex", ";".join(filt), "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{seconds:.3f}", "-movflags", "+faststart", str(out)], check=True)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--brief", default=str(MS / "examples" / "fx_demo.json"), help="FX JSON (string or path)")
    ap.add_argument("--engine", default="", help="override the brief: fx | blender")
    ap.add_argument("--out", default=str(MS / "out" / "fx"))
    a = ap.parse_args(argv)
    t0 = time.time()
    fx = validate(load_brief(a.brief))
    engine = a.engine or fx.get("engine", "fx")
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(os.environ.get("MS_WORK", "/tmp/motionstudio")) / "fx"
    shutil.rmtree(work, ignore_errors=True); work.mkdir(parents=True)
    save_json(out / "fx.json", fx)
    credits = ["Made with Motion Studio FX (swanix-autopilot/motionstudio). All imagery is generated in code; no AI imagery."]

    raw = work / "picture.mp4"
    if engine == "blender":
        render_blender(fx, raw, work)
        tool("blender (Cycles CPU)", "used", f"{fx.get('blender', {}).get('samples', 24)} spp, Bullet rigid bodies")
    else:
        render_fx(fx, raw, work)
        tool("rapier physics", "used" if fx["physics"] else "unused", ", ".join(p["type"] for p in fx["physics"]))
        tool("three.quarks particles", "used" if fx["particles"] else "unused", ", ".join(p["preset"] for p in fx["particles"]))
        tool("shader background", "used" if fx.get("background") else "unused", (fx.get("background") or {}).get("shader", ""))
        tool("pmndrs postprocessing", "used", ", ".join(k for k, v in (fx.get("post") or {"bloom": 1}).items() if v))
    seconds = duration(str(raw))

    music, sfx = None, None
    if str(fx.get("music", "none")).lower() not in ("", "none", "off", "false"):
        try:
            from cinema import music as musiclib
            music, mcredit = musiclib.fetch(fx["music"], work, fx.get("mood", "party"))
            credits.append("Music: " + mcredit); tool("music", "used", mcredit.splitlines()[0])
        except Exception as e:
            tool("music", "failed", str(e)[:150])
    events = sfx_events(fx)
    save_json(out / "sfx.json", events)
    if events:
        try:
            sfx = render_sfx(events, seconds, work / "sfx.wav", fx["seed"])
            credits.append("Sound effects: synthesised in code with Tone.js (MIT). No generated music.")
            tool("tone.js sfx", "used", f"{len(events)} cues: " + ", ".join(sorted({e['kind'] for e in events})))
        except Exception as e:
            tool("tone.js sfx", "failed", str(e)[:200])
    else:
        tool("tone.js sfx", "off", 'set "sfx": true or "impacts" in the brief')

    final = out / "motion-fx.mp4"
    mix(raw, music, sfx, final, seconds)
    (out / "credits.txt").write_text("\n\n".join(credits) + "\n")
    REPORT.update({"engine": engine, "seconds": round(duration(str(final)), 2), "size_mb": round(final.stat().st_size / 1e6, 2), "elapsed_s": round(time.time() - t0, 1)})
    save_json(out / "report.json", REPORT)
    log(f"done: {final} ({REPORT['seconds']} s, {REPORT['size_mb']} MB) in {REPORT['elapsed_s']} s")
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a") as f:
            f.write(f"## Motion Studio FX\nengine `{engine}` · {REPORT['seconds']} s · {REPORT['size_mb']} MB · {REPORT['elapsed_s']} s\n\n| tool | status | note |\n|---|---|---|\n")
            f.writelines(f"| {k} | {v['status']} | {v['note'][:140].replace('|', '/')} |\n" for k, v in REPORT["tools"].items())
    return final


if __name__ == "__main__":
    main()
