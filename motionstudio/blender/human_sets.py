"""Per-scene sets for the realistic-human pipeline (pure Python, shared by human_setup.py and human_shot.py).

A brief's "set" may name a preset and a mood:   "set": {"preset": "street", "mood": "night"}
resolve(set) fills in the Poly Haven CC0 HDRI + floor texture, the set mode and the light rig; explicit keys in the
brief always win. Without "preset" the set is left exactly as given (legacy studio cyclorama).

mode "studio": cyclorama (floor bends into a back wall), HDRI only lights the scene.
mode "hdri":   the HDRI is the visible backdrop (2k), a textured ground disc fades out into it (no visible edge).
Every id below was checked to exist on api.polyhaven.com (2026-12-19); all Poly Haven assets are CC0 1.0.
"""

PRESETS = {
    "studio":      {"hdri": "studio_small_08", "floor": "concrete_floor_worn_001", "mode": "studio", "hdri_strength": 0.35,
                    "floor_tint": [0.4, 0.4, 0.42], "floor_scale": 0.33, "mood": "neutral"},
    "street":      {"hdri": "urban_street_01", "floor": "asphalt_02", "mode": "hdri", "hdri_strength": 1.0, "floor_scale": 0.25, "mood": "day"},
    "night_street": {"hdri": "modern_evening_street", "floor": "asphalt_02", "mode": "hdri", "hdri_strength": 1.2, "floor_scale": 0.25, "mood": "night"},
    "room":        {"hdri": "small_empty_room_1", "floor": "laminate_floor_02", "mode": "hdri", "hdri_strength": 1.0, "floor_scale": 0.5,
                    "ground_radius": 3.2, "mood": "warm"},
    "office":      {"hdri": "unfinished_office_night", "floor": "floor_tiles_06", "mode": "hdri", "hdri_strength": 1.2, "floor_scale": 0.4,
                    "ground_radius": 5.0, "mood": "cold"},
    "rooftop":     {"hdri": "rooftop_night", "floor": "concrete_floor_02", "mode": "hdri", "hdri_strength": 1.2, "floor_scale": 0.3, "mood": "night"},
    "forest":      {"hdri": "forest_slope", "floor": "forrest_ground_01", "mode": "hdri", "hdri_strength": 0.9, "floor_scale": 0.3, "mood": "day"},
    "arena":       {"hdri": "stadium_01", "floor": "sparse_grass", "mode": "hdri", "hdri_strength": 1.0, "floor_scale": 0.3, "mood": "day"},
    "battlefield": {"hdri": "dikhololo_night", "floor": "rocky_terrain_02", "mode": "hdri", "hdri_strength": 1.4, "floor_scale": 0.3, "mood": "tense"},
}

# mood -> light rig: (key energy x, key colour), (fill x, colour), (rim x, colour), hdri strength x, exposure offset
MOODS = {
    "neutral": {"key": (1.0, (1.0, 0.9, 0.8)), "fill": (1.0, (0.82, 0.9, 1.0)), "rim": (1.0, (1.0, 0.95, 0.9)), "hdri": 1.0, "exposure": 0.0},
    "day":     {"key": (1.1, (1.0, 0.93, 0.84)), "fill": (0.8, (0.85, 0.92, 1.0)), "rim": (0.7, (1.0, 0.97, 0.92)), "hdri": 1.0, "exposure": 0.0},
    "warm":    {"key": (1.0, (1.0, 0.8, 0.6)), "fill": (0.7, (1.0, 0.88, 0.75)), "rim": (0.8, (1.0, 0.85, 0.7)), "hdri": 0.9, "exposure": 0.0},
    "cold":    {"key": (0.9, (0.85, 0.92, 1.0)), "fill": (0.8, (0.75, 0.85, 1.0)), "rim": (1.0, (0.8, 0.9, 1.0)), "hdri": 1.0, "exposure": -0.1},
    "night":   {"key": (0.7, (0.75, 0.82, 1.0)), "fill": (0.4, (0.55, 0.65, 1.0)), "rim": (1.3, (0.6, 0.85, 1.0)), "hdri": 0.8, "exposure": -0.2},
    "tense":   {"key": (0.9, (1.0, 0.85, 0.7)), "fill": (0.25, (0.7, 0.75, 0.9)), "rim": (1.4, (1.0, 0.6, 0.45)), "hdri": 0.7, "exposure": -0.25},
}


def resolve(st):
    st = dict(st or {})
    p = st.get("preset")
    if not p:
        return st
    base = dict(PRESETS.get(p, PRESETS["studio"]))
    base.update({k: v for k, v in st.items() if v is not None})
    base["mood"] = base.get("mood") if base.get("mood") in MOODS else "neutral"
    return base


def rig(st):
    """Light rig multipliers/colours for a resolved set (neutral for legacy sets)."""
    return MOODS.get((st or {}).get("mood", "neutral"), MOODS["neutral"])


def floor_ids(st):
    return st.get("floor", "concrete_floor_worn_001")


def hdri_res(st):
    return "2k" if st.get("mode") == "hdri" else "1k"
