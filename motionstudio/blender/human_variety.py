"""Pure-Python character-variety helpers (no Blender): used by human.py (build) and human_setup.py (downloads)."""


# Our own weighting of MakeHuman's CC0 macro targets (no MakeHuman code): gender x ethnicity x age shape plus one
# universal muscle/weight target per age. Legacy briefs (no age/build/ethnicity) keep the exact old weights.
AGES = {"young": {"young": 1.0}, "adult": {"young": 0.6, "old": 0.4}, "middle": {"young": 0.45, "old": 0.55}, "old": {"old": 1.0}}
BUILDS = {"slim": ("averagemuscle", "minweight", 0.8), "average": ("averagemuscle", "averageweight", 0.6),
          "athletic": ("maxmuscle", "minweight", 0.45), "muscular": ("maxmuscle", "averageweight", 0.7),
          "heavy": ("averagemuscle", "maxweight", 0.6)}
ETHNIC = ("caucasian", "african", "asian")


def macro_targets(spec):
    """[(target file name, weight)] for a character spec: body male|female, ethnicity, age, build."""
    g = "female" if spec.get("body", "male") == "female" else "male"
    if not any(k in spec for k in ("age", "build", "ethnicity")):
        return [(f"caucasian-{g}-young.target", 1.0), (f"universal-{g}-young-maxmuscle-minweight.target", float(spec.get("muscle", 0.3)))]
    eth = spec.get("ethnicity", "caucasian"); eth = eth if eth in ETHNIC else "caucasian"
    ages = AGES.get(spec.get("age", "young"), AGES["young"])
    m, w, k = BUILDS.get(spec.get("build", "average"), BUILDS["average"])
    out = []
    for a, wa in ages.items():
        out.append((f"{eth}-{g}-{a}.target", wa))
        out.append((f"universal-{g}-{a}-{m}-{w}.target", wa * k))
    return out


def default_skin(spec):
    """MakeHuman CC0 skin matching gender/ethnicity/age when the spec names none."""
    g = "female" if spec.get("body", "male") == "female" else "male"
    eth = spec.get("ethnicity", "caucasian"); eth = eth if eth in ETHNIC else "caucasian"
    a = {"young": "young", "adult": "young", "middle": "middleage", "old": "old"}.get(spec.get("age", "young"), "young")
    if eth == "caucasian" and a == "young":
        return "young_caucasian_male2" if g == "male" else "young_caucasian_female"
    return f"{a}_{eth}_{g}"


