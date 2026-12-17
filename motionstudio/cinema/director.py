"""The director: brief / JSON script -> script lines -> (after voice timing) a shot list with camera moves,
shot sizes, lens + focus, motion-blur shutter, grade, VFX, transitions, titles and character blocking.

Cinematography grammar follows Cinetic Studio's directing notes (MIT, https://github.com/Leonxlnx/cinetic):
start in action, give every passage an internal rhythm (a new composition or consequence inside each
readable line), cut on the music, let fast movement carry through a cut, confine shutter samples to their
shot, leave a clean stationary ending.

Templates:
  in-this-town  "In this town, everybody <does X> except me. <punchline>"  (party crowd -> lone character -> punchline)
  generic       one shot per sentence, sets/actions/emotions from keywords
  json          explicit script (see skills/cinematography.md)
"""
import json, math, random, re

from . import beats as beatlib

SHIRTS = ["#ef4444", "#f97316", "#facc15", "#22c55e", "#06b6d4", "#3b82f6", "#8b5cf6", "#ec4899", "#f43f5e", "#14b8a6", "#a3e635", "#fb923c"]
PANTS = ["#1f2937", "#334155", "#1e3a8a", "#3f3f46", "#78350f", "#0f172a", "#4c1d95"]
HAIRS = ["#2b1a12", "#0f0f0f", "#6b3e1f", "#d4a017", "#b45309", "#7c2d12", "#e5e7eb", "#ec4899"]
SKINS = ["#f5c99b", "#e8b48a", "#c98e62", "#a86f47", "#8a5636", "#f1d2b0", "#ffd166"]
DANCES = ["bounce", "arms-up", "twist", "disco", "shuffle", "wave"]
HAIR_STYLES = {"blocky": ["hair", "cap", "bun", "spiky", "hair"], "cartoon": ["swoop", "bob", "spiky", "cap", "swoop"], "papercraft": ["hair", "hair", "bun", "cap"]}
WPS = 2.7  # reading / speaking speed for timing without a voice


def _sentences(text):
    parts = re.split(r"(?<=[.!?…])\s+|\s*\n+\s*", text.strip())
    return [p.strip() for p in parts if p.strip()]


def parse(brief):
    """-> script dict with kind, lines (text/speaker), and template fields."""
    b = (brief or "").strip()
    if b.startswith("{"):
        s = json.loads(b)
        s["kind"] = "town" if s.get("template") == "in-this-town" else "json"
        if s["kind"] == "town":
            t = _town(s.get("brief") or " ".join(x.get("line", "") for x in s.get("scenes", [])), s)
            t.update({k: s[k] for k in ("fx", "shot_fx", "sfx") if k in s})  # FX layer + SFX pass through
            return t
        lines = []
        for i, sc in enumerate(s.get("scenes", [])):
            if sc.get("line"):
                lines.append({"text": sc["line"], "speaker": sc.get("speaker", "me"), "scene": i, "lang": sc.get("lang")})
        s["lines"] = lines
        return s
    m = re.search(r"in this (town|city|house|class|office|hostel|family|world)[,]?\s*(everybody|everyone)\s+(.+?)\s*(?:\.{2,}|…|,)?\s*except\s+me\b[\s.!,…]*(.*)$", b, re.I | re.S)
    if m:
        return _town(b, {"place": m.group(1).lower(), "activity": m.group(3).strip(" .,"), "punch": m.group(4).strip()})
    return {"kind": "generic", "lines": [{"text": t, "speaker": "me", "scene": i} for i, t in enumerate(_sentences(b))]}


def _town(brief, s):
    act, punch = s.get("activity", "is partying"), s.get("punch", "")
    place = s.get("place", "town")
    lines = [
        {"text": f"In this {place}, everybody {act}...", "speaker": "narrator", "role": "setup"},
        {"text": "except me.", "speaker": "narrator", "role": "except"},
    ]
    if punch:
        lines.append({"text": punch.rstrip(), "speaker": "me", "role": "punch"})
    return {"kind": "town", "place": place, "activity": act, "punch": punch, "lines": lines}


def line_lengths(lines):
    for l in lines:
        if not l.get("vo_len"):
            l["vo_len"] = round(len(l["text"].split()) / WPS + 0.35, 3)


# ------------------------------------------------------------------ characters
def make_cast(style, rnd, n_crowd=0, hero=None):
    chars = []
    hero = hero or {}
    chars.append({"id": "me", "hair": hero.get("hair", HAIR_STYLES.get(style, HAIR_STYLES["blocky"])[0]), "glasses": hero.get("glasses", True), "hoodie": True, "longSleeves": True,
                  "colors": {"skin": hero.get("skin", "#e8b48a"), "shirt": hero.get("shirt", "#475569"), "pants": hero.get("pants", "#1e293b"), "hair": hero.get("hair_color", "#1a120c"), "shoe": "#f1f5f9"},
                  "seed": 1.7})
    styles = HAIR_STYLES.get(style, HAIR_STYLES["blocky"])
    for i in range(n_crowd):
        chars.append({"id": f"c{i}", "hair": rnd.choice(styles), "print": rnd.choice([None, None, "#ffffff", "#facc15"]),
                      "glasses": rnd.random() < 0.12, "headphones": rnd.random() < 0.1,
                      "colors": {"skin": rnd.choice(SKINS), "shirt": SHIRTS[i % len(SHIRTS)], "pants": rnd.choice(PANTS), "hair": rnd.choice(HAIRS),
                                 "cap": rnd.choice(SHIRTS), "shoe": rnd.choice(["#f8fafc", "#111827", "#ef4444", "#facc15"])},
                      "seed": round(rnd.random() * 100, 2)})
    return chars


def crowd_blocking(chars, rnd, center=(0, 0), radius=4.6, front=None):
    """Spread dancers over the floor with min spacing; front dancers face the camera side (+z)."""
    placed, out = [], []
    for c in chars:
        for _ in range(60):
            a, r = rnd.random() * math.tau, radius * math.sqrt(rnd.random())
            x, z = center[0] + math.cos(a) * r, center[1] + math.sin(a) * r * 0.85
            if all((x - px) ** 2 + (z - pz) ** 2 > 1.25 ** 2 for px, pz in placed):
                break
        placed.append((x, z))
        out.append({"id": c["id"], "pos": [round(x, 2), 0, round(z, 2)], "rot": round(rnd.uniform(-0.6, 0.6), 2),
                    "actions": [{"t": 0, "a": "dance", "v": rnd.choice(DANCES), "offset": round(rnd.random() * 0.5, 2)}],
                    "expr": [{"t": 0, "e": rnd.choice(["party", "happy", "party"])}]})
    return out


# ------------------------------------------------------------------ in-this-town
def plan_town(script, opts, design, music):
    rnd = random.Random(opts.get("seed", 7))
    style, aspect = opts["style"], opts["aspect"]
    portrait = aspect == "9:16"
    lines = script["lines"]
    line_lengths(lines)
    L1, L2 = lines[0], lines[1]
    L3 = lines[2] if len(lines) > 2 else None
    bts = (music or {}).get("beats") or []
    snap = (lambda t: beatlib.snap(t, bts, 0.2)) if bts else (lambda t: t)

    lead = 0.35
    L1["start"] = lead
    L1["end"] = lead + L1["vo_len"]
    cut1 = snap(max(1.9, lead + 0.42 * L1["vo_len"]))
    cut2 = snap(max(cut1 + 2.3, L1["end"] + 0.5))
    L2["start"] = cut2 + 0.28
    L2["end"] = L2["start"] + L2["vo_len"]
    cut3 = snap(max(cut2 + 1.9, L2["end"] + 0.75))
    if L3:
        L3["start"] = cut3 + 0.5
        L3["end"] = L3["start"] + L3["vo_len"]
        cut4 = snap(max(cut3 + 2.0, L3["end"] + 0.45))
    else:
        cut4 = cut3 + 1.6
    target = max(float(opts.get("duration") or 0), 0)
    tail = 1.7
    end = cut4 + tail
    if target and end < target:  # longer brief: give the party and the tail more room (never stretch lines)
        extra = target - end
        party_extra = min(extra * 0.5, 3.0)
        for l in lines[1:]:
            l["start"] += party_extra; l["end"] += party_extra
        cut2 += party_extra; cut3 += party_extra; cut4 += party_extra
        tail += min(extra - party_extra, 3.0)
        end = cut4 + tail

    chars = make_cast(style, rnd, 12, opts.get("hero"))
    crowd = [c for c in chars if c["id"] != "me"]
    party_cast = crowd_blocking(crowd, rnd, center=(0, -0.6), radius=4.4)
    hero_dancer = min(party_cast, key=lambda c: abs(c["pos"][0]) + abs(c["pos"][2] - 1.8))
    hero_dancer["pos"] = [0.3, 0, 1.6]; hero_dancer["rot"] = 0.15
    hero_dancer["actions"] = [{"t": 0, "a": "dance", "v": "arms-up"}]
    second = next(c for c in party_cast if c is not hero_dancer)
    second["pos"] = [-1.1, 0, 0.8]; second["rot"] = 0.4; second["actions"] = [{"t": 0, "a": "dance", "v": "disco"}]
    looks = {"street": "moonlight", "party": "neon-night", "room": "warm-tungsten"}
    if style == "papercraft":
        looks = {k: "pastel-print" for k in looks}
    if design.get("look_forced"):
        looks = {k: design["look"] for k in looks}
    fov = 38 if portrait else 32

    shots = []
    # 1. establishing: crane down the town street at night, the party glowing at the far end
    walkers = []
    for i, (x, z0, z1) in enumerate([(-6.6, 4, -6), (6.4, -10, 2), (-6.2, -14, -22)]):
        c = crowd[i]
        walkers.append({"id": c["id"], "pos": [x, 0.22, z0], "path": [[0, x, z0], [cut1 + 0.5, x, z1]], "actions": [{"t": 0, "a": "walk", "speed": 0.9}], "expr": [{"t": 0, "e": "happy"}]})
    shots.append({"set": "street", "start": 0.0, "dur": cut1, "seed": 3, "cast": walkers, "look": looks["street"],
                  "camera": {"move": "crane", "ease": "inout", "from": {"pos": [0.4, 15, 24], "target": [0, 4, -45], "fov": fov + 6},
                             "to": {"pos": [0.6, 2.7, 10], "target": [0, 3.2, -50], "fov": fov}},
                  "aperture": 3, "focus": {"target": [0, 3, -40]}, "samples": 4, "flare": 0.25, "bloom": 1.1, "fadeIn": 0.35,
                  "shadowCenter": [0, 0, 0], "shadowSize": 18})
    # 2. the party: orbit through the crowd, handheld, cut on the beat; optional punch-in on a hero dancer
    pdur = cut2 - cut1
    split = pdur > 2.8
    a_end = cut1 + (pdur * 0.6 if split else pdur)
    a_end = snap(a_end) if split else a_end
    shots.append({"set": "party", "start": cut1, "dur": a_end - cut1, "seed": 5, "cast": party_cast, "look": looks["party"],
                  "camera": {"move": "orbit", "ease": "inout", "orbit": {"center": [0, 0, 0.2], "r0": 10.5, "r1": 8.4, "h0": 3.6, "h1": 2.5, "a0": -0.55, "a1": 0.3, "lookY": 1.5},
                             "from": {"fov": fov}, "shake": 0.5, "seed": 2},
                  "aperture": 7, "focus": {"target": f"char:{hero_dancer['id']}"}, "samples": 4, "flare": 0.45, "bloom": 1.35, "flashIn": 0.1,
                  "shadowCenter": [0, 0, 0], "shadowSize": 9})
    if split:
        shots.append({"set": "party", "start": a_end, "dur": cut2 - a_end, "seed": 5, "cast": party_cast, "look": looks["party"],
                      "camera": {"move": "push", "ease": "out", "from": {"pos": [1.0, 2.15, 6.2], "target": [0.25, 1.85, 1.6], "fov": fov - 8},
                                 "to": {"pos": [0.75, 2.05, 5.0], "target": [0.25, 1.9, 1.6], "fov": fov - 9}, "shake": 0.8, "seed": 4,
                                 "whipOut": {"dur": 0.24, "dir": 1}},
                      "aperture": 12, "focus": {"target": f"char:{hero_dancer['id']}"}, "samples": 3, "flare": 0.5, "bloom": 1.35,
                      "shadowCenter": [0, 0, 1], "shadowSize": 6})
    else:
        shots[-1]["camera"]["whipOut"] = {"dur": 0.24, "dir": 1}
    # 3. except me: whip into the lone student's room, wide from behind, the party flashing in the window
    me_study = {"id": "me", "pos": [0, 0, 0.25], "rot": math.pi, "actions": [{"t": 0, "a": "study"}], "expr": [{"t": 0, "e": "tired"}]}
    shots.append({"set": "room", "start": cut2, "dur": cut3 - cut2, "seed": 8, "cast": [me_study], "look": looks["room"],
                  "camera": {"move": "push", "ease": "out", "from": {"pos": [0.75, 2.75, 4.3], "target": [0.0, 1.45, -3.0], "fov": fov},
                             "to": {"pos": [0.6, 2.45, 3.15], "target": [-0.02, 1.4, -3.0], "fov": fov - 3}, "whipIn": {"dur": 0.26, "dir": 1}},
                  "aperture": 4, "focus": {"target": "char:me"}, "samples": 3, "leak": 0.18, "bloom": 0.9,
                  "shadowCenter": [0, 0, -0.5], "shadowSize": 6})
    # 4. punchline close-up from across the desk: rack focus from the GATE book to his face, he looks up and says it
    t_look = (L3["start"] - cut3 - 0.35) if L3 else 0.4
    me_talk = {"id": "me", "pos": [0, 0, 0.25], "rot": math.pi, "lookCam": 1, "lookCamAt": max(0.1, t_look),
               "actions": [{"t": 0, "a": "study"}, {"t": max(0.1, t_look), "a": "sitTalk", "fade": 0.35}],
               "expr": [{"t": 0, "e": "tired"}, {"t": max(0.1, t_look), "e": "determined"}, {"t": (L3["end"] - cut3 - 0.2) if L3 else 1.5, "e": "smug"}]}
    shots.append({"set": "room", "start": cut3, "dur": cut4 - cut3, "seed": 8, "cast": [me_talk], "look": looks["room"],
                  "camera": {"move": "push", "ease": "inout", "from": {"pos": [0.45, 1.72, -3.3], "target": [0.0, 1.52, 0.1], "fov": fov - 8},
                             "to": {"pos": [0.32, 1.66, -2.85], "target": [0.0, 1.52, 0.1], "fov": fov - 9}, "shake": 0.35, "seed": 9},
                  "aperture": 16, "maxCoc": 20, "focus": {"from": [0.55, 1.2, -1.1], "to": "char:me", "t0": max(0.05, t_look - 0.2), "t1": max(0.5, t_look + 0.35)},
                  "samples": 3, "bloom": 0.9, "flare": 0.2, "smash": True, "flashIn": 0.08,
                  "shadowCenter": [0, 0, -0.5], "shadowSize": 5})
    # 5. button: crane up and away, back to the books; the party still pulsing in the window; clean stationary end
    shots.append({"set": "room", "start": cut4, "dur": end - cut4, "seed": 8, "look": looks["room"],
                  "cast": [{"id": "me", "pos": [0, 0, 0.25], "rot": math.pi, "actions": [{"t": 0, "a": "study"}], "expr": [{"t": 0, "e": "determined"}]}],
                  "camera": {"move": "crane", "ease": "inout", "from": {"pos": [0.45, 2.3, 2.7], "target": [0.0, 1.4, -2.2], "fov": fov - 2},
                             "to": {"pos": [0.8, 4.4, 5.3], "target": [0.1, 1.2, -2.4], "fov": fov}},
                  "aperture": 3, "focus": {"target": "char:me"}, "samples": 3, "leak": 0.22, "fadeOut": 0.6,
                  "shadowCenter": [0, 0, -0.5], "shadowSize": 6})

    # titles do the talking in this format (big, top third); the punchline sits low, under his face
    words = L1["text"].rstrip(".").split()
    t_split = len(words) - len(script["activity"].split())
    titles = [
        {"text": " ".join(words[:t_split]).rstrip(","), "at": L1["start"], "dur": cut1 - L1["start"] + 0.05, "pos": "top"},
        {"text": script["activity"], "at": cut1 + 0.05, "dur": cut2 - cut1 - 0.15, "pos": "top", "accentWords": [len(script["activity"].split()) - 1]},
        {"text": "except me.", "at": L2["start"] - 0.05, "dur": cut3 - L2["start"] + 0.0, "pos": "top", "accentWords": [1], "size": 0.1},
    ]
    doodles = [{"t": cut1 + 0.2, "dur": a_end - cut1 - 0.2, "kind": "stars", "x": 0.5, "y": 0.27, "w": 0.55, "h": 0.06, "color": design["accent"]}]
    if L3:
        n = len(L3["text"].split())
        acc = [i for i, w in enumerate(L3["text"].split()) if re.fullmatch(r"[A-Z0-9]{2,}[.!?]?", w)]
        titles.append({"text": L3["text"], "at": L3["start"] - 0.05, "dur": cut4 - L3["start"] + 0.9, "pos": "lower", "style": "card", "accentWords": acc, "size": 0.062})
        doodles.append({"t": L3["start"] + 0.35, "dur": cut4 - L3["start"] + 0.5, "kind": "underline", "x": 0.5, "y": 0.775, "w": 0.6, "h": 0.03, "color": design["accent"], "draw": 0.35})
    return {"shots": shots, "characters": chars, "titles": titles, "doodles": doodles, "captions": False, "end": end}


# ------------------------------------------------------------------ generic / json
SET_KW = [("party", r"\b(party|partying|dance|dancing|club|dj|celebrat|wedding|concert)"), ("room", r"\b(study|studying|exam|gate|padhai|room|bed|sleep|home|desk|office|work|laptop|read)"),
          ("street", r"\b(street|town|city|road|walk|walking|outside|out tonight|tonight|market|night)")]
ACT_KW = [("dance", r"\b(dance|dancing|party|partying)"), ("study", r"\b(study|studying|exam|read|padhai|gate)"), ("walk", r"\b(walk|walking|going|run)"),
          ("cheer", r"\b(won|win|yay|yes!|cheer|celebrat)"), ("sad", r"\b(sad|alone|cry|lonely|miss)"), ("shrug", r"\?$|\b(why|whatever|idk)"),
          ("facepalm", r"\b(facepalm|ugh|oh no|again)"), ("shock", r"\b(what!|shock|omg|wow)")]
EMO_KW = [("party", r"\b(party|dance)"), ("sad", r"\b(sad|alone|lonely|cry)"), ("shocked", r"(!\?|\bomg\b|\bwhat!)"), ("happy", r"(!|\b(happy|yay|love)\b)"),
          ("determined", r"\b(gate|exam|focus|will|must)"), ("tired", r"\b(tired|sleep|late)"), ("angry", r"\b(angry|hate)")]


def _kw(table, text, default):
    for name, rx in table:
        if re.search(rx, text, re.I):
            return name
    return default


def frame(subject, size, side=0.0, h_sub=1.9, portrait=True):
    """Camera pos/target for a shot size around a subject standing at `subject`."""
    d = {"wide": 9.5, "full": 6.5, "medium": 3.9, "close": 2.2, "extreme": 1.3}[size] * (1.0 if portrait else 0.75)
    hy = {"wide": 2.6, "full": 2.1, "medium": h_sub, "close": h_sub, "extreme": h_sub}[size]
    x, y, z = subject
    return {"pos": [x + math.sin(side) * d, y + hy + (0.4 if size == "wide" else 0.0), z + math.cos(side) * d],
            "target": [x, y + (h_sub - 0.2 if size in ("medium", "close", "extreme") else 1.4), z]}


GRAMMAR = [("wide", "crane"), ("medium", "push"), ("close", "rack"), ("full", "orbit"), ("medium", "dolly"), ("close", "push")]


def plan_generic(script, opts, design, music):
    rnd = random.Random(opts.get("seed", 11))
    style, portrait = opts["style"], opts["aspect"] == "9:16"
    lines = script["lines"] or [{"text": opts.get("brief", "") or "Motion Cinema", "speaker": "me", "scene": 0}]
    line_lengths(lines)
    scenes = script.get("scenes") or [{} for _ in lines]
    bts = (music or {}).get("beats") or []
    chars = make_cast(style, rnd, 8, opts.get("hero"))
    if script.get("characters"):
        chars = [*script["characters"], *[c for c in chars if c["id"] not in {x["id"] for x in script["characters"]}]]
    crowd = [c for c in chars if c["id"] != "me"]
    fov = 36 if portrait else 30
    shots, t = [], 0.0
    for i, sc in enumerate(scenes):
        sl = [l for l in lines if l.get("scene", i) == i]
        text = " ".join(l["text"] for l in sl) or sc.get("line", "")
        setn = sc.get("set") or _kw(SET_KW, text, "stage")
        act = sc.get("action") or _kw(ACT_KW, text, "talk")
        emo = sc.get("emotion") or _kw(EMO_KW, text, "neutral")
        size, move = GRAMMAR[i % len(GRAMMAR)]
        size = sc.get("size", size); move = sc.get("camera", move)
        sitting = act in ("study", "sit")
        pos = [0, 0, 0.25] if setn == "room" else [0, 0, 1.0] if setn == "party" else [0, 0.22 if setn == "street" else 0, 0]
        rot = math.pi if setn == "room" else 0
        h_sub = 1.45 if sitting else 1.9
        lead = 0.3
        for l in sl:
            l["start"] = t + lead; l["end"] = l["start"] + l["vo_len"]; lead += l["vo_len"] + 0.25
        dur = float(sc.get("dur") or max(2.2, lead + 0.5))
        end = beatlib.snap(t + dur, bts, 0.2) if bts else t + dur
        dur = end - t
        speaking = bool(sl) and sl[0].get("speaker", "me") == "me"
        talk_act = {"study": "sitTalk", "sit": "sitTalk", "dance": "dance"}.get(act, "talk")
        hero = {"id": "me", "pos": pos, "rot": rot, "lookCam": 0.8 if speaking else 0,
                "actions": [{"t": 0, "a": talk_act if speaking and act not in ("walk", "cheer", "shock", "dance") else act, "v": "bounce"}],
                "expr": [{"t": 0, "e": emo}]}
        cast = [hero]
        if setn == "party" or sc.get("crowd"):
            cast += crowd_blocking(crowd[: int(sc.get("crowd", 8))], rnd, center=(0, -1.8), radius=4.0)
        side = (rnd.random() - 0.5) * 0.9 + (math.pi if setn == "room" else 0)
        if setn == "room":  # shoot from across the desk
            side = math.pi + (rnd.random() - 0.5) * 0.4
        f0 = frame(pos, size, side, h_sub, portrait)
        cam = {"move": {"rack": "push", "handheld": "static"}.get(move, move), "ease": "inout", "from": {**f0, "fov": fov}}
        if move == "push" or move == "rack":
            f1 = frame(pos, {"wide": "full", "full": "medium", "medium": "close", "close": "extreme", "extreme": "extreme"}[size], side, h_sub, portrait)
            cam["to"] = {"pos": [a + (b - a) * 0.45 for a, b in zip(f0["pos"], f1["pos"])], "target": f1["target"], "fov": fov - 2}
        elif move == "crane":
            cam["from"] = {"pos": [f0["pos"][0], f0["pos"][1] + 5, f0["pos"][2] + 3], "target": f0["target"], "fov": fov + 4}
            cam["to"] = {**f0, "fov": fov}
        elif move == "orbit":
            cam = {"move": "orbit", "ease": "inout", "orbit": {"center": pos, "r0": 6.5, "r1": 5.5, "h0": 2.4, "h1": 1.9, "a0": side - 0.5, "a1": side + 0.4, "lookY": h_sub - 0.3}, "from": {"fov": fov}}
        elif move == "dolly":
            cam["to"] = {"pos": [f0["pos"][0] + 1.2, f0["pos"][1], f0["pos"][2] - 0.4], "target": f0["target"], "fov": fov}
        elif move == "handheld":
            cam["to"] = dict(f0, fov=fov); cam["shake"] = 1.0
        else:
            cam["to"] = dict(f0, fov=fov)
        if sc.get("shake"):
            cam["shake"] = sc["shake"]
        shot = {"set": setn, "start": t, "dur": dur, "seed": 3 + i, "cast": cast, "camera": cam,
                "aperture": {"wide": 3, "full": 5, "medium": 8, "close": 13, "extreme": 16}[size], "focus": {"target": "char:me"},
                "samples": 3, "bloom": 1.0, "flare": 0.3 if setn in ("party", "street") else 0.1, "leak": 0.15 if setn == "room" else 0,
                "shadowCenter": [pos[0], 0, pos[2]], "shadowSize": 9}
        if move == "rack" and setn == "room":
            shot["focus"] = {"from": [0.55, 1.2, -1.1], "to": "char:me", "t0": 0.2, "t1": 0.8}
        if style != "papercraft" and not opts.get("design", {}).get("look_forced"):
            shot["look"] = {"party": "neon-night", "room": "warm-tungsten", "street": "moonlight"}.get(setn, design["look"])
        tr = sc.get("transition") or ("whip" if i and i % 3 == 0 else "cut")
        if tr == "whip" and shots:
            shots[-1]["camera"]["whipOut"] = {"dur": 0.22, "dir": 1}; cam["whipIn"] = {"dur": 0.24, "dir": 1}
        elif tr == "smash":
            shot["flashIn"] = 0.1; cam["punch"] = {"amt": 0.12, "dur": 0.3}
        elif tr == "dip" and shots:
            shots[-1]["fadeOut"] = 0.3; shot["fadeIn"] = 0.3
        if i == 0:
            shot["fadeIn"] = 0.3
        shots.append(shot)
        t = end
    shots[-1]["fadeOut"] = 0.5
    titles = [{"text": script["title"], "at": 0.2, "dur": 1.8, "pos": "top"}] if script.get("title") else []
    return {"shots": shots, "characters": chars, "titles": titles, "doodles": script.get("doodles", []), "captions": True, "end": t}


def plan(script, opts, design, music=None):
    if script["kind"] == "town":
        film = plan_town(script, opts, design, music)
    else:
        film = plan_generic(script, opts, design, music)
    if opts["style"] == "papercraft":  # long lens looking down, tilt-shift focus band
        for s in film["shots"]:
            s["aperture"] = max(s.get("aperture", 0), 10); s["envIntensity"] = 0.12
    return film
