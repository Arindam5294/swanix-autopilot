# Characters (Motion Cinema)

Rigged procedural characters built in code (`web/src/cinema/characters.js`, `rig.js`). No downloaded
models, no AI imagery, no third-party logos or names.

## Styles
| style | look | notes |
|---|---|---|
| `blocky` | toy-brick avatar: rounded boxes, glossy plastic, flat printed face (oval eyes, arc smile, open mouth with tongue + teeth) | generic, not any game's character/assets |
| `cartoon` | smoother avatar: sphere head, eyeballs with iris/pupil/highlight, rotating eyelids, capsule limbs, lathe torso, hair clumps, blush, sheen skin | Style B. Face ideas (lids, brows, jaw-driven mouth) follow Humanoit's face controls conceptually |
| `papercraft` | pop-up paper doll: printed card pieces (2-4 % thickness), dark cut edge + pale lit lip, matte Lambert material | sets rise on hinges with a springy overshoot; long lens + tilt-shift DoF; rules from xikhar/papercraft (MIT) |

All three share one skeleton: hips -> 2 spine segments -> neck -> head, shoulders -> elbows, hips -> knees.
So every action, set and camera framing works for every style.

## Character spec (film.json `characters[]`)
```json
{"id": "me", "hair": "hair|cap|bun|spiky|swoop|bob", "glasses": true, "hoodie": true, "longSleeves": true,
 "headphones": false, "print": "#ffffff",
 "colors": {"skin": "#e8b48a", "shirt": "#475569", "pants": "#1e293b", "hair": "#1a120c", "shoe": "#f1f5f9", "cap": "#ef4444"}}
```

## Actions (per cast member, shot-local seconds, 0.3 s crossfade)
`idle · walk (speed) · dance (v = bounce | arms-up | twist | disco | shuffle | wave, tempo-locked to the music BPM) · talk ·
sit · study · sitTalk · sitTurn · cheer · shock · sad · shrug · facepalm · point`

```json
"actions": [{"t": 0, "a": "study"}, {"t": 1.2, "a": "sitTalk", "fade": 0.35}]
```
Walking along a path: `"path": [[t, x, z], ...]` (the body turns to face the direction of travel).
`"lookCam": 1, "lookCamAt": 1.2` turns the head to camera from 1.2 s.

## Faces
Expressions: `neutral happy party sad tired shocked angry smug determined` with per-key times
(`"expr": [{"t": 0, "e": "tired"}, {"t": 1.2, "e": "determined"}]`). Blinks are automatic and seeded.

## Lip-sync
`cinema/voice.py bake_mouth()` turns the voice track into per-frame channels:
`o` open (loudness with fast attack / slower release), `w` wide (bright 0.9-2.6 kHz energy, E/I),
`r` round (dark 120-900 Hz energy, O/U); sibilants barely open the mouth; visuals lead audio by one frame.
The speaking character is whoever `lines[].speaker` names during that line. Narrator lines move no mouth.

## What is GPU / licence gated (Humanoit)
Humanoit's MetaHuman Speech2Face voice-to-face, NeDO cloth, AnyHair strands and SAFE-Hair portrait hair need
its Companion app plus separately licensed MetaHuman data or GPU/Metal solvers. They are listed under
`gpu_hooks.CINEMA_HOOKS["humanoit-companion"]` and are not run on CI.
