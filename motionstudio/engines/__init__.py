"""Render engines. Each module exposes render(plan, out_mp4, work) -> out_mp4 (silent video, exact plan length)."""
import importlib

MODULES = {"remotion": "remotion", "threejs": "threejs", "manim": "manim_engine", "motion-canvas": "motioncanvas",
           "hyperframes": "hyperframes", "montage": "montage", "veo": "veo",
           "cinema": "cinema", "character": "cinema", "mix": "mix"}


def get(name):
    return importlib.import_module(f"engines.{MODULES[name]}")
