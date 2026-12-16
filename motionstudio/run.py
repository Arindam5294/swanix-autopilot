#!/usr/bin/env python3
"""Motion Studio: one prompt -> finished MP4.

  python motionstudio/run.py --prompt "How black holes bend time" --engine auto --voice kokoro \
      --aspect 9:16 --duration 30 --music true --captions true --deliver telegram

Steps: storyboard (Gemini -> Groq -> OpenRouter -> demo) -> Excalidraw export -> voice per scene (Kokoro -> edge-tts)
-> auto-editor trim -> scene lengths = voice lengths -> render (chosen engine; any failure falls back to Remotion)
-> captions (WhisperX -> faster-whisper -> script timing) -> music (generated bed / audio_url via Spleeter / GPU hooks)
-> ffmpeg mix -> deliver. Outputs land in motionstudio/out/ (uploaded as the Actions artifact)."""
import argparse, json, os, pathlib, shutil, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from util import MS, ROOT, WORK, OUT, SIZES, REPORT, log, tool, save_json, duration  # noqa: E402
import plan as planner, tts, audio, captions, storyboard, deliver, gpu_hooks  # noqa: E402
import engines  # noqa: E402


def b(v):
    return str(v).lower() in ("1", "true", "yes", "on")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prompt", default="Explain how black holes bend time")
    ap.add_argument("--engine", default="auto", choices=["auto", *planner.ENGINES])
    ap.add_argument("--voice", default="kokoro", choices=["kokoro", "edge-tts", "none"])
    ap.add_argument("--aspect", default="9:16", choices=list(SIZES))
    ap.add_argument("--duration", type=float, default=30)
    ap.add_argument("--music", default="true")
    ap.add_argument("--captions", default="true")
    ap.add_argument("--deliver", default="telegram", choices=["telegram", "artifact", "release"])
    ap.add_argument("--audio_url", default="")
    ap.add_argument("--plan", default="", help="use this plan JSON instead of calling an LLM")
    a = ap.parse_args(argv)

    t0 = time.time()
    shutil.rmtree(WORK, ignore_errors=True); WORK.mkdir(parents=True)
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*"):
        old.unlink() if old.is_file() else shutil.rmtree(old)
    w, h = SIZES[a.aspect]
    seconds = max(5.0, min(180.0, a.duration))

    # 1. storyboard
    if a.plan:
        p = planner.normalize(json.loads(pathlib.Path(a.plan).read_text()), a.aspect, seconds,
                              a.engine if a.engine != "auto" else "remotion")
        p["planned_by"] = "file"
    else:
        p = planner.write(a.prompt, a.aspect, seconds, a.engine)
    log(f"plan: {len(p['scenes'])} scenes, engine {p['engine']}, by {p.get('planned_by')}")
    storyboard.export(p, OUT / "storyboard.excalidraw")
    REPORT["steps"].append("plan")

    # 2. voice per scene, trimmed, scene length = voice length (+ breath)
    used = tts.voice_scenes(p, WORK, a.voice)
    if used:
        trimmer = set()
        for s in p["scenes"]:
            trimmer.add(audio.trim(s["_vo"]))
            s["_vo_len"] = duration(s["_vo"])
            s["duration"] = round(max(s["_vo_len"] + 0.55, 1.8), 3)
        tool("auto-editor", "used" if "auto-editor" in trimmer else "fallback", ",".join(sorted(trimmer)))
    else:
        tool("auto-editor", "skipped", "no voice")
    total = sum(s["duration"] for s in p["scenes"])
    log(f"timeline: {total:.1f}s")

    # 3. render visuals (fallback to Remotion on any failure, with a clear log line)
    raw = WORK / "visual.mp4"
    eng = p["engine"]
    try:
        engines.get(eng).render(p, raw, WORK)
    except Exception as e:
        if eng == "remotion":
            raise
        msg = str(e)
        log(f"ENGINE FALLBACK: {eng} failed ({msg[:300]}). Rendering with Remotion instead.")
        tool(eng, "failed -> remotion", msg[:200])
        REPORT["fallback"] = {"from": eng, "reason": msg[:300]}
        eng = "remotion"
        engines.get("remotion").render(p, raw, WORK)
    p["rendered_with"] = eng

    # 4. audio + captions
    voice = audio.concat_voice(p, WORK) if used else None
    ass = None
    if b(a.captions) and voice:
        words = captions.words_for(voice, p)
        srt, ass = captions.write(words, OUT / "captions.srt", WORK / "captions.ass", w, h)
    music = None
    if a.audio_url:
        try:
            music = audio.from_url(a.audio_url, WORK, total)
        except Exception as e:
            log("audio_url failed, using generated bed:", str(e)[:200])
    if not music and b(a.music):
        music = gpu_hooks.stable_audio(f"{p.get('music_mood', 'upbeat')} instrumental background", total + 2, str(WORK / "sa.wav")) \
            or audio.music_bed(total + 1, WORK / "music.wav", p.get("music_mood", "upbeat"))
        tool("music bed", "used", "generated (stable-audio-tools on GPU runners)")
    gpu_hooks.comfyui(a.prompt)
    gpu_hooks.report_all()

    final = OUT / "motion-studio.mp4"
    audio.mix(str(raw), voice, music, str(ass) if ass else None, str(final), fonts_dir=str(ROOT / "botbeat" / "fonts"))
    save_json(OUT / "plan.json", {k: v for k, v in p.items() if not k.startswith("_")} | {"scenes": [{k: v for k, v in s.items() if not k.startswith("_")} for s in p["scenes"]]})
    mb = final.stat().st_size / 1e6
    REPORT.update({"prompt": a.prompt, "engine": eng, "seconds": round(duration(str(final)), 2), "size_mb": round(mb, 2),
                   "elapsed_s": round(time.time() - t0, 1), "planned_by": p.get("planned_by")})
    save_json(OUT / "report.json", REPORT)
    log(f"done: {final} ({mb:.1f} MB, {REPORT['seconds']}s) in {REPORT['elapsed_s']}s")

    # 5. deliver
    cap = f"🎬 {p.get('title', a.prompt)[:120]}\nengine: {eng} · voice: {','.join(sorted(used or ['none']))} · {REPORT['seconds']}s"
    if a.deliver == "telegram" or os.environ.get("MS_ALWAYS_TELEGRAM") == "1":
        deliver.telegram(str(final), cap)
    if a.deliver == "release":
        deliver.release(str(final), [str(OUT / "plan.json"), str(OUT / "storyboard.excalidraw")], p.get("title", a.prompt))
    summary(p, eng)
    return final


def summary(p, eng):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    lines = [f"## 🎬 Motion Studio", f"**{p.get('title')}** · engine `{eng}` · {REPORT.get('seconds')}s · {REPORT.get('size_mb')} MB · planned by `{p.get('planned_by')}`", ""]
    if REPORT.get("fallback"):
        lines.append(f"> ⚠️ `{REPORT['fallback']['from']}` failed, rendered with Remotion: {REPORT['fallback']['reason'][:200]}\n")
    lines += ["| tool | status | note |", "|---|---|---|"]
    lines += [f"| {k} | {v['status']} | {v['note'][:120].replace('|', '/')} |" for k, v in REPORT["tools"].items()]
    lines += ["", "| # | type | sec | narration |", "|---|---|---|---|"]
    lines += [f"| {i + 1} | {s['type']} | {s['duration']:.1f} | {s['narration'][:90].replace('|', '/')} |" for i, s in enumerate(p["scenes"])]
    text = "\n".join(lines)
    if path:
        with open(path, "a") as f:
            f.write(text + "\n")
    else:
        print(text)


if __name__ == "__main__":
    main()
