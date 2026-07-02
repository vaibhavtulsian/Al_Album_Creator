"""
layout_tiebreak.py — optional Gemini tiebreak for layout toss-ups.

Text-only: sends the two candidate templates' descriptions + the page's
photo orientation signature + the caption. Returns the chosen template
NAME. Called by layout_scorer.choose_layout ONLY when the top two rule
scores are within TIE_MARGIN, so it fires on a handful of pages, not all.

Cost: ~400 input + ~10 output tokens per tiebreak. On a 40-page album,
expect maybe 3-8 calls total. Effectively free; mainly adds a little
latency under your 4s rate-limit pacing.
"""

import os

try:
    from google import genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False


def _describe(t):
    slots = t["slots"]
    return (f"{t['name']}: {len(slots)} photos, "
            f"caption style '{t['caption']['style']}', "
            f"designed for orientation '{t['sig']}', "
            f"hero slot: {'yes' if t.get('hero') is not None else 'no'}")


def make_gemini_tiebreaker(model="gemini-2.5-flash-lite"):
    """Return a callable(tA, tB, sig, caption)->name, or None if unavailable."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not (GENAI_AVAILABLE and api_key):
        return None
    client = genai.Client(api_key=api_key)

    def tiebreak(tA, tB, sig, caption):
        prompt = (
            "You are laying out a photo album page. Two layouts fit equally "
            "well by the math. Pick the one that will look more intentional "
            "and visually interesting for these photos.\n\n"
            f"Photos orientation signature: {sig['sig']} "
            f"(L=landscape, P=portrait, S=square), {sig['n']} photos, "
            f"{'a standout hero photo present' if sig['hero_idx'] is not None else 'no clear hero'}.\n"
            f"Caption text: \"{caption}\"\n\n"
            f"Option A — {_describe(tA)}\n"
            f"Option B — {_describe(tB)}\n\n"
            "Answer with ONLY the layout name (A's or B's exact name)."
        )
        resp = client.models.generate_content(model=model, contents=prompt)
        txt = (resp.text or "").strip()
        # return whichever name appears; default to A
        if tB["name"] in txt:
            return tB["name"]
        return tA["name"]

    return tiebreak
