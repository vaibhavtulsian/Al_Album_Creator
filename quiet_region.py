"""
quiet_region.py — find a calm patch of a photo to place a caption card,
or report that none exists (so the layout falls back to a whitespace caption).

This is what fixes "text printed over people's faces". Instead of a fixed
caption corner, we score a grid of candidate boxes by how visually QUIET
they are — low edge energy, low local variance, and (if a face detector is
available) zero face overlap. The calmest box that clears a threshold wins;
if nothing clears it, we return None and the page uses a margin caption.

Pure Pillow + numpy heuristic by default. If opencv is installed, we also
subtract face regions so a caption never lands on a face even when the
background behind the face is smooth.
"""

import numpy as np
from PIL import Image, ImageFilter

try:
    import cv2
    _FACE = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    _HAS_CV2 = True
except Exception:
    _HAS_CV2 = False


# candidate caption boxes in normalized photo coords (x, y, w, h).
# Bias toward edges/corners where calm regions usually are.
_CANDIDATES = [
    (0.05, 0.72, 0.55, 0.22),   # bottom-left
    (0.40, 0.72, 0.55, 0.22),   # bottom-right
    (0.05, 0.06, 0.55, 0.20),   # top-left
    (0.40, 0.06, 0.55, 0.20),   # top-right
    (0.05, 0.40, 0.45, 0.20),   # mid-left
    (0.50, 0.40, 0.45, 0.20),   # mid-right
]


def _energy_map(img):
    """Per-pixel 'busyness' in 0..1: blend of edge magnitude and local variance."""
    g = img.convert("L").resize((200, 200))
    edges = np.asarray(g.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
    # local variance via box blur of squared minus square of blurred
    arr = np.asarray(g, dtype=np.float32)
    blur = np.asarray(g.filter(ImageFilter.GaussianBlur(6)), dtype=np.float32)
    var = np.abs(arr - blur)
    e = edges / (edges.max() + 1e-6)
    v = var / (var.max() + 1e-6)
    return 0.6 * e + 0.4 * v   # 200x200 busyness map


def _face_mask(img):
    """1.0 where a face is, else 0.0, on a 200x200 grid. Empty if no cv2."""
    m = np.zeros((200, 200), dtype=np.float32)
    if not _HAS_CV2:
        return m
    cv = np.asarray(img.convert("L").resize((200, 200)))
    faces = _FACE.detectMultiScale(cv, scaleFactor=1.1, minNeighbors=5,
                                   minSize=(18, 18))
    for (x, y, w, h) in faces:
        # pad faces generously so captions avoid hair/shoulders too
        x0 = max(0, x - w // 4); y0 = max(0, y - h // 4)
        x1 = min(200, x + w + w // 4); y1 = min(200, y + h + h // 4)
        m[y0:y1, x0:x1] = 1.0
    return m


def find_quiet_region(image_path, threshold=0.16):
    """Return (rect, score, is_dark) for the calmest caption box, or
    (None, best_score, is_dark) if no box is calm enough.

    rect is normalized (x, y, w, h) within the photo.
    is_dark indicates whether that region is dark (caption text should be light).
    threshold: max allowed mean busyness for a box to qualify (lower = stricter).
    """
    try:
        img = Image.open(image_path).convert("RGB")
    except Exception:
        return None, 1.0, False

    energy = _energy_map(img)
    faces = _face_mask(img)
    busy = np.clip(energy + faces, 0, 1)   # faces count as maximally busy

    lum = np.asarray(img.convert("L").resize((200, 200)), dtype=np.float32) / 255.0

    best = None
    best_score = 1.0
    best_dark = False
    for (x, y, w, h) in _CANDIDATES:
        x0, y0 = int(x * 200), int(y * 200)
        x1, y1 = int((x + w) * 200), int((y + h) * 200)
        patch = busy[y0:y1, x0:x1]
        if patch.size == 0:
            continue
        score = float(patch.mean())
        if score < best_score:
            best_score = score
            best = (x, y, w, h)
            best_dark = float(lum[y0:y1, x0:x1].mean()) < 0.45

    if best is not None and best_score <= threshold:
        return best, best_score, best_dark
    return None, best_score, best_dark


def dominant_background(image_path, dark_default=(26, 24, 22),
                        light_default=(244, 241, 236)):
    """Sample a page background color from the photo: returns an RGB tuple.
    Night/dark photos -> near-black page; bright photos -> warm cream.
    Matches the manual albums' photo-driven backgrounds."""
    try:
        img = Image.open(image_path).convert("RGB").resize((64, 64))
    except Exception:
        return light_default
    arr = np.asarray(img, dtype=np.float32)
    mean_lum = arr.mean() / 255.0
    if mean_lum < 0.32:
        # dark album page: a desaturated dark version of the photo's mean
        c = arr.reshape(-1, 3).mean(0)
        c = c * 0.4 + np.array(dark_default) * 0.6
        return tuple(int(v) for v in c)
    # light page: warm cream, nudged slightly toward photo hue
    c = arr.reshape(-1, 3).mean(0)
    c = np.array(light_default) * 0.82 + c * 0.18
    return tuple(int(min(255, v)) for v in c)
