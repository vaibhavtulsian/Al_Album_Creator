"""
arranger.py — v5: cluster-aware packing + orientation-correct TROVE matching.

Aspect ratios are read from the UPRIGHT display image (main.py already applied
any 0/90/180/270 rotation to the display jpeg), so a sideways portrait is
matched as a portrait. choose_layout then prefers a TROVE template and only
self-arranges on a clear mismatch.
"""
import math
from datetime import timedelta
from PIL import Image, ImageOps
from layout_scorer import choose_layout
from page_packer import pack_pages

def haversine(lat1, lon1, lat2, lon2):
    """Calculate the great circle distance in kilometers between two points on the earth."""
    R = 6371.0 # Earth radius in kilometers
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def _upright_ar(photo):
    """Aspect ratio of the UPRIGHT image. Uses the display jpeg (already
    rotation-corrected by main.py). Applies EXIF transpose as a safety net so
    orientation is always one of the four right-angle states, never tilted."""
    path = photo.get('display_path', photo.get('path'))
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)  # honor any remaining EXIF orientation
            return im.width / im.height
    except Exception:
        return 1.0


def _get_location_for_group(photos):
    loc = {}
    for p in photos:
        l = p.get('metadata', {}).get('location_name', '')
        if l: loc[l] = loc.get(l, 0) + 1
    return max(loc, key=loc.get) if loc else ''


def _split_events(photos_data, hours):
    events, cur = [], []
    for p in photos_data:
        if not cur: cur.append(p); continue
        
        prev = cur[-1]
        time_gap = p['metadata']['timestamp'] - prev['metadata']['timestamp']
        
        lat_cur = p.get('metadata', {}).get('latitude')
        lon_cur = p.get('metadata', {}).get('longitude')
        lat_prev = prev.get('metadata', {}).get('latitude')
        lon_prev = prev.get('metadata', {}).get('longitude')
        
        # Calculate distance (default to 0 if no GPS data)
        dist = 0.0
        if lat_cur is not None and lon_cur is not None and lat_prev is not None and lon_prev is not None:
            dist = haversine(lat_prev, lon_prev, lat_cur, lon_cur)
        
        # 1. Calendar date change: split if different day AND time gap > 3 hours
        #    (3hr threshold protects midnight crossovers like 11PM → 1AM)
        date_changed = p['metadata']['timestamp'].date() != prev['metadata']['timestamp'].date()
        if date_changed and time_gap > timedelta(hours=3):
            split = True
        # 2. Keep same event if EITHER close in time OR close in distance
        elif time_gap < timedelta(hours=4) or dist < 2.0:
            split = False
        # 3. Both far in time and distance → split
        else:
            split = True
        
        if split:
            events.append(cur); cur = [p]
        else: cur.append(p)
    if cur: events.append(cur)
    return events


def create_album_layout(photos_data, time_threshold_hours=4, target_pages=0):
    if not photos_data: return []
    events = _split_events(photos_data, time_threshold_hours)
    
    flat_photos = []
    for ev in events:
        # Group similar photos together, but put 'noise' (-1) at the end
        ev = sorted(ev, key=lambda x: (x.get('sub_event_id', -1) == -1, x.get('sub_event_id', -1)))
        flat_photos.extend(ev)
        
    packed = pack_pages(flat_photos, target_pages=target_pages)

    album_pages, recent = [], []
    for idx, page_photos in enumerate(packed):
        for p in page_photos:
            if 'ar' not in p: p['ar'] = _upright_ar(p)
        choice = choose_layout(page_photos, recent=recent)
        if choice['mode'] == 'trove':
            recent.append({'id': choice['template']['id'],
                           'cap_style': choice['template']['caption']['style']})
            layout_id = choice['template']['id']
        else:
            recent.append({'id': 'self', 'cap_style': choice['selflayout']['caption']['style']})
            layout_id = 'self'
        album_pages.append({
            'page_number': idx + 1,
            'layout_choice': choice,
            'layout': layout_id,
            'photos': page_photos,
            'location': _get_location_for_group(page_photos),
            'event_time': page_photos[0]['metadata']['timestamp'],
        })
    return album_pages
