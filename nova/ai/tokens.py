"""Nova AI: spot tokens and bubbles on the field around the player.

Tokens in Bee Swarm lie flat on the ground as round, brightly coloured discs; bubbles are pale
blue spheres. This detector looks for round, saturated or bright-white blobs in the play area,
ignoring the HUD, and returns them nearest-first. Each blob is then compared with the real token
and item icons (colour mix + picture) to tell which token it is; when Nova isn't sure it falls
back to the token's colour ("color:red"...). The `dataset` helper saves frames for training later."""
import time
from pathlib import Path

import cv2
import numpy as np

from ..settings import CONFIG_DIR

DATASET = CONFIG_DIR / "dataset"


def detect(frame, max_items=8):
    """Return [(x, y, kind, score)] in screen pixels, nearest to the player first."""
    H, W = frame.shape[:2]
    # play area: skip the top HUD, the hotbar at the bottom and the chat/side panels
    y0, y1, x0, x1 = int(H * 0.30), int(H * 0.86), int(W * 0.12), int(W * 0.88)
    area = frame[y0:y1, x0:x1]
    hsv = cv2.cvtColor(area, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)

    # flowers are saturated too, so look for blobs that are both saturated/bright AND have a bright rim
    token_mask = ((s > 150) & (v > 170)) | ((s < 40) & (v > 235))
    bubble_mask = (h > 85) & (h < 110) & (s > 40) & (s < 140) & (v > 200)
    found = []
    for kind, mask in (("token", token_mask), ("bubble", bubble_mask)):
        m = mask.astype(np.uint8) * 255
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        min_area = (W / 1920) ** 2 * 180
        max_area = (W / 1920) ** 2 * 6000
        for c in contours:
            area_px = cv2.contourArea(c)
            if not (min_area <= area_px <= max_area):
                continue
            (cx, cy), r = cv2.minEnclosingCircle(c)
            x, y, w, hh = cv2.boundingRect(c)
            fill = area_px / (np.pi * r * r + 1e-6)
            aspect = w / max(1, hh)
            # tokens are seen at an angle: ellipses 1.0-2.6 wide, well filled
            if fill < 0.55 or not (0.8 <= aspect <= 2.8):
                continue
            score = fill * min(1.0, area_px / (min_area * 4))
            if kind == "token":
                key, sim = classify(area[y:y + hh, x:x + w])
                kind = key if key else "color:" + color_class(area, c)
            found.append((int(cx + x0), int(cy + y0), kind, round(float(score), 2)))
    px, py = W / 2, H * 0.62      # roughly where the character stands with Natro's camera
    found.sort(key=lambda t: (t[0] - px) ** 2 + (t[1] - py) ** 2)
    return found[:max_items]


COLORS = ["red", "blue", "yellow", "white", "green", "purple", "pink"]
SIZE = 20
_TEMPLATES = None


def _features(bgr, alpha=None):
    """(hue/saturation histogram, small normalised picture) used to compare a token with an icon."""
    img = cv2.resize(bgr, (SIZE, SIZE), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = None if alpha is None else (cv2.resize(alpha, (SIZE, SIZE)) > 128).astype(np.uint8)
    hist = cv2.calcHist([hsv], [0, 1], mask, [18, 4], [0, 180, 0, 256])
    cv2.normalize(hist, hist)
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    g = (g - g.mean()) / (g.std() + 1e-6)
    return hist, g


def templates():
    """{key: features} for every token and item icon (built once)."""
    global _TEMPLATES
    if _TEMPLATES is None:
        from .. import items
        _TEMPLATES = {}
        for key in list(items.TOKENS) + list(items.LOOT):
            path = items.icon(key)
            if not path or key == "bubble":
                continue
            im = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
            if im is None or im.ndim != 3:
                continue
            if im.shape[2] == 4:
                ys, xs = np.nonzero(im[:, :, 3] > 128)
                if len(xs):
                    im = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
                alpha = im[:, :, 3]
                bgr = im[:, :, :3].copy()
                bgr[alpha < 128] = (90, 140, 60)            # roughly field-grass behind transparent parts
            else:
                alpha, bgr = None, im
            _TEMPLATES[key] = _features(bgr, alpha)
    return _TEMPLATES


def classify(crop, among=None, threshold=0.5, margin=0.04):
    """Which token/item is this crop of the screen? -> (key or None, similarity 0..1).
    Only answers when the best match is good and clearly better than the runner-up."""
    if crop is None or crop.size == 0 or min(crop.shape[:2]) < 6:
        return None, 0.0
    hist, g = _features(crop)
    sims = []
    for key, (th, tg) in templates().items():
        if among is not None and key not in among:
            continue
        hsim = max(0.0, cv2.compareHist(hist, th, cv2.HISTCMP_CORREL))
        psim = max(0.0, float((g * tg).mean()))
        sims.append((0.5 * hsim + 0.5 * psim, key))
    if not sims:
        return None, 0.0
    sims.sort(reverse=True)
    best_sim, best = sims[0]
    second = sims[1][0] if len(sims) > 1 else 0.0
    if len(sims) > 1 and sims[1][1].replace("_plus", "") == best.replace("_plus", ""):
        second = sims[2][0] if len(sims) > 2 else 0.0   # Bomb vs Bomb+ look the same: either is fine
    return (best, best_sim) if best_sim >= threshold and best_sim - second >= margin else (None, best_sim)


def icon_color(key):
    """The main colour of a token's icon (used when Nova can only see a token's colour)."""
    from .. import items
    path = items.icon(key)
    im = cv2.imread(str(path), cv2.IMREAD_UNCHANGED) if path else None
    if im is None or im.ndim != 3:
        return None
    mask = (im[:, :, 3] > 128).astype(np.uint8) if im.shape[2] == 4 else np.ones(im.shape[:2], np.uint8)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return color_class(im[:, :, :3], max(contours, key=cv2.contourArea)) if contours else None


def color_class(area_bgr, contour):
    """Name a token by its main colour (Nova can't read the icon yet, but colour already separates
    a lot: e.g. red boost/haste-style tokens vs blue ones vs honey-yellow ones)."""
    m = np.zeros(area_bgr.shape[:2], np.uint8)
    cv2.drawContours(m, [contour], -1, 255, -1)
    h, s, v = cv2.mean(cv2.cvtColor(area_bgr, cv2.COLOR_BGR2HSV), mask=m)[:3]
    if s < 45:
        return "white"
    if h < 8 or h >= 170:
        return "red"
    if h < 35:
        return "yellow"
    if h < 85:
        return "green"
    if h < 130:
        return "blue"
    if h < 150:
        return "purple"
    return "pink"


def save_sample(frame, label="unlabelled"):
    """Save a frame for training a better token model later."""
    d = DATASET / label
    d.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(d / f"{int(time.time() * 1000)}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
