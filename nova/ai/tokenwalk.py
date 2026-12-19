"""Nova AI gather pattern: instead of a fixed path, chase tokens by your priority while staying
inside the field.

Every step it looks at the screen, scores every token/bubble it can see
(priority weight / distance), and walks a short way toward the best one. It keeps a running
estimate of where it is relative to where it started (the field centre / sprinkler) and won't
chase anything that would take it past the field's edge. With nothing worth chasing, it walks a
small loop back toward the centre so it keeps collecting pollen."""
import math

from ..core.control import CTRL
from ..settings import SETTINGS
from . import tokens

FIELD_HALF = {  # rough half-size of each field in tiles (forward/back, left/right) with Natro's camera
    "sunflower": (6, 9), "dandelion": (9, 5), "mushroom": (6, 8), "blue flower": (10, 4), "clover": (8, 7),
    "strawberry": (6, 8), "spider": (8, 8), "bamboo": (10, 6), "pineapple": (7, 11), "stump": (6, 6),
    "cactus": (6, 10), "pumpkin": (6, 10), "pine tree": (10, 8), "rose": (10, 6), "mountain top": (9, 7),
    "pepper": (6, 9), "coconut": (6, 9),
}
PATTERN_NAME = "Nova AI (tokens)"
IDLE_LOOP = [("w", 3), ("d", 3), ("s", 3), ("a", 3)]


def weights():
    """Your token tiers (and, at a lower weight, your loot tiers) -> weight per token, plus colour fallbacks."""
    from .. import items
    w = items.tier_weights(SETTINGS["ai"]["token_tiers"], SETTINGS["ai"]["token_ignore"])
    top = max(w.values() or [1])
    for k, v in items.tier_weights(SETTINGS["loot"]["tiers"], SETTINGS["loot"]["ignore"]).items():
        w.setdefault(k, v / max(1.0, max(items.tier_weights(SETTINGS["loot"]["tiers"]).values())) * top * 0.5)
    return with_colors(w)


def with_colors(w):
    """When Nova can only see a token's colour, it's worth a bit less than the best token of that colour."""
    out = dict(w)
    for k, v in w.items():
        c = _color_of(k)
        if c:
            out["color:" + c] = max(out.get("color:" + c, 0), v * 0.6)
    return out


_COLOR_CACHE = {}


def _color_of(key):
    if key not in _COLOR_CACHE:
        _COLOR_CACHE[key] = tokens.icon_color(key)
    return _COLOR_CACHE[key]


def run(game, field_name, check, margin=1.0, prefer=None, step_tiles=4.0, idle_loop=None):
    """Gather in the field until check() raises (bag full / time / interrupt).
    prefer: {kind: weight} to use instead of your token priority (e.g. damage buffs in a boss fight).
    step_tiles / idle_loop: shorter steps and a tighter loop keep you moving (dodging) in fights."""
    fb_half, lr_half = FIELD_HALF.get(field_name.lower(), (7, 7))
    fb_half *= margin; lr_half *= margin
    pos = [0.0, 0.0]             # (forward, right) in tiles from the start
    W = with_colors(prefer) if prefer else weights()
    loop = idle_loop or IDLE_LOOP
    idle = 0
    while True:
        CTRL.check(); check()
        found = tokens.detect(game.frame(), max_items=12)
        best, best_score = None, 0.0
        for x, y, kind, conf in found:
            w = W.get(kind, 0)
            if not w:
                continue
            fwd, right = _screen_to_tiles(game, x, y)
            tx, ty = pos[0] + fwd, pos[1] + right
            if abs(tx) > fb_half or abs(ty) > lr_half:
                continue                  # outside the field
            dist = math.hypot(fwd, right) + 1.0
            score = w * conf / dist
            if score > best_score:
                best, best_score = (fwd, right), score
        if best:
            idle = 0
            fwd, right = best
            n = min(step_tiles, max(abs(fwd), abs(right)))
            keys = []
            if abs(fwd) > 0.5:
                keys.append("w" if fwd > 0 else "s")
            if abs(right) > 0.5:
                keys.append("d" if right > 0 else "a")
            if not keys:
                keys = ["w"]
            game.walk(n, *keys, check=check)
            _track(pos, n, keys)
            continue
        # nothing worth chasing: drift back to the centre, then walk a small loop
        if math.hypot(*pos) > 2.5:
            keys = []
            if abs(pos[0]) > 1:
                keys.append("s" if pos[0] > 0 else "w")
            if abs(pos[1]) > 1:
                keys.append("a" if pos[1] > 0 else "d")
            n = min(step_tiles, max(abs(pos[0]), abs(pos[1])))
            game.walk(n, *keys, check=check)
            _track(pos, n, keys)
        else:
            key, n = loop[idle % len(loop)]
            idle += 1
            game.walk(n, key, check=check)
            _track(pos, n, [key])


def _screen_to_tiles(game, x, y):
    """Very rough ground projection for Natro's zoomed-out, tilted camera."""
    W, H = game.W, game.H
    dx = (x - W / 2) / (W / 2)            # -1 .. 1
    dy = (H * 0.62 - y) / (H / 2)         # >0 means ahead of the player
    depth = 1.0 + max(0.0, dy) * 1.8      # things higher on screen are further away
    return dy * 9 * depth, dx * 10 * depth


def _track(pos, n, keys):
    per = n / math.sqrt(len(keys))        # diagonal walking splits speed between the two axes
    for k in keys:
        if k == "w": pos[0] += per
        elif k == "s": pos[0] -= per
        elif k == "d": pos[1] += per
        elif k == "a": pos[1] -= per
