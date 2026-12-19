"""Image search helpers that behave like Natro's Gdip_ImageSearch (per-channel tolerance), plus colour tools."""
import json
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

DATA = Path(__file__).resolve().parent.parent / "data"
NATRO = DATA / "natro"
SOLID = json.loads((NATRO / "solid_bitmaps.json").read_text())


@lru_cache(maxsize=None)
def image(name):
    """Load a Natro image by name: an embedded bitmap ('makehoney'), a png file ('e_button'),
    or a solid colour block ('hive_day'). Returns (bgr int16 array, mask or None)."""
    for p in (NATRO / "bitmaps" / f"{name}.png", *NATRO.joinpath("images").rglob(f"{name}.png"),
              DATA / "assets" / f"{name}.png"):
        if p.exists():
            img = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
            mask = None
            if img.ndim == 2:
                if name.startswith("buffdigit_"):     # Natro stencils: only the lit pixels count
                    mask = img > 0
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
            if img.shape[2] == 4:
                alpha = img[:, :, 3]
                if alpha.min() < 128:
                    mask = (alpha >= 128)
                img = img[:, :, :3]
            return img.astype(np.int16), mask
    if name in SOLID:
        s = SOLID[name]
        return np.broadcast_to(rgb_to_bgr(s["rgb"]), (s["h"], s["w"], 3)).astype(np.int16), None
    raise FileNotFoundError(f"no image named {name!r}")


def rgb_to_bgr(rgb):
    return np.array([rgb & 0xFF, (rgb >> 8) & 0xFF, (rgb >> 16) & 0xFF], np.int16)


def crop(frame, x, y, w, h):
    H, W = frame.shape[:2]
    x0, y0 = max(0, int(x)), max(0, int(y))
    return frame[y0:min(H, int(y + h)), x0:min(W, int(x + w))], (x0, y0)


def search(area, name_or_img, tol=0, limit=1):
    """Find up to `limit` places where the image appears with each channel within `tol`.
    Returns a list of (x, y) top-left positions inside `area`."""
    tpl, mask = image(name_or_img) if isinstance(name_or_img, str) else (name_or_img, None)
    th, tw = tpl.shape[:2]
    H, W = area.shape[:2]
    if H < th or W < tw:
        return []
    a = area.astype(np.float32)
    t = tpl.astype(np.float32)
    m = None if mask is None else np.repeat(mask[:, :, None], 3, axis=2).astype(np.float32)
    res = cv2.matchTemplate(a, t, cv2.TM_SQDIFF, mask=m)
    npix = th * tw if mask is None else int(mask.sum())
    bound = (tol * tol + 0.5) * 3 * npix
    ys, xs = np.nonzero(res <= bound)
    if len(ys) == 0:
        return []
    order = np.argsort(res[ys, xs])[:200]
    found = []
    ai = area.astype(np.int16)
    for i in order:
        y, x = int(ys[i]), int(xs[i])
        diff = np.abs(ai[y:y + th, x:x + tw] - tpl)
        if mask is not None:
            diff = diff[mask]
        if diff.max() <= tol:
            if all(abs(x - fx) > tw // 2 or abs(y - fy) > th // 2 for fx, fy in found):
                found.append((x, y))
                if len(found) >= limit:
                    break
    return found


def find(area, name, tol=0):
    r = search(area, name, tol)
    return r[0] if r else None


def color_mask(area, colors, tol):
    a = area.astype(np.int16)
    mask = np.zeros(a.shape[:2], bool)
    for c in colors:
        mask |= np.all(np.abs(a - rgb_to_bgr(c)) <= tol, axis=2)
    return mask


def color_blocks(area, colors, tol, bw, bh):
    """How many positions hold a solid bw x bh block of any of the colours (like an instance count)."""
    mask = color_mask(area, colors, tol).astype(np.uint8)
    return int(cv2.erode(mask, np.ones((bh, bw), np.uint8), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT,
                         borderValue=0).sum())


def pixel(frame, x, y):
    b, g, r = frame[int(y), int(x)]
    return (int(r) << 16) | (int(g) << 8) | int(b)
