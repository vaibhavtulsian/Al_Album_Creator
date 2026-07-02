"""
page_packer.py — v5: flat packing with cross-event and cross-sub-event penalties.

1. OVER-FILL: pages should breathe. 1-2 photos cheap, 3 costs, 4-5 more.
2. CROSS-EVENT PENALTY: strong penalty for putting photos from different events on the same page.
3. LONELY PENALTY: penalty for 1-photo pages, nudging toward denser pages unless fullness wins.
"""

MAX_PER_PAGE = 5

_FILL = {1: 0.15, 2: 0.30, 3: 0.85, 4: 1.7, 5: 2.6}
LONELY = 0.55
CROSS_EVENT_PEN = 5.0
CROSS_SUB_EVENT_PEN = 1.0 # Slight penalty to keep similar photos grouped

def _fill(k):
    return _FILL.get(k, _FILL[max(_FILL)] + 1.8 * (k - max(_FILL)))

def _pack_dp(photos, prefer=None):
    n = len(photos)
    if n <= 0: return []
    
    INF = float("inf")
    best = {0: (0.0, [])}
    
    for rem in range(1, n + 1):
        bcost, bsizes = INF, None
        
        for k in range(1, min(MAX_PER_PAGE, rem) + 1):
            prev_cost, prev_sizes = best[rem - k]
            cost = prev_cost + _fill(k)
            
            # The proposed page is photos[rem - k : rem]
            page_photos = photos[rem - k : rem]
            
            # Check for cross-event
            event_ids = set(p.get('event_id', -1) for p in page_photos)
            if len(event_ids) > 1:
                cost += CROSS_EVENT_PEN
            
            # Check for cross-sub-event
            # We add penalty for every unique sub-event beyond the first, 
            # to discourage breaking similar photo groups unnecessarily, 
            # while still allowing it if DP prefers it.
            sub_event_ids = set(p.get('sub_event_id', -1) for p in page_photos if p.get('sub_event_id', -1) != -1)
            if len(sub_event_ids) > 1:
                cost += CROSS_SUB_EVENT_PEN * (len(sub_event_ids) - 1)
                
            # lonely penalty: a size-1 page, if it could have been part of an event
            # (To avoid penalizing single-photo events, only penalize if adjacent photos share event)
            if k == 1 and n > 1:
                p_cur = page_photos[0]
                ev_id = p_cur.get('event_id', -1)
                shares_event = False
                if rem - 1 > 0 and photos[rem - 2].get('event_id', -1) == ev_id:
                    shares_event = True
                if rem < n and photos[rem].get('event_id', -1) == ev_id:
                    shares_event = True
                if shares_event:
                    cost += LONELY
                    
            if prefer:
                cost += 5.0 * abs(k - prefer)
                
            if cost < bcost:
                bcost, bsizes = cost, prev_sizes + [k]
                
        best[rem] = (bcost, bsizes)
        
    return best[n][1]

def pack_pages(photos, target_pages=0):
    n = len(photos)
    if n == 0: return []

    prefer = None
    if target_pages > 0:
        prefer = max(1.0, float(n) / target_pages)

    def build(pref):
        sizes = _pack_dp(photos, pref)
        out, i = [], 0
        for k in sizes:
            out.append(photos[i:i + k])
            i += k
        return out

    pages = build(prefer)

    if target_pages > 0:
        cur = pages
        p = prefer
        for _ in range(6):
            diff = len(cur) - target_pages
            if abs(diff) <= max(1, int(0.15 * target_pages)):
                break
            p = (p or 2.0) * (1.15 if diff > 0 else 0.87)
            p = max(1.0, min(p, float(MAX_PER_PAGE)))
            cand = build(p)
            if abs(len(cand) - target_pages) < abs(len(cur) - target_pages):
                cur = cand
            else:
                break
        pages = cur
        
    return pages
