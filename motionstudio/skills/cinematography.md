# Cinematography (Motion Cinema)

The director (`cinema/director.py`) turns a brief or JSON script into a shot list; the renderer
(`web/src/cinema/Shot.jsx`, `camera.js`, `post.js`) shoots it. Direction rules distilled (in our own
words) from Cinetic Studio (Leonxlnx/cinetic, MIT):

- **Design system first** (OpenDesign workflow): commit to palette, accent, title type, film look, lighting key and camera grammar before planning shots (`cinema/design.py`).
- **Start in action.** The first 2 s already move (crane down the street, crowd dancing).
- **Internal rhythm.** Every readable line gets a new composition or consequence inside it; no static 3 s holds.
- **Cut on the music.** Cuts snap to the beat grid (`cinema/beats.py`) within 0.2 s, never cutting a spoken line short.
- **Movement carries through a cut.** Whip-pan out of one shot, whip-pan into the next, with the shutter opened up so the blur sells it.
- **Confine shutter samples to their shot.** Motion blur is computed inside each shot only (the previous-frame camera comes from the same shot's move).
- **Clean ending.** The last shot slows to a stationary frame and fades.

## Shot fields (film.json `shots[]`)
```json
{"set": "street|party|room|stage", "start": 0, "dur": 2.4, "look": "neon-night",
 "cast": [...],
 "camera": {"move": "static|dolly|push|crane|orbit", "ease": "inout|smooth|out|in|linear",
            "from": {"pos": [x,y,z], "target": [x,y,z], "fov": 36}, "to": {...},
            "orbit": {"center": [0,0,0], "r0": 9, "r1": 7, "h0": 3, "h1": 2, "a0": -0.5, "a1": 0.3, "lookY": 1.5},
            "shake": 0.5, "roll": 0.0, "whipIn": {"dur": 0.25, "dir": 1}, "whipOut": {...}, "punch": {"amt": 0.12, "dur": 0.3}},
 "aperture": 12, "maxCoc": 18, "focus": {"from": [x,y,z], "to": "char:me", "t0": 0.2, "t1": 0.7},
 "samples": 3, "shutter": 0.5, "bloom": 1.0, "bloomThreshold": 1.0, "flare": 0.3, "leak": 0.2,
 "fadeIn": 0.3, "fadeOut": 0.5, "flashIn": 0.1, "shadowCenter": [0,0,0], "shadowSize": 9}
```
Film-level: `titles[]` (kinetic or card, pos top/center/lower, accentWords), `doodles[]`
(circle, underline, arrow, stars, scribble; drawn on with line boil), `captions` (word-highlight from `lines[]`),
`letterbox` (16:9 -> 2.0:1 bars).

## Camera vocabulary
| move | use |
|---|---|
| crane | establishing: drop from above the rooftops to eye level |
| orbit + handheld | crowd / energy: circle the action, slight shake |
| push (dolly in) | emotion lands: slow push on the lone character |
| rack focus | reveal: foreground prop (the GATE book) -> face |
| whip pan | transition between worlds (party -> room) |
| smash cut + flash | punchline lands |
| crane up / pull out | button ending |

Shot sizes in generic briefs: wide -> medium -> close (rack) -> full (orbit) -> medium (dolly) -> close.

## Picture pipeline (per frame, WebGL on CPU)
scene -> camera motion blur (every pixel reprojected with the previous frame's camera and blurred along its
screen-space velocity, 180 degree shutter; whip pans open to 360 degree) [quality=high adds N accumulated
shutter samples per frame for object motion blur too] -> physical DoF
(CoC = aperture x |1/focus - 1/z|, 48-tap golden-angle gather; adapted from Lemo-Opuscar, MIT) ->
bloom (1/4 + 1/8 res) -> pseudo lens flare (ghosts + halo) -> light leak -> chromatic aberration ->
exposure + ACES -> film look (lift/gamma/gain, split tone, contrast, saturation, temperature) ->
vignette -> grain. Shadows: PCF soft shadow maps (2048) on the key light, lamp spot shadows indoors.

## Film looks (`look` input)
`clean · teal-orange · neon-night · warm-tungsten · pastel-print · bleach-bypass · kodak-70s · moonlight · noir · toon-pop`
(values in `web/src/cinema/looks.js`). `auto` = per-set looks chosen by the design system
(street moonlight, party neon-night, room warm-tungsten); a named look applies to every shot.

## JSON script (paste into the `brief` input)
```json
{"title": "Exam week",
 "scenes": [
   {"set": "street", "line": "Everyone is out tonight.", "action": "walk", "camera": "crane", "size": "wide"},
   {"set": "party", "line": "The whole town is dancing!", "camera": "orbit", "crowd": 10, "transition": "smash"},
   {"set": "room", "line": "Main? Main padhai kar raha hoon.", "speaker": "me", "action": "study", "emotion": "determined", "camera": "rack", "transition": "whip"}
 ]}
```
`{"template": "in-this-town", "brief": "In this town, everybody ... except me. <punchline>"}` uses the meme template.
