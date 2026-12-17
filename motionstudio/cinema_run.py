#!/usr/bin/env python3
"""Motion Cinema: brief or JSON script -> animated character film (MP4), CPU only, zero paid APIs.

  python motionstudio/cinema_run.py --brief "In this town, everybody is partying except me. Kyunki mera GATE hai bhai" \
      --style blocky --aspect 9:16 --duration 14 --voiceover true --tts edge-tts --music auto

Pipeline: design system (palette/look/grammar) -> script lines -> voice (your file/URL, or opt-in free TTS)
-> music (licensed recording, beat grid) -> director (shot list on the beat) -> lip-sync bake -> Remotion +
three.js render (motion blur, DoF, bloom, flare, light leak, film look) -> music edit + ducking -> MP4.
Outputs in motionstudio/out/cinema/: motion-cinema.mp4, film.json, shotlist.md, design.json, credits.txt, report.json.
"""
import argparse, json, os, pathlib, shutil, subprocess, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from util import MS, log, tool, REPORT, save_json, duration, gpu_available  # noqa: E402
from cinema import director, design as designlib, voice as vo, music as musiclib, finish  # noqa: E402
import gpu_hooks  # noqa: E402

SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
# standard: camera motion blur (screen-space reprojection) + 2x MSAA; high: + per-shot shutter samples for
# object motion blur and 4x MSAA (about 3x slower); draft: half resolution, lanczos upscale.
QUALITY = {"draft": {"scale": 0.5, "msaa": 0, "objectBlur": False}, "standard": {"scale": 1.0, "msaa": 2, "objectBlur": False},
           "high": {"scale": 1.0, "msaa": 4, "objectBlur": True}}


def b(v):
    return str(v).lower() in ("1", "true", "yes", "on")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--brief", default="In this town, everybody is partying... except me. Kyunki mera GATE hai bhai.")
    ap.add_argument("--style", default="blocky", choices=["blocky", "cartoon", "papercraft"])
    ap.add_argument("--aspect", default="9:16", choices=list(SIZES))
    ap.add_argument("--duration", type=float, default=0, help="target seconds (0 = follow the script/voice)")
    ap.add_argument("--voiceover", default="true")
    ap.add_argument("--voice_url", default="", help="your own voice recording (URL or path); used instead of TTS")
    ap.add_argument("--tts", default="edge-tts", choices=["edge-tts", "kokoro", "chatterbox", "none"], help="opt-in free TTS when no voice file is given")
    ap.add_argument("--music", default="auto", help="none | auto | catalog key | URL | path (licensed recordings only)")
    ap.add_argument("--look", default="auto", help="auto or a film look: " + ", ".join(designlib.LOOKS))
    ap.add_argument("--quality", default="standard", choices=list(QUALITY))
    ap.add_argument("--interp", default="none", choices=["none", "rife", "cpu"], help="60 fps: RIFE on GPU runners, ffmpeg minterpolate on CPU (slow)")
    ap.add_argument("--frames", default="", help="render only a frame range, e.g. 0-90 (testing)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--plan_only", action="store_true", help="write film.json / shotlist.md and stop (no render)")
    ap.add_argument("--stage", default="all", choices=["all", "plan", "segment", "finish"],
                    help="split render for CI: plan (voice, music, shots + segments.json) -> segment (one frame range, "
                         "parallel jobs) -> finish (concat + upscale + mux). all = everything in one process")
    ap.add_argument("--segments", type=int, default=4, help="number of render segments written by --stage plan")
    ap.add_argument("--seg", type=int, default=0, help="segment index for --stage segment")
    ap.add_argument("--out", default=str(MS / "out" / "cinema"))
    a = ap.parse_args(argv)

    t0 = time.time()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    if a.stage == "segment":
        return render_segment(a, out)
    if a.stage == "finish":
        return finish_film(a, out, t0)
    for f in out.glob("*"):
        f.unlink() if f.is_file() else shutil.rmtree(f)
    work = pathlib.Path(os.environ.get("MS_WORK", "/tmp/motionstudio")) / "cinema"
    shutil.rmtree(work, ignore_errors=True); work.mkdir(parents=True)
    W, H = SIZES[a.aspect]
    q = QUALITY[a.quality]
    credits = ["Made with Motion Cinema (swanix-autopilot/motionstudio). Characters, sets and textures are generated in code; no AI imagery."]

    # 1. design system first
    d = designlib.pick(a.brief, a.style, a.look)
    log(f"design system: {d['name']} (look {d['look']}, grammar: {d['grammar']})")
    tool("design system (open-design workflow)", "used", d["name"])

    # 2. script
    script = director.parse(a.brief)
    log(f"script: {script['kind']} with {len(script['lines'])} lines")

    # 3. voice
    voice_track, used = None, set()
    if b(a.voiceover):
        if a.voice_url:
            uv = vo.fetch_user_audio(a.voice_url, work)
            vo.assign_user_audio(script["lines"], uv)
            for l in script["lines"]:
                l["vo_len"] = l["end"] - l["start"]
            used.add("user audio")
            tool("voiceover", "used", "user-supplied recording")
        elif a.tts != "none":
            if a.tts == "chatterbox":
                tool("chatterbox", "skipped" if not gpu_available() else "available", "opt-in, GPU runner only; using edge-tts")
            used = vo.synth_lines(script["lines"], work, a.tts, log)
            tool("voiceover", "used" if used else "failed", f"opt-in TTS: {','.join(sorted(used)) or 'none'}")
    else:
        tool("voiceover", "skipped", "voiceover=false")

    # 4. music (licensed recordings only) + beat grid
    mood = d.get("music_mood", "party")
    mpath, mcredit, minfo, moff = None, "", None, 0.0
    try:
        mpath, mcredit = musiclib.fetch(a.music, work, mood)
    except Exception as e:
        log("music unavailable, continuing without:", str(e)[:200])
        tool("music", "failed", str(e)[:150])
    if mpath:
        need = max(a.duration or 0, 15)
        moff, minfo = finish.pick_section(mpath, need)
        credits.append("Music: " + mcredit)
        tool("music", "used", mcredit.splitlines()[0] + (f" · {minfo['bpm']} BPM" if minfo else ""))
    else:
        tool("music", "skipped", "none (no generated music by design)")

    # 5. direct
    opts = {"style": a.style, "aspect": a.aspect, "duration": a.duration, "seed": a.seed, "brief": a.brief, "design": d}
    plan = director.plan(script, opts, d, minfo)
    fps = 30
    film = {"fps": fps, "aspect": a.aspect, "style": a.style, "look": d["look"], "design": d,
            "bpm": (minfo or {}).get("bpm", 112), "beatOffset": -((minfo or {}).get("zero", 0.0)),
            "characters": plan["characters"], "shots": plan["shots"], "titles": plan["titles"], "doodles": plan["doodles"],
            "captions": plan["captions"], "lines": [{k: l[k] for k in ("text", "speaker", "start", "end") if k in l} for l in script["lines"]]}
    if a.aspect == "16:9":
        film["letterbox"] = 2.0
    if q["scale"] != 1:
        film["size"] = [int(W * q["scale"]) // 2 * 2, int(H * q["scale"]) // 2 * 2]
    film["msaa"], film["objectBlur"] = q["msaa"], q["objectBlur"]
    total = plan["end"]
    # FX layer from a JSON brief: "fx" applies to every shot, "shot_fx": {"<shot index>": {...}} to one shot
    # (indices as in shotlist.md). Same keys as fx_run.py: physics, particles, background.
    if script.get("kind") == "json" or script.get("fx") or script.get("shot_fx"):
        for i, s in enumerate(film["shots"]):
            spec = {**(script.get("fx") or {}), **((script.get("shot_fx") or {}).get(str(i)) or {})}
            if spec:
                s["fx"] = {k: spec[k] for k in ("physics", "particles", "background", "seed") if k in spec}
        if any("fx" in s for s in film["shots"]):
            tool("fx layer (rapier / three.quarks / shaders)", "used", f"{sum('fx' in s for s in film['shots'])} shots")

    # 6. voice track + lip-sync bake
    if used and "user audio" not in used:
        voice_track = vo.build_track(script["lines"], total, work)
    elif "user audio" in used:
        voice_track = str(work / "user_voice.wav")
    if voice_track:
        film["mouth"] = vo.bake_mouth(voice_track, int(round(total * fps)) + 1, fps)
        tool("lip-sync", "used", "amplitude + spectral viseme bake, per frame")
    if a.frames:
        film["frames"] = a.frames
    save_json(out / "film.json", film)
    save_json(out / "design.json", d)
    (out / "shotlist.md").write_text(shotlist(film))
    if a.plan_only:
        log("plan only: " + str(out / "film.json"))
        return out / "film.json"
    state = {"voice_track": voice_track, "used": sorted(used), "mpath": mpath and str(mpath), "moff": moff, "total": total,
             "credits": credits, "W": W, "H": H, "scale": q["scale"], "interp": a.interp, "seed": a.seed, "sfx": script.get("sfx"),
             "brief": a.brief, "style": a.style, "aspect": a.aspect, "design": d["name"], "look": d["look"], "work": str(work),
             "report_tools": REPORT.get("tools", {})}
    if a.stage == "plan":
        save_json(out / "state.json", state)
        segs = segments(film, a.segments)
        save_json(out / "segments.json", segs)
        log(f"plan: {len(film['shots'])} shots, {len(segs)} segments -> {out / 'segments.json'}")
        return out / "film.json"

    # 7. render
    raw = work / "picture.mp4"
    finish.render(film, MS / "web", raw, work, log=log)
    tool("three.js + Remotion (cinema)", "used", f"{len(film['shots'])} shots, style {a.style}")
    return post_render(a, out, film, state, raw, t0)


def segments(film, n):
    """Split the film into <= n frame ranges, cutting on shot boundaries so no shot straddles two jobs."""
    fps = film["fps"]
    total = max(1, round(max(s["start"] + s["dur"] for s in film["shots"]) * fps))
    cuts = sorted({round(s["start"] * fps) for s in film["shots"]} - {0})
    n = max(1, min(n, len(cuts) + 1))
    chosen = []
    for k in range(1, n):
        want = total * k / n
        c = min((c for c in cuts if c not in chosen and (not chosen or c > chosen[-1])), key=lambda c: abs(c - want), default=None)
        if c is not None:
            chosen.append(c)
    edges = [0] + chosen + [total]
    return [{"seg": i, "frames": f"{a}-{b - 1}"} for i, (a, b) in enumerate(zip(edges, edges[1:])) if b > a]


def render_segment(a, out):
    film = json.loads((out / "film.json").read_text())
    seg = next(s for s in json.loads((out / "segments.json").read_text()) if s["seg"] == a.seg)
    film["frames"] = seg["frames"]
    work = pathlib.Path(os.environ.get("MS_WORK", "/tmp/motionstudio")) / f"cinema_seg{a.seg}"
    work.mkdir(parents=True, exist_ok=True)
    dst = out / f"seg_{a.seg:02d}.mp4"
    finish.render(film, MS / "web", dst, work, log=log)
    log(f"segment {a.seg}: frames {seg['frames']} -> {dst}")
    return dst


def finish_film(a, out, t0):
    film = json.loads((out / "film.json").read_text())
    state = json.loads((out / "state.json").read_text())
    REPORT.setdefault("tools", {}).update(state.get("report_tools", {}))
    work = pathlib.Path(state["work"]); work.mkdir(parents=True, exist_ok=True)
    segs = sorted(out.glob("seg_*.mp4"))
    want = len(json.loads((out / "segments.json").read_text()))
    if len(segs) != want:
        raise RuntimeError(f"finish: {len(segs)} of {want} segments present")
    lst = work / "segments.txt"; lst.write_text("".join(f"file '{p}'\n" for p in segs))
    raw = work / "picture.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(raw)], check=True)
    tool("three.js + Remotion (cinema)", "used", f"{len(film['shots'])} shots in {len(segs)} parallel segments, style {state['style']}")
    for p in segs:
        p.unlink()
    return post_render(a, out, film, state, raw, t0)


def post_render(a, out, film, state, raw, t0):
    work = pathlib.Path(state["work"]); W, H = state["W"], state["H"]
    voice_track, used, credits, total = state["voice_track"], set(state["used"]), list(state["credits"]), state["total"]
    mpath, moff = state["mpath"], state["moff"]
    q = {"scale": state["scale"]}
    if q["scale"] != 1:
        up = gpu_hooks.realesrgan_upscale(str(raw), str(work / "picture_up.mp4"), W, H) or finish.upscale_cpu(str(raw), str(work / "picture_up.mp4"), W, H)
        tool("upscale", "used", "real-esrgan" if "real-esrgan" in REPORT["tools"] and REPORT["tools"]["real-esrgan"]["status"] == "used" else "lanczos (CPU)")
        raw = pathlib.Path(up)
    if state["interp"] == "rife":
        r = gpu_hooks.rife_interpolate(str(raw), str(work / "picture_60.mp4"))
        if r:
            raw = pathlib.Path(r)
    elif state["interp"] == "cpu":
        raw = pathlib.Path(finish.interpolate_cpu(str(raw), str(work / "picture_60.mp4")))
        tool("frame interpolation", "used", "ffmpeg minterpolate (CPU)")

    # 8. sound + mux
    mus = finish.music_edit(mpath, moff, total, film["shots"], work / "music_edit.wav") if mpath else None
    final = out / "motion-cinema.mp4"
    finish.mux(str(raw), voice_track, mus, str(final))
    if state.get("sfx"):
        add_sfx(film, state["sfx"], final, total, work, state["seed"])
    credits += [f"Voice: {', '.join(sorted(used))} (opt-in TTS)" if used and "user audio" not in used else ("Voice: user recording" if used else "Voice: none")]
    credits += ["Code borrowed/adapted (see motionstudio/README.md#credits): Lemo-Opuscar DoF (MIT), Cinetic rhythm analysis (MIT), Humanoit pose/voice-bake ideas (MIT), anidoodle doodle idea (Apache-2.0), papercraft rules (MIT), EffectCraft effect families (MIT/Apache-2.0), OpenDesign workflow (Apache-2.0)."]
    (out / "credits.txt").write_text("\n\n".join(credits) + "\n")
    for k, (url, lic, what) in gpu_hooks.CINEMA_HOOKS.items():
        if k not in REPORT["tools"]:
            tool(k, "gated", f"{what} ({lic}) - GPU / licensed assets; see README")
    REPORT.update({"brief": state["brief"], "style": state["style"], "aspect": state["aspect"], "seconds": round(duration(str(final)), 2),
                   "size_mb": round(final.stat().st_size / 1e6, 2), "elapsed_s": round(time.time() - t0, 1), "design": state["design"], "look": state["look"]})
    save_json(out / "report.json", REPORT)
    log(f"done: {final} ({REPORT['size_mb']} MB, {REPORT['seconds']} s) in {REPORT['elapsed_s']} s")
    summary(film, credits)
    return final


def add_sfx(film, mode, final, total, work, seed):
    """Tone.js SFX (no music) on cuts / titles / physics hits, mixed under the existing voice + music."""
    import fx_run
    if isinstance(mode, list):
        ev = mode
    else:
        ev = []
        for s in film["shots"]:
            for p in (s.get("fx") or {}).get("physics", []):
                ev.append({"t": s["start"] + p.get("at", 1), "kind": fx_run.IMPACT_SFX.get(p.get("type"), "impact"), "gain": 0.9})
            if mode != "impacts" and s["start"] > 0 and ("whipIn" in s["camera"] or s.get("flashIn")):
                ev.append({"t": max(0, s["start"] - 0.2), "kind": "whoosh", "gain": 0.6})
        if mode != "impacts":
            ev += [{"t": t.get("at", 0), "kind": "click", "gain": 0.35} for t in film.get("titles", [])]
    if not ev:
        tool("tone.js sfx", "off", "no cues found"); return
    try:
        wav = fx_run.render_sfx(sorted(ev, key=lambda e: e["t"]), total, work / "sfx.wav", seed)
        tmp = final.with_suffix(".sfx.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(final), "-i", str(wav), "-filter_complex",
                        "[0:a][1:a]amix=inputs=2:duration=first:normalize=0:weights=1 0.45,alimiter=limit=0.89[a]",
                        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", str(tmp)], check=True)
        tmp.replace(final)
        tool("tone.js sfx", "used", f"{len(ev)} cues")
    except Exception as e:
        tool("tone.js sfx", "failed", str(e)[:200])


def shotlist(film):
    rows = ["| # | t | dur | set | camera | lens/focus | grade | notes |", "|---|---|---|---|---|---|---|---|"]
    for i, s in enumerate(film["shots"]):
        c = s["camera"]
        extra = [k for k in ("whipIn", "whipOut", "punch") if k in c] + [k for k in ("flashIn", "fadeIn", "fadeOut") if s.get(k)]
        rows.append(f"| {i + 1} | {s['start']:.2f} | {s['dur']:.2f} | {s['set']} | {c['move']}{' +handheld' if c.get('shake') else ''} | f{s.get('aperture', 0)} {('rack' if s.get('focus', {}).get('to') else '')} | {s.get('look', film['look'])} | {' '.join(extra)} |")
    lines = "\n".join(f"- {l['start']:.2f}-{l['end']:.2f} **{l['speaker']}**: {l['text']}" for l in film["lines"])
    return f"# Shot list\n\nDesign: {film['design']['name']} · look {film['look']} · {film['bpm']} BPM\n\n" + "\n".join(rows) + "\n\n## Lines\n" + lines + "\n"


def summary(film, credits):
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    text = ["## 🎬 Motion Cinema", f"style `{film['style']}` · design `{film['design']['name']}` · look `{film['look']}` · {REPORT.get('seconds')} s · {REPORT.get('size_mb')} MB · {REPORT.get('elapsed_s')} s to make", "",
            shotlist(film), "| tool | status | note |", "|---|---|---|"]
    text += [f"| {k} | {v['status']} | {v['note'][:140].replace('|', '/')} |" for k, v in REPORT["tools"].items()]
    text += ["", "### Credits", "", *["> " + c.replace("\n", " ") for c in credits]]
    s = "\n".join(text)
    if p:
        with open(p, "a") as f:
            f.write(s + "\n")
    else:
        print(s)


if __name__ == "__main__":
    main()
