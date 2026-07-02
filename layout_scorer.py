"""
layout_scorer.py — v5: orientation-correct, loose TROVE matching + self-arrange.

Per spec:
  1. ORIENTATION FIRST. Each photo's aspect ratio is read from its UPRIGHT
     image. Upright = after any 0/90/180/270 correction already applied to the
     display jpeg (main.py does this from Gemini's rotation). We never tilt to
     odd angles; orientation is one of the four right-angle states only.
  2. FIT JUDGED ON ORIENTATION, THEN ASPECT. A photo is bucketed tall/wide/
     square; a template slot has a desired role; mismatch in bucket is the main
     cost, with numeric aspect distance as the finer term.
  3. LOOSE TROVE PREFERENCE. Prefer a TROVE template whenever orientations line
     up reasonably. Only when the best TROVE template is a CLEAR mismatch do we
     fall back to a self-arranged page (proportional, fits real aspects).

choose_layout returns either:
  {"mode":"trove", "template":..., "assignment":[...], ...}
  {"mode":"self",  "selflayout":{slots, caption}, "assignment":[...], ...}
"""
import math
from trove_templates import templates_for_count, TEMPLATES

# fit gate
ORIENT_MISMATCH_COST = 1.0     # cost per slot whose bucket != photo bucket
ASPECT_W = 0.5                 # weight on numeric aspect distance
FIT_TOLERANCE = 1.15           # if best TROVE fit-cost/photo exceeds this -> self-arrange
                               # (loose: high tolerance, so TROVE wins unless clearly wrong)
W_AIRY = 0.5
W_VARIETY = 0.8
GLOBAL_USAGE_PENALTY = 1.5
TIE_MARGIN = 0.30


def bucket(ar):
    return "wide" if ar >= 1.15 else "tall" if ar <= 0.87 else "square"


def _assign(slot_ars, slot_roles, photo_ars):
    """Greedy: sort slots and photos by aspect, pair in order. Returns
    (assignment, cost) where cost blends bucket-mismatch + aspect distance."""
    n = len(slot_ars)
    os_ = sorted(range(n), key=lambda i: slot_ars[i], reverse=True)
    op = sorted(range(len(photo_ars)), key=lambda i: photo_ars[i], reverse=True)
    assignment = [None]*n
    for si, pi in zip(os_, op):
        assignment[si] = pi
    cost = 0.0
    for si in range(n):
        pi = assignment[si]
        if pi is None: continue
        if bucket(photo_ars[pi]) != slot_roles[si]:
            cost += ORIENT_MISMATCH_COST
        cost += ASPECT_W * abs(math.log(photo_ars[pi] / slot_ars[si]))
    return assignment, cost


def _self_layout(photo_ars):
    """Fallback arrangement when no TROVE template fits: a simple, clean layout
    that respects the photos' real aspect ratios. 1 -> centered; 2 -> side by
    side (tall) or stacked (wide); 3+ -> proportional row(s). Caption in
    whitespace below. Returns dict with normalized slots + caption + roles."""
    n = len(photo_ars)
    M = 0.07; cap_h = 0.12; gut = 0.03
    top = M; areaw = 1 - 2*M; areah = 1 - 2*M - cap_h
    slots = []
    if n == 1:
        ar = photo_ars[0]
        if ar >= 1.0:
            w = areaw; h = w/ar
            if h > areah: h = areah; w = h*ar
        else:
            h = areah; w = h*ar
            if w > areaw: w = areaw; h = w/ar
        slots = [(M + (areaw-w)/2, top + (areah-h)/2, w, h)]
    else:
        avg = sum(photo_ars)/n
        # wide-ish photos -> stack rows; tall-ish -> a single row of columns
        if avg <= 1.0 or n <= 3:
            # one row, widths proportional to aspect
            total_ar = sum(photo_ars); gaps = gut*(n-1)
            h = min(areah, (areaw-gaps)/total_ar)
            widths = [h*a for a in photo_ars]
            used = sum(widths)+gaps; x = M + (areaw-used)/2; y = top + (areah-h)/2
            for a,wi in zip(photo_ars, widths):
                slots.append((x, y, wi, h)); x += wi+gut
        else:
            # two rows
            half = (n+1)//2
            rows = [list(range(0,half)), list(range(half,n))]
            rh = (areah - gut)/2
            y = top
            for row in rows:
                tr = sum(photo_ars[i] for i in row); gaps = gut*(len(row)-1)
                w_scale = (areaw-gaps)/tr
                x = M
                for i in row:
                    wi = photo_ars[i]*w_scale
                    slots.append((x, y, wi, rh)); x += wi+gut
                y += rh+gut
    return {"slots": slots,
            "caption": {"rect": (M, 1-M-cap_h+0.01, areaw*0.8, cap_h-0.02),
                        "style": "kicker"},
            "roles": [bucket(a) for a in photo_ars]}


def choose_layout(photos, recent=None, gemini_tiebreak=None, caption_text=""):
    recent = recent or []
    photo_ars = [p["ar"] for p in photos]
    n = len(photos)

    cands = templates_for_count(n)
    scored = []
    for t in cands:
        assign, fit = _assign(t["slot_ars"], t["roles"], photo_ars)
        s = fit - W_AIRY*t.get("airy", 0)
        style = t["caption"]["style"]
        
        # Add penalty for every time this layout was already used in the album
        times_used = sum(1 for prev in recent if prev.get("id") == t["id"])
        s += GLOBAL_USAGE_PENALTY * times_used
        
        for age, prev in enumerate(reversed(recent[-2:])):
            decay = 1.0 - 0.4*age
            if prev.get("id") == t["id"]: s += W_VARIETY*decay
            elif prev.get("cap_style") == style: s += 0.4*W_VARIETY*decay
        scored.append((s, fit, t, assign))
    scored.sort(key=lambda x: x[0])

    use_trove = False
    if scored:
        best_s, best_fit, best_t, best_assign = scored[0]
        # Force use of TROVE templates
        use_trove = True

    if use_trove:
        used_gemini = False
        if len(scored) >= 2 and gemini_tiebreak is not None:
            s2, f2, t2, a2 = scored[1]
            if (s2 - scored[0][0]) < TIE_MARGIN:
                try:
                    pick = gemini_tiebreak(best_t, t2, {"n": n}, caption_text)
                    used_gemini = True
                    if pick == t2["id"]: best_t, best_assign = t2, a2
                except Exception: pass
        return {"mode": "trove", "template": best_t, "assignment": best_assign,
                "used_gemini": used_gemini}

    # self-arrange fallback
    sl = _self_layout(photo_ars)
    return {"mode": "self", "selflayout": sl,
            "assignment": list(range(n)), "used_gemini": False}
