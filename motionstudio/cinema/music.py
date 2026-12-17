"""Licensed, recorded royalty-free music only (no generated/synthesized music).

Default catalogue: Kevin MacLeod (incompetech.com), Creative Commons Attribution 4.0. Every run writes the
required credit line to credits.txt and the job summary. Users can also pass their own track URL / file
(they are responsible for its licence; we record what they gave us)."""
import pathlib, shutil, urllib.parse, urllib.request

CC_BY = "Licensed under Creative Commons: By Attribution 4.0 License http://creativecommons.org/licenses/by/4.0/"
BASE = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"
# name -> (file on incompetech, mood). BPM is measured from the audio at run time (beats.py).
CATALOG = {
    "funkorama": ("Funkorama", "party, funk, groovy"),
    "local-forecast": ("Local Forecast - Elevator", "light, comedic, lounge"),
    "monkeys-spinning-monkeys": ("Monkeys Spinning Monkeys", "silly, comedic, bouncy"),
    "disco-con-tutti": ("Disco con Tutti", "disco, party, upbeat"),
    "sneaky-snitch": ("Sneaky Snitch", "sneaky, comedic"),
    "fluffing-a-duck": ("Fluffing a Duck", "goofy, comedic"),
    "investigations": ("Investigations", "tense, mystery"),
    "inspired": ("Inspired", "uplifting, cinematic"),
}
MOOD_DEFAULT = {"party": "funkorama", "comedy": "monkeys-spinning-monkeys", "calm": "local-forecast", "tense": "investigations", "epic": "inspired"}


def credit(title):
    return f'"{title}" Kevin MacLeod (incompetech.com)\n{CC_BY}'


def fetch(choice, work, mood="party"):
    """choice: none | auto | <catalog key> | http(s) URL | local path. -> (path or None, credit text)."""
    choice = (choice or "none").strip()
    if choice.lower() in ("", "none", "off", "false"):
        return None, ""
    work = pathlib.Path(work)
    if choice.lower() == "auto":
        choice = MOOD_DEFAULT.get(mood, "funkorama")
    if choice in CATALOG:
        title = CATALOG[choice][0]
        url = BASE + urllib.parse.quote(title) + ".mp3"
        dst = work / f"music_{choice}.mp3"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (motion-cinema)"})
        with urllib.request.urlopen(req, timeout=120) as r, open(dst, "wb") as f:
            shutil.copyfileobj(r, f)
        return str(dst), credit(title)
    if choice.startswith(("http://", "https://")):
        dst = work / "music_user"
        req = urllib.request.Request(choice, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r, open(dst, "wb") as f:
            shutil.copyfileobj(r, f)
        return str(dst), f"Music: user-supplied track ({choice}) - licence as provided by the user"
    p = pathlib.Path(choice)
    if p.exists():
        return str(p), f"Music: user-supplied file {p.name} - licence as provided by the user"
    raise ValueError(f"unknown music choice {choice!r}; use none, auto, a URL, a file or one of {', '.join(CATALOG)}")
