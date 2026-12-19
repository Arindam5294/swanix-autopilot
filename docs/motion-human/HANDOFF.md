# Motion Human — handoff (script-driven realistic humans)

Repo `Arindam5294/swanix-autopilot`, branch `main`. Everything here is **opt-in**; existing defaults (edge-tts, three.js
cinema, shatter, Motion Studio/Cinema/FX workflows) are untouched.

| Stage | State | Commit / CI |
|---|---|---|
| A — one natural walk (retarget, foot lock, framing) | **Done** | `cfd8ee4` · CI run `50443789997` **success**, ~59 min wall, 10 chunks of 12 frames 27–57 min each, Cycles 1080p 24 fps 120 f 64 spp + OIDN |
| B — spec schema, validator, action library, character/outfit choice | **Done (v1)**: 9/12 actions vetted, outfit colours, character variety, 9 set presets, multi-shot multi-character renderer with camera safety | see "2026-12-19 session" below |
| C — director (prompt -> script.md + spec.json) | **Done**: LLM chain (Gemini fixed) + rule-based fallback + validation; `review_only=false` renders via the Spec Render workflow | director run `50451530299` success with `gemini-3.8-flash` |

## File map
- `motionstudio/blender/human.py` — MakeHuman CC0 body/proxies/rig builder, CMU BVH retarget, foot lock.
- `motionstudio/blender/human_shot.py` — one shot: build, retarget, ground, foot lock, set, lights, camera, render. `--measure 1` = QA only (foot slide, framing, camera safety) and exit; `--every N` for quick contact sheets.
- `motionstudio/human_run.py`, `.github/workflows/swanix-motion-studios.yml (tool=human)` — CI stages (prep/stills/render chunks/encode).
- `motionstudio/examples/human_walk.json` — Stage A brief (CMU 07_06). `human_test.json` — old brief (39_11), kept.
- `motionstudio/human/actions.json` — action -> CMU takes (`vetted` flag + `fallback`).
- `motionstudio/human/spec.py` — Stage B schema (docstring), `validate()`, `to_markdown()`; allowed outfits/hair/skins/sets.
- `motionstudio/human/director.py` — Stage C director; `.github/workflows/swanix-motion-studios.yml (tool=human-director)` — prompt -> artifact.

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
3. **Multi-character + multi-shot renderer** `motionstudio/human/render_spec.py`: per shot build each character (`human.build` with name prefix), retarget its action (blend 0.3 s between consecutive actions of the same character), place by `mark`/`direction`, camera from size/lens/move aimed at `subject`, then run `camera_safety()` and auto-push the camera back until OK; render chunks like the human jobs in `swanix-motion-studios.yml`; concatenate shots; lay narration (existing free TTS) over the action.
4. **Set builder**: per `set` load its Poly Haven HDRI + a matching CC0 floor texture; mood -> key/fill colour & strength. Props only if CC0 verified (Kenney/Quaternius licence file checked at download).
5. Wire `review_only=false` in the director workflow to call the spec renderer.
6. Demo: 2 scenes, 2 sets, 2 characters (A red jacket walks in + waves; B female blue dress idle -> talks), narration over action, camera-safety `ok`.

## Licences / credits
MakeHuman base mesh, skeleton, weights and system assets: CC0 1.0 (header checked at run time). No MakeHuman/MPFB (AGPL) code.
CMU mocap: "The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217." BVH conversion by B. Hahne (cgspeed). Poly Haven HDRIs/textures: CC0. No AI-generated imagery. Zero paid APIs.
- 2026-12-19: Hand pose done — `mocap.hand_pose` ("relaxed" default in the human pipeline | "none" = legacy finger_curl): fingers curled progressively (≈20/30/20°, pinky > index), thumb tucked toward index + slight flex, small per-character/side variation (human.hand_curl).

## 2026-12-19 session (steps 0-8 of the TODO list)
Verified only by what is listed; everything is opt-in, defaults unchanged.

0. **Hands** — draft CI run `50450841767` **success**. `hand_curl()` now also closes the sideways spread: each index/ring/pinky
   base bone swings toward the middle finger in the palm plane by `FINGER_CLOSE` (0.9) of its rest splay, capped 14°
   (`mocap.finger_close` overrides; 0 = old spread). New still `--cam closeup-hand-back` (square to the back of the right
   hand). Compared 0 / 0.75 / 1.0 in Inspect run `50451528449`: gaps close, fingers rest together. Note: the old
   `closeup-hand` camera is blocked by the torso at frame 40 (shows shirt + jeans); use `closeup-hand-back`.
1. **Gemini** — `studio/llm.py` now discovers current Flash ids from the models list API (paged), marks 404 ids dead, follows
   Google's "use models/X" hint and retries Gemini at once; lite slot = newest Flash-Lite. Director run `50451530299`:
   `gemini models: gemini-3.8-flash, 3.7-flash, 3.6-flash, 3.5-flash-lite, 3.1-flash-lite` -> `gemini-3.8-flash ok`.
2. **Actions** — screened with BVH joint metrics (trunk/head tilt, stance, hand height, speed; 54 CMU takes) + 8-frame Cycles
   sheets + `--measure` (Inspect runs `50452042052`, `50452043793`). Vetted: walk, idle (18_08), talk (19_08), wave (143_25),
   run (35_17, loop), sit + stand_up (113_15, procedural seat), look_around (137_28), punch (02_05), celebrate (79_69).
   **Rejected** (fallbacks): argue (18_10 holds arms straight out), point (14_24 is an overhead 'stop'), fall (90_16 marker
   glitch, 111_06 corrupt start). Each entry has a `qa` note in `actions.json`. Run foot slide p90 5.9 cm (foot lock is
   tuned for walking) - keep runs wide/full.
3. **Outfit colour** — clothes entries may be `{"item", "colour_hex" | "top_hex" | "bottom_hex"}`. MakeHuman suits are one
   mesh: connected pieces above 0.5 x body height are "top". Tint = target colour x texture luminance (normalised to the
   piece's mean) so weave/folds/AO/normal map stay. Stills (Inspect `50452075509`): red jacket + untouched jeans, black suit,
   blue blouse+skirt. **The pack has no hoodie and no dress**: "hoodie" -> zip jacket (casualsuit05), "dress" -> blouse +
   pencil skirt (female_elegantsuit01) tinted as one. OUTFITS labels in spec.py corrected from the pack thumbnails.
4. **Variety** — `human_variety.py` (pure Python): body male/female x ethnicity caucasian/african/asian x age
   young/adult/middle/old x build slim/average/athletic/muscular/heavy from CC0 macro targets (fetched on demand, CC0 header
   checked), matching CC0 skin by default, `hair_hex` tint. Legacy briefs keep the exact old weights. Stills in Inspect
   `50452567566`.
5. **Sets** — `human_sets.py`: presets studio, street, night_street, room, office, rooftop, forest, arena, battlefield (all
   Poly Haven ids checked). mode `hdri`: 2k HDRI is the backdrop, a textured ground disc fades (radial alpha) into it — no
   floor edge. Mood (day/night/warm/cold/tense/neutral) sets key/fill/rim colour+energy, HDRI strength, exposure. Stills in
   Inspect `50452567566` (street, night street, forest, office, rooftop, room).
6. **render_spec.py** + `blender/human_scene.py` + workflow **Motion Human Spec Render**: per shot it builds every acting
   character, plays its actions back to back with 0.3 s blends (`human.retarget_sequence`: smoothstep nlerp, root path
   continuous, per-segment yaw keeps facing continuous), places by mark/direction (two standing characters face each other,
   opened toward camera), frames the camera from size/lens/move/angle, runs `camera_safety()` every 2nd frame (inside-mesh
   ray parity, head distance >= max(0.35 m, size minimum), subject head/feet in frame) and pulls back x1.15 until OK; renders
   12-frame chunks on parallel runners; encodes shots, concatenates, lays edge-tts narration 0.25 s into each shot (espeak-ng
   fallback); music only with a licence in the spec (none used); credits.json carries all licences + CMU credit.
7. **Director** — `review_only=false` now calls the Spec Render workflow (`workflow_call`) with the validated spec.
8. **Demo** — `motionstudio/examples/human_demo_spec.json`: 10 s, street + office, A (red jacket) walks in then waves, B
   (blue dress) stands then talks (idle->talk blend in one shot), Hinglish narration over the action. See results below.

Tools: **Motion Human Inspect** workflow (`motionstudio/human_inspect.py`) = many quick stills / sheets / `--measure` in one
job from a jobs JSON (patch dicts merge; `"__replace__": true` replaces).

### Demo results
- Draft run `50453446157` (24 spp, 960x540): success; camera_safety ok on all 3 shots (min head distance 4.48 m,
  0 pull-backs). Contact sheet showed two facing bugs: A waved facing away; B started facing away and spun to camera
  when the talk segment began.
- Fix `861f230`: stationary facing sign (hip line x up) + per-segment yaw in `retarget_sequence`.
- Draft run `50454295225`: success; A walks in toward camera, stops and waves facing camera; B stands then talks with
  gestures, facing camera throughout the idle->talk blend. Narration: edge-tts en-IN-PrabhatNeural, 3 lines over the
  action, no warnings, no music.
- Final-quality run: dispatched after `50454295225` (see the Actions tab: Motion Human Spec Render, quality final).

### Known limits / next
- Rejected actions (argue, point, fall) need new takes. Run foot slide p90 ~6 cm.
- Sets are HDRI backdrops: the character can look slightly 'pasted' where the HDRI camera height differs; no props yet.
- Step 9 polish (eye blinks, better hair) not started. Hands: the old `closeup-hand` camera is occluded by the torso.
