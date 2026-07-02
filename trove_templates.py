"""
trove_templates.py — TROVE layout library loaded from EXACT pptx geometry.

Slots, caption rects, and per-slot aspect roles are read from
trove_geometry.json (extracted from the source .pptx), so arrangements match
the real templates rather than approximations.
"""
import json, os

_HERE = os.path.dirname(__file__)
_G = json.load(open(os.path.join(_HERE, "trove_geometry.json")))

def _clip_ar(ar):
    return max(0.25, min(ar, 3.0))  # ignore sliver artifacts

TEMPLATES = []
for tid, v in sorted(_G.items()):
    TEMPLATES.append({
        "id": tid,
        "count": v["count"],
        "slots": [tuple(s) for s in v["slots"]],
        "roles": v["roles"],
        "slot_ars": [_clip_ar(a) for a in v["slot_ars"]],
        "caption": {"rect": tuple(v["caption_rect"]) if v["caption_rect"] else (0.1,0.86,0.7,0.1),
                    "style": v.get("caption_style", "kicker")},
        # airy ≈ fraction of page that is NOT photo (whitespace)
        "airy": round(1.0 - sum(s[2]*s[3] for s in v["slots"]), 3),
    })

def templates_for_count(n):
    return [t for t in TEMPLATES if t["count"] == n]

def all_counts():
    return sorted({t["count"] for t in TEMPLATES})
