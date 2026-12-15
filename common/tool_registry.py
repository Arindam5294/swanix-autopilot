"""Shared tool registry for Studio + Botbeat video engines.

Loads common/tool_registry.json (the 20 AI Motion Studio repos from the
stopsopai tweet) and exposes lookup helpers so both video generators can use
these tools as a knowledge base / capability hint.
"""
import json, pathlib

HERE = pathlib.Path(__file__).resolve().parent
_REG = None


def _load():
    global _REG
    if _REG is None:
        p = HERE / "tool_registry.json"
        _REG = json.load(open(p)) if p.exists() else {
            "categories": {}, "version": "0", "source": "missing", "fetched_at": ""}
    return _REG


def registry():
    return _load()


def categories():
    return list(_load()["categories"].keys())


def tools_in(cat):
    return _load()["categories"].get(cat, [])


def all_tools():
    out = []
    for cat, tools in _load()["categories"].items():
        for t in tools:
            out.append({**t, "category": cat})
    return out


def match(query):
    """Return tools whose name/description match the query (case-insensitive)."""
    q = query.lower()
    return [t for t in all_tools() if q in t["name"].lower() or q in t.get("description", "").lower()]


def video_prompt_bits():
    """Short summary to inject into a video prompt so the LLM knows the tools."""
    bits = []
    for cat in ("3d_generation", "animation_motion", "ai_agent_tooling", "audio_speech"):
        names = ", ".join(t["name"] for t in tools_in(cat))
        if names:
            bits.append(f"{cat.replace('_', ' ')}: {names}")
    return "; ".join(bits)


if __name__ == "__main__":
    print(f"Tool registry v{registry()['version']} — {registry()['source']}")
    print(f"{len(all_tools())} tools across {len(categories())} categories")
    for cat in categories():
        print(f"  {cat}: {len(tools_in(cat))} tools")
