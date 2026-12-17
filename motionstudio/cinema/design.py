"""Design system first, animation second.

Before any shot is planned, the director commits to one design system for the whole film: palette,
accent, title typography, film look (grade), lighting key, camera grammar, caption style. That
"pick the design system before you build" step is the workflow OpenDesign teaches
(nexu-io/open-design, Apache-2.0); the systems below are original to this project.

The film look names are shared with web/src/cinema/looks.js (LOOKS).
"""
import re

LOOKS = ["clean", "teal-orange", "neon-night", "warm-tungsten", "pastel-print", "bleach-bypass", "kodak-70s", "moonlight", "noir", "toon-pop"]

SYSTEMS = {
    "night-out": {  # parties, nightlife, memes about missing out
        "look": "neon-night", "accent": "#ffd166", "palette": ["#ff2bd6", "#22d3ee", "#facc15", "#8b5cf6"],
        "title": "kinetic", "lighting": "low-key neon, motivated practicals", "grammar": "energetic: orbit, handheld, whip pans, cuts on the beat",
        "music_mood": "party",
    },
    "late-study": {  # exams, studying, work at night
        "look": "warm-tungsten", "accent": "#ffd166", "palette": ["#f59e0b", "#1e3a8a", "#f8fafc"],
        "title": "kinetic", "lighting": "single warm desk lamp + cool spill", "grammar": "patient: slow push-ins, rack focus, locked-off wides",
        "music_mood": "calm",
    },
    "storybook": {  # cartoon / kids / wholesome
        "look": "toon-pop", "accent": "#ff6b6b", "palette": ["#ffd166", "#06d6a0", "#118ab2", "#ef476f"],
        "title": "card", "lighting": "soft daylight key, warm bounce", "grammar": "playful: crane moves, push-ins on reactions",
        "music_mood": "comedy",
    },
    "paper-diorama": {  # papercraft style
        "look": "pastel-print", "accent": "#e76f51", "palette": ["#e9c46a", "#f4a261", "#2a9d8f", "#264653"],
        "title": "card", "lighting": "one low side key, coloured soft shadows", "grammar": "macro lens looking down, tilt-shift focus band, calm moves",
        "music_mood": "calm",
    },
    "cinematic-drama": {
        "look": "teal-orange", "accent": "#7dd3fc", "palette": ["#0ea5e9", "#f97316", "#0f172a"],
        "title": "kinetic", "lighting": "contrasty key + rim", "grammar": "classic coverage: wide, medium, close-up, slow dolly",
        "music_mood": "epic",
    },
    "noir": {"look": "noir", "accent": "#e5e7eb", "palette": ["#111827", "#e5e7eb"], "title": "card", "lighting": "hard side light",
             "grammar": "low angles, dutch roll, slow push", "music_mood": "tense"},
}

KEYWORDS = [
    ("night-out", r"\b(party|partying|club|dance|dancing|disco|dj|night ?out|celebrat)"),
    ("late-study", r"\b(gate|exam|study|studying|padhai|upsc|neet|jee|cat|semester|office|work(ing)?|deadline|assignment)"),
    ("noir", r"\b(noir|detective|mystery|crime)"),
    ("storybook", r"\b(kids?|cute|wholesome|story ?book|fairy)"),
    ("cinematic-drama", r"\b(epic|drama|cinematic|trailer)"),
]


def pick(brief, style, look=None):
    """-> design dict. Order: explicit style rules > keywords > default. A named look always wins for the grade."""
    text = (brief or "").lower()
    name = None
    if style == "papercraft":
        name = "paper-diorama"
    else:
        hits = [n for n, rx in KEYWORDS if re.search(rx, text)]
        # the in-this-town meme contrasts a party with the lone character: the party sets the system
        name = hits[0] if hits else ("storybook" if style == "cartoon" else "cinematic-drama")
    d = dict(SYSTEMS[name], name=name)
    if style == "cartoon" and d["look"] in ("bleach-bypass", "noir"):
        d["look"] = "toon-pop"
    if look and look != "auto":
        if look not in LOOKS:
            raise ValueError(f"unknown look {look!r}; choose one of {', '.join(LOOKS)}")
        d["look"] = look
        d["look_forced"] = True
    return d
