"""Taught routes: for places Natro has no path to (some quest givers, shops...).

Teaching: Nova resets you to the hive, then records the movement keys you press while you walk
there yourself. Press F4 when you're standing at the spot. Replaying scales walking time by your
move speed, so a route taught at speed 28 still lands right at speed 33."""
import json
import threading
import time

from evdev import ecodes as E

from ..core.control import CTRL
from ..core.inputs import real_keyboards
from ..settings import CONFIG_DIR, SETTINGS

ROUTES = CONFIG_DIR / "routes"
RECORDED = {E.KEY_W: "w", E.KEY_A: "a", E.KEY_S: "s", E.KEY_D: "d", E.KEY_SPACE: "space",
            E.KEY_COMMA: ",", E.KEY_DOT: ".", E.KEY_PAGEUP: "pageup", E.KEY_PAGEDOWN: "pagedown",
            E.KEY_I: "i", E.KEY_O: "o", E.KEY_LEFTSHIFT: "shift"}
MOVE_KEYS = {"w", "a", "s", "d"}


def exists(name):
    return (ROUTES / f"{name}.json").exists()


def names():
    return sorted(p.stem for p in ROUTES.glob("*.json")) if ROUTES.exists() else []


def record(game, name, timeout=300):
    game.reset()
    CTRL.set_status(f"Teaching route '{name}': walk there now, press F4 when you arrive")
    events, done = [], threading.Event()
    t0 = time.monotonic()

    def watch(dev):
        try:
            for ev in dev.read_loop():
                if done.is_set():
                    return
                if ev.type != E.EV_KEY or ev.value == 2:
                    continue
                if ev.code == E.KEY_F4 and ev.value == 1:
                    done.set(); return
                if ev.code in RECORDED:
                    events.append((round(time.monotonic() - t0, 4), RECORDED[ev.code], ev.value))
        except OSError:
            pass
    for dev in real_keyboards():
        threading.Thread(target=watch, args=(dev,), daemon=True).start()
    while not done.wait(0.2):
        CTRL.check()
        if time.monotonic() - t0 > timeout:
            CTRL.log("route teaching timed out"); return False
    ROUTES.mkdir(parents=True, exist_ok=True)
    (ROUTES / f"{name}.json").write_text(json.dumps({"speed": game.speed, "events": events}))
    CTRL.log(f"saved route '{name}' ({len(events)} key presses)")
    return True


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
