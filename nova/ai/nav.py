"""Nova AI: smart navigation.

Natro walks paths blind by timing, so a lag spike or a bump can leave you in the wrong place
for a whole gather. Nova watches for signs it's lost and fixes it:
  * arrival check: after a path, compare the view with what this field looked like the last time
    Nova gathered there successfully (ORB feature matching). Too different -> re-walk.
  * pollen check: while gathering, if the backpack stops filling for a while, you're probably not
    in the field -> reset and re-walk.
  * steering to tokens: walk toward a spot on screen and come back by the same moves, so the
    gather pattern isn't thrown off."""
import time

import cv2
import numpy as np

from ..settings import CONFIG_DIR
from ..core.control import CTRL

REF_DIR = CONFIG_DIR / "field_refs"
_orb = cv2.ORB_create(nfeatures=600)


def _features(frame):
    H, W = frame.shape[:2]
    view = cv2.cvtColor(frame[int(H * 0.25):int(H * 0.85), int(W * 0.15):int(W * 0.85)], cv2.COLOR_BGR2GRAY)
    view = cv2.resize(view, (640, int(640 * view.shape[0] / view.shape[1])))
    return _orb.detectAndCompute(view, None)


def remember_field(field, frame):
    REF_DIR.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(REF_DIR / f"{field.replace(' ', '_')}.jpg"), frame)


def arrival_score(field, frame):
    """0..1 similarity with the stored arrival view, or None when there's no reference yet."""
    ref_file = REF_DIR / f"{field.replace(' ', '_')}.jpg"
    if not ref_file.exists():
        return None
    ref = cv2.imread(str(ref_file))
    k1, d1 = _features(ref)
    k2, d2 = _features(frame)
    if d1 is None or d2 is None or len(k1) < 20:
        return None
    matches = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(d1, d2, k=2)
    good = [m for m, *rest in matches if rest and m.distance < 0.75 * rest[0].distance]
    return min(1.0, len(good) / (0.25 * len(k1)))


class PollenWatch:
    """Notices when the backpack hasn't gone up for `patience` seconds while gathering."""

    def __init__(self, patience=45):
        self.patience = patience
        self.best = None
        self.since = time.monotonic()

    def update(self, bag):
        if bag is None:
            return False
        if self.best is None or bag > self.best + 0.3:          # one meter pixel is ~0.45%
            self.best, self.since = bag, time.monotonic()
            return False
        return time.monotonic() - self.since > self.patience and bag < 95


def steer_to(game, x, y, max_tiles=6):
    """Walk toward a screen point (camera looks forward, so up = forward, left = left).
    Returns the list of moves made so the caller can undo them."""
    W, H = game.W, game.H
    dx = (x - W / 2) / (W / 2)
    dy = (H * 0.62 - y) / (H / 2)
    moves = []
    fb = min(max_tiles, abs(dy) * max_tiles)
    lr = min(max_tiles, abs(dx) * max_tiles)
    keys = []
    if fb > 0.4:
        keys.append("w" if dy > 0 else "s")
    if lr > 0.4:
        keys.append("d" if dx > 0 else "a")
    if not keys:
        return moves
    tiles = max(fb, lr)
    game.walk(tiles, *keys)
    moves.append((tiles, keys))
    return moves


def undo(game, moves):
    opposite = {"w": "s", "s": "w", "a": "d", "d": "a"}
    for tiles, keys in reversed(moves):
        game.walk(tiles, *[opposite[k] for k in keys])
