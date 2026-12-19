"""Nova AI: spot tokens and bubbles on the field around the player.

Tokens in Bee Swarm lie flat on the ground as round, brightly coloured discs; bubbles are pale
blue spheres. This detector looks for round, saturated or bright-white blobs in the play area,
ignoring the HUD, and returns them nearest-first. It's a hand-built computer-vision model; the
`dataset` helper saves frames so a trained model can replace it later."""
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
                kind = color_class(area, c)
            found.append((int(cx + x0), int(cy + y0), kind, round(float(score), 2)))
    px, py = W / 2, H * 0.62      # roughly where the character stands with Natro's camera
    found.sort(key=lambda t: (t[0] - px) ** 2 + (t[1] - py) ** 2)
    return found[:max_items]


TOKEN_KINDS = ["bubble", "red", "blue", "yellow", "white", "green", "purple", "pink"]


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
