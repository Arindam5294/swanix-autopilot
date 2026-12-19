# Motion Human — handoff (script-driven realistic humans)

Repo `Arindam5294/swanix-autopilot`, branch `main`. Everything here is **opt-in**; existing defaults (edge-tts, three.js
cinema, shatter, Motion Studio/Cinema/FX workflows) are untouched.

| Stage | State | Commit / CI |
|---|---|---|
| A — one natural walk (retarget, foot lock, framing) | **Done** | `cfd8ee4` · CI run `50443789997` **success**, ~59 min wall, 10 chunks of 12 frames 27–57 min each, Cycles 1080p 24 fps 120 f 64 spp + OIDN |
| B — spec schema, validator, action library, character/outfit choice | **Partial**: schema + validator + action map + camera-safety check done; multi-shot renderer, outfit colour override, set builder, most action takes NOT done | `2b71506`, `e4c5a38` |
| C — director (prompt -> script.md + spec.json) | **Partial**: LLM (studio/llm.py) + rule-based fallback + validation + review workflow done; render hand-off waits on B | `2b71506`, `e4c5a38` · director run `50444680280` success (Groq gpt-oss-120b; Gemini model 404 in llm.py chain, OpenRouter key absent) |

## File map
- `motionstudio/blender/human.py` — MakeHuman CC0 body/proxies/rig builder, CMU BVH retarget, foot lock.
- `motionstudio/blender/human_shot.py` — one shot: build, retarget, ground, foot lock, set, lights, camera, render. `--measure 1` = QA only (foot slide, framing, camera safety) and exit; `--every N` for quick contact sheets.
- `motionstudio/human_run.py`, `.github/workflows/motion-human.yml` — CI stages (prep/stills/render chunks/encode).
- `motionstudio/examples/human_walk.json` — Stage A brief (CMU 07_06). `human_test.json` — old brief (39_11), kept.
- `motionstudio/human/actions.json` — action -> CMU takes (`vetted` flag + `fallback`).
- `motionstudio/human/spec.py` — Stage B schema (docstring), `validate()`, `to_markdown()`; allowed outfits/hair/skins/sets.
- `motionstudio/human/director.py` — Stage C director; `.github/workflows/motion-human-director.yml` — prompt -> artifact.

## Stage A — what changed (and why the old walk looked "crippled")
1. Clip: 39_11 ("walk, turn around, walk back": hand on belly, head down) -> **07_06** "walk" (upright, 1.24 m/s, symmetric arm swing). Screened 30 CMU walk takes by joint metrics, rendered sheets for 07_01/07_06/08_02/35_02.
2. **Retarget bug**: thigh/upper-arm were aimed by MakeHuman's short first bone (`upperleg01`/`upperarm01`), which is not collinear with the long twist bone -> femur splayed ~17° (stance width 0.29 m, bow-legged) and upper arm ~6° off. Now the whole segment (joint -> next joint) is aimed: direction error 0°, stance 0.14 m.
3. Neck/head used the BVH zero pose as reference -> head ~13° pitched down. Now spine/neck/head are relative to the Hahne frame-0 T-pose (`tpose_ref`): head pitch −3°…+0°. `look_up`/`arms_in` hacks set to 0.
4. Short clips are looped: best-matching gait cycle auto-found (07_06: frames 82–222, 1.17 s), root carried forward, 0.15 s cross-fade.
5. Foot lock: heel-then-ball contact pinning with IK (FK foot rotation kept). `arms_out` 5° keeps the swing beside the thigh.
6. Camera: 40 mm, 5.4→4.9 m, height 1.25, aim 0.92 -> full body in frame all 120 frames (body y 0.10–0.86 of frame).
QA (`--measure`): foot slide median 0.07 / 0.40 cm per frame (L/R), p90 0.46 / 2.1 cm (R residual = heel-strike touchdown frames); v5 clip with old code: max 11 cm in the turn. Camera safety: min head distance 4.5 m, no inside-mesh frames.
Known: hands slightly open/splayed; cyclorama edge visible at the end of the walk; no blinks.

## Spec schema (Stage B contract)
See the docstring at the top of `motionstudio/human/spec.py`. Validator rules: only listed actions/sets/outfits/hair/skins
(nearest match or fallback, all fixes reported); distinct set per scene unless `same_place`; every shot has a character
action; talking-to-camera <= 20 % of runtime (excess shots converted to action + voice-over); close-ups never on
locomotion; per-size minimum camera distance (`min_cam_m`, never < 0.35 m); unvetted actions render as their vetted fallback.

## How to run
- Walk: Actions -> **Motion Human** -> brief `motionstudio/examples/human_walk.json`, quality `final`, preview `none`.
- Director: Actions -> **Motion Human Director** -> `prompt`, `review_only` true. Artifact `human-director-<run>` = `spec.json` + `script.md`.
- Local: `blender -b -P motionstudio/blender/human_shot.py -- brief.json assets.json OUT --measure 1` (assets.json from `python3 motionstudio/blender/human_setup.py brief.json`).

## Continuation plan (in order)
1. **Vet actions**: for each action in `actions.json`, render a 10-frame low-sample sheet + `--measure` (head level, trunk upright, stance, no odd holds); pick frame ranges (`start`/`end`); set `vetted: true`. Reject takes that fail. Add `cycle` for locomotion, hold/loop for idle.
2. **Outfit colour override**: in `human.build`, when a character has `colour_hex`, multiply/replace the cloth base colour (keep AO/normal maps). Confirm each outfit label (jacket/hoodie) with a still.
3. **Multi-character + multi-shot renderer** `motionstudio/human/render_spec.py`: per shot build each character (`human.build` with name prefix), retarget its action (blend 0.3 s between consecutive actions of the same character), place by `mark`/`direction`, camera from size/lens/move aimed at `subject`, then run `camera_safety()` and auto-push the camera back until OK; render chunks like `motion-human.yml`; concatenate shots; lay narration (existing free TTS) over the action.
4. **Set builder**: per `set` load its Poly Haven HDRI + a matching CC0 floor texture; mood -> key/fill colour & strength. Props only if CC0 verified (Kenney/Quaternius licence file checked at download).
5. Wire `review_only=false` in the director workflow to call the spec renderer.
6. Demo: 2 scenes, 2 sets, 2 characters (A red jacket walks in + waves; B female blue dress idle -> talks), narration over action, camera-safety `ok`.

## Licences / credits
MakeHuman base mesh, skeleton, weights and system assets: CC0 1.0 (header checked at run time). No MakeHuman/MPFB (AGPL) code.
CMU mocap: "The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217." BVH conversion by B. Hahne (cgspeed). Poly Haven HDRIs/textures: CC0. No AI-generated imagery. Zero paid APIs.
- 2026-12-19: Hand pose done — `mocap.hand_pose` ("relaxed" default in the human pipeline | "none" = legacy finger_curl): fingers curled progressively (≈20/30/20°, pinky > index), thumb tucked toward index + slight flex, small per-character/side variation (human.hand_curl).
