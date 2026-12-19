"""Stage B spec (script-driven human scenes): schema, validation/auto-fix, readable markdown.  Pure Python, no Blender.

    spec = {
      "title": str, "logline": str, "fps": 24, "size": [1920, 1080], "music_mood": str,
      "characters": [{"id": "A", "gender": "male|female", "age": "young|adult|old", "body": "slim|average|muscular",
                      "skin": SKINS key, "hair": HAIRS key, "outfit": OUTFITS key, "colour": "red|#rrggbb", "why": str}],
      "scenes": [{"id": "s1", "set": SETS key, "location": str, "mood": "day|night|tense|warm|cold|neutral",
                  "shots": [{"id": "s1a", "seconds": 2-8, "size": "wide|full|medium|close",
                             "move": "static|push|dolly|pan|orbit|crane", "lens": 24-85, "angle": "eye|low|high",
                             "subject": char id, "to_camera": bool,
                             "actions": [{"char": id, "action": ACTIONS key, "direction": "toward|away|left|right|none",
                                          "mark": [x, y] (optional start position, metres)}],
                             "line": {"who": "narrator|<char id>", "text": str},   # laid OVER the action
                             "blocking": str}]}]}

validate(spec) -> (spec_fixed, issues[]): unknown action/outfit/set/hair/skin are mapped to the nearest allowed value
(or the action library's vetted fallback) and reported; hard errors raise SpecError. Rules enforced (show, don't tell):
  * every scene has its own set unless it says "same_place": true;  >= 1 action per shot for every on-screen character
  * talking-to-camera shots (to_camera or action talk with size close/medium and one character) <= 20 % of runtime
  * close-ups only for reactions/dialogue (a close shot whose action is locomotion becomes medium/full)
  * shot size chosen by action when missing: locomotion -> wide/full, two characters -> medium, single talk -> medium
  * camera-safety minimum distance per size (the renderer also checks per frame, see human_shot.py --measure)
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = json.load(open(os.path.join(HERE, "actions.json")))["actions"]
ACTIONS = sorted(LIB)
# CC0 MakeHuman system-asset folders (verified CC0 header at run time by human_setup.py). Labels checked against the
# pack's own thumbnails (2026-12-19): casualsuit01 denim shirt + jeans, 02/04 blue long-sleeve tee + jeans,
# 03 striped shirt + jeans, 05 quilted zip jacket + jeans, 06 white tee + jeans, elegantsuit01 black suit + tie,
# worksuit01 denim overalls, female_elegantsuit01 striped blouse + pencil skirt (closest to a dress: the pack has no
# dress), female_casualsuit01 tee + jeans, female_sportsuit01 crop tee + leggings. There is NO hoodie in the pack:
# "hoodie" maps to the zip jacket. "part" = which piece colour_hex tints by default (all | top).
OUTFITS = {"casual": ["male_casualsuit06", "shoes05"], "suit": ["male_elegantsuit01", "shoes02"],
           "work": ["male_worksuit01", "shoes02"], "jacket": ["male_casualsuit05", "shoes05"],
           "hoodie": ["male_casualsuit05", "shoes05"], "shirt": ["male_casualsuit03", "shoes01"],
           "tshirt": ["male_casualsuit02", "shoes05"], "dress": ["female_elegantsuit01", "shoes03"],
           "female_casual": ["female_casualsuit01", "shoes03"], "sport": ["female_sportsuit01", "shoes03"]}
OUTFIT_PART = {"casual": "top", "suit": "all", "work": "all", "jacket": "top", "hoodie": "top", "shirt": "top", "tshirt": "top",
               "dress": "all", "female_casual": "top", "sport": "top"}


def clothes_for(outfit, colour_hex=None):
    """Brief clothes list for an outfit key, the garment tinted by colour_hex (top piece or whole garment)."""
    items = list(OUTFITS[outfit])
    if colour_hex:
        key = "colour_hex" if OUTFIT_PART.get(outfit) == "all" else "top_hex"
        items[0] = {"item": items[0], key: colour_hex}
    return items


HAIRS = {"short": "short02", "short_alt": "short04", "afro": "afro01", "bob": "bob02", "long": "long01", "ponytail": "ponytail01",
         "braid": "braid01", "none": None}
SKINS = {"light": "young_caucasian_male2", "light_f": "young_caucasian_female", "medium": "young_asian_male",
         "medium_f": "young_asian_female", "dark": "young_african_male", "dark_f": "young_african_female",
         "older": "middleage_caucasian_male", "older_f": "middleage_caucasian_female"}
# Poly Haven CC0 HDRI ids (verified to exist via api.polyhaven.com); the floor/props per set are Stage B work
SETS = {"studio": "studio_small_08", "street": "urban_street_01", "night_street": "modern_evening_street",
        "room": "small_empty_room_1", "office": "unfinished_office_night", "rooftop": "rooftop_night",
        "forest": "forest_slope", "arena": "stadium_01", "battlefield": "dikhololo_night",
        "beach": "fish_hoek_beach", "coast_town": "docklands_01", "town_square": "german_town_street", "hilltop": "cape_hill",
        "storm_coast": "approaching_storm", "tsunami": "beach_cloudy_bridge", "flood_street": "urban_street_01"}
COLOURS = {"red": "#b3261e", "blue": "#1f4fa3", "black": "#111214", "white": "#e9e9e6", "green": "#2f6b3a", "yellow": "#d8b21c",
           "grey": "#6b6e73", "gray": "#6b6e73", "brown": "#6a4630", "pink": "#d96a8f", "orange": "#d9661f", "purple": "#5a3a8a",
           "navy": "#1b2540", "beige": "#cbb79a"}
SIZES = ("wide", "full", "medium", "close")
MIN_CAM = {"wide": 6.0, "full": 3.6, "medium": 1.8, "close": 0.9}  # metres camera->subject head; never < 0.35
TALK_CAP = 0.20


class SpecError(ValueError):
    pass


def _pick(v, allowed, default, issues, what):
    if v in allowed:
        return v
    s = str(v or "").lower()
    for k in allowed:
        if k in s or s in k and s:
            issues.append(f"{what} '{v}' -> '{k}'"); return k
    issues.append(f"{what} '{v}' not allowed -> '{default}'"); return default


def colour(c):
    s = str(c or "").strip().lower()
    if re.fullmatch(r"#[0-9a-f]{6}", s):
        return s
    for k, v in COLOURS.items():
        if k in s:
            return v
    return None


def runnable(action):
    """vetted action, following fallbacks."""
    seen = set()
    while not LIB[action].get("vetted") and action not in seen:
        seen.add(action); action = LIB[action].get("fallback", "walk")
    return action


def validate(spec):
    issues = []
    if not isinstance(spec, dict) or not spec.get("scenes"):
        raise SpecError("spec needs scenes")
    chars = spec.get("characters") or []
    if not chars:
        raise SpecError("spec needs at least one character")
    ids = set()
    for i, c in enumerate(chars):
        c["id"] = str(c.get("id") or chr(65 + i)); ids.add(c["id"])
        c["gender"] = "female" if str(c.get("gender", "")).lower().startswith(("f", "w", "g")) else "male"
        c["outfit"] = _pick(c.get("outfit"), OUTFITS, "dress" if c["gender"] == "female" else "casual", issues, f"outfit[{c['id']}]")
        c["hair"] = _pick(c.get("hair"), HAIRS, "bob" if c["gender"] == "female" else "short", issues, f"hair[{c['id']}]")
        c["skin"] = _pick(c.get("skin"), SKINS, "light_f" if c["gender"] == "female" else "light", issues, f"skin[{c['id']}]")
        col = colour(c.get("colour"))
        if c.get("colour") and not col:
            issues.append(f"colour[{c['id']}] '{c.get('colour')}' unknown -> outfit texture kept")
        c["colour_hex"] = col
    total = talk = 0.0
    prev_set = None
    for si, sc in enumerate(spec["scenes"]):
        sc["id"] = sc.get("id") or f"s{si + 1}"
        sc["set"] = _pick(sc.get("set"), SETS, "studio", issues, f"set[{sc['id']}]")
        if sc["set"] == prev_set and not sc.get("same_place"):
            alt = [k for k in SETS if k != prev_set][si % (len(SETS) - 1)]
            issues.append(f"scene {sc['id']} repeats set '{prev_set}' without same_place -> '{alt}'"); sc["set"] = alt
        prev_set = sc["set"]
        if not sc.get("shots"):
            raise SpecError(f"scene {sc['id']} has no shots")
        for hi, sh in enumerate(sc["shots"]):
            sh["id"] = sh.get("id") or f"{sc['id']}{chr(97 + hi)}"
            m = re.search(r"\d+(\.\d+)?", str(sh.get("seconds", 4)))
            sh["seconds"] = max(2.0, min(8.0, float(m.group()) if m else 4.0))
            acts = sh.get("actions") or []
            if not acts:
                raise SpecError(f"shot {sh['id']} has no character action (show, don't tell)")
            for a in acts:
                if a.get("char") not in ids:
                    issues.append(f"shot {sh['id']}: unknown char '{a.get('char')}' -> '{chars[0]['id']}'"); a["char"] = chars[0]["id"]
                a["action"] = _pick(str(a.get("action", "")).replace(" ", "_").replace("-", "_"), LIB, "idle", issues, f"action[{sh['id']}]")
                a["runs_as"] = runnable(a["action"])
                if a["runs_as"] != a["action"]:
                    issues.append(f"shot {sh['id']}: action '{a['action']}' not vetted yet -> renders as '{a['runs_as']}'")
                a["direction"] = a.get("direction") if a.get("direction") in ("toward", "away", "left", "right", "none") else "none"
            loco = any(LIB[a["action"]].get("locomotion") for a in acts)
            size = sh.get("size") if sh.get("size") in SIZES else None
            if size is None:
                size = "wide" if loco and hi == 0 else "full" if loco else "medium"
            if size == "close" and loco:
                issues.append(f"shot {sh['id']}: close-up on movement -> full"); size = "full"
            sh["size"] = size
            sh["min_cam_m"] = max(0.35, MIN_CAM[size])
            m = re.search(r"\d+", str(sh.get("lens", "")))
            sh["lens"] = max(24, min(85, int(m.group()) if m else (35 if size in ("wide", "full") else 50)))
            sh["move"] = sh.get("move") if sh.get("move") in ("static", "push", "dolly", "pan", "orbit", "crane") else ("dolly" if loco else "push")
            is_talk = bool(sh.get("to_camera")) or (len(acts) == 1 and acts[0]["action"] == "talk" and size in ("medium", "close"))
            sh["talk_to_camera"] = is_talk
            total += sh["seconds"]; talk += sh["seconds"] if is_talk else 0.0
    if total and talk / total > TALK_CAP:
        # convert the longest talking shots to action shots until under the cap
        shots = sorted((s for sc in spec["scenes"] for s in sc["shots"] if s["talk_to_camera"]), key=lambda s: -s["seconds"])
        for s in shots:
            if talk / total <= TALK_CAP:
                break
            s["to_camera"] = False; s["talk_to_camera"] = False; s["size"] = "full"; s["min_cam_m"] = MIN_CAM["full"]
            s["actions"][0]["action"] = "walk"; s["actions"][0]["runs_as"] = "walk"
            talk -= s["seconds"]; issues.append(f"shot {s['id']}: talking head over the {int(TALK_CAP*100)}% cap -> walk + voice-over")
    spec["runtime_s"] = round(total, 2); spec["talk_ratio"] = round(talk / total, 3) if total else 0.0
    spec["validated"] = True
    return spec, issues


def to_markdown(spec, issues=()):
    L = [f"# {spec.get('title', 'Untitled')}", "", f"**Logline:** {spec.get('logline', '')}", "",
         f"Runtime {spec.get('runtime_s')} s · talking-to-camera {int(100 * spec.get('talk_ratio', 0))}% (cap {int(TALK_CAP*100)}%) · music: {spec.get('music_mood', '-')}", "", "## Cast"]
    for c in spec["characters"]:
        L.append(f"- **{c['id']}** {c['gender']}, {c.get('age', 'adult')}, {c.get('body', 'average')} · skin {c['skin']} · hair {c['hair']} · "
                 f"{c['outfit']} {c.get('colour') or ''} — {c.get('why', '')}")
    for sc in spec["scenes"]:
        L += ["", f"## Scene {sc['id']} — {sc.get('location', sc['set'])} (set: {sc['set']}, mood: {sc.get('mood', 'neutral')})"]
        for sh in sc["shots"]:
            acts = ", ".join(f"{a['char']} {a['action']}" + (f" (as {a['runs_as']})" if a['runs_as'] != a['action'] else "") + (f" {a['direction']}" if a['direction'] != 'none' else "") for a in sh["actions"])
            ln = sh.get("line") or {}
            L.append(f"- **{sh['id']}** {sh['seconds']} s · {sh['size']} {sh['lens']}mm {sh['move']} · {acts}"
                     + (f" · *{ln.get('who', 'narrator')}:* \"{ln.get('text', '')}\"" if ln.get("text") else "")
                     + (f" · {sh['blocking']}" if sh.get("blocking") else ""))
    if issues:
        L += ["", "## Validator fixes", *[f"- {x}" for x in issues]]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    import sys
    s, iss = validate(json.load(open(sys.argv[1])))
    print(json.dumps(s, indent=1)); print("\n".join(iss), file=sys.stderr)
