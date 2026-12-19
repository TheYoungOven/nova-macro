"""Taught routes: for places Natro has no path to (some quest givers, shops...).

Teaching: press Teach in Nova, go into Roblox and press F4. Nova resets you (so every route starts at
your hive, camera lined up), then records the keys you press while you walk. Press F5 when you're
standing where the "E" prompt shows - you don't need to talk to anyone. Replaying scales walking time
by your move speed, so a route taught at speed 28 still lands right at speed 33."""
import json
import threading
import time

from ..core.control import CTRL
from ..core.platform import watch_keys
from ..settings import CONFIG_DIR, SETTINGS

ROUTES = CONFIG_DIR / "routes"
RECORDED = {"w", "a", "s", "d", "space", ",", ".", "pageup", "pagedown", "i", "o", "shift"}
MOVE_KEYS = {"w", "a", "s", "d"}


def exists(name):
    return (ROUTES / f"{name}.json").exists()


def names():
    return sorted(p.stem for p in ROUTES.glob("*.json")) if ROUTES.exists() else []


def record(game, name, timeout=600):
    """F4 starts (after a reset), F5 finishes. Returns True if a route was saved."""
    events, start, finish = [], threading.Event(), threading.Event()
    state = {"t0": None}

    def on_key(name, pressed):
        if name == "f4" and pressed:
            start.set(); return
        if name == "f5" and pressed and state["t0"] is not None:
            finish.set(); return
        if state["t0"] is not None and name in RECORDED:
            events.append((round(time.monotonic() - state["t0"], 4), name, int(pressed)))
    watch_keys(on_key, finish)

    CTRL.set_status(f"Teaching '{label(name)}': go into Roblox and press F4 to start")
    t_wait = time.monotonic()
    while not start.wait(0.2):
        CTRL.check()
        if time.monotonic() - t_wait > timeout:
            CTRL.log("route teaching timed out (F4 was never pressed)"); return False
    game.reset()                                  # every route starts at the hive, camera lined up
    game.io.release_all()
    state["t0"] = time.monotonic()
    CTRL.set_status(f"Recording '{label(name)}': walk there (turn the camera with , and . only), "
                    "press F5 where the E prompt shows")
    while not finish.wait(0.2):
        CTRL.check()
        if time.monotonic() - state["t0"] > timeout:
            CTRL.log("route teaching timed out (F5 was never pressed)"); return False
    # let go of anything still held, so a replay never leaves a key down
    held = {}
    for t, key, val in events:
        held[key] = val
    end = round(time.monotonic() - state["t0"], 4)
    events += [(end, k, 0) for k, v in held.items() if v]
    if not any(k in MOVE_KEYS for _t, k, _v in events):
        CTRL.log("no walking was recorded - route not saved"); return False
    ROUTES.mkdir(parents=True, exist_ok=True)
    (ROUTES / f"{name}.json").write_text(json.dumps({"speed": game.speed, "events": events}))
    at_e = game.e_button()
    CTRL.log(f"saved route to {label(name)} ({len(events)} key presses)"
             + ("" if at_e else " - no E prompt showed at the end, you may want to teach it again"))
    return True


def label(name):
    return name.replace("giver_", "").replace("_", " ").title()


def play(game, name):
    data = json.loads((ROUTES / f"{name}.json").read_text())
    scale = float(data["speed"]) / game.speed
    held, now_rec, start = set(), 0.0, time.monotonic()
    # while any movement key is held, recorded time is stretched by the speed ratio
    elapsed = 0.0
    try:
        for t, key, val in data["events"]:
            gap = t - now_rec
            elapsed += gap * (scale if held & MOVE_KEYS else 1.0)
            now_rec = t
            wait = start + elapsed - time.monotonic()
            if wait > 0:
                CTRL.sleep(wait)
            if val:
                game.io.down(key); held.add(key)
            else:
                game.io.up(key); held.discard(key)
    finally:
        game.io.up(*held)
