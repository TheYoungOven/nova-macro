"""Taught routes: for places Natro has no path to (some quest givers, shops...).

Teaching: press Teach in Nova, go into Roblox and press F4. Nova resets you (so every route starts at
your hive, camera lined up), then records the keys you press while you walk. Press F5 when you're
standing where the "E" prompt shows - you don't need to talk to anyone. Replaying scales walking time
by your move speed, so a route taught at speed 28 still lands right at speed 33."""
import json
from pathlib import Path
import threading
import time

from ..core.control import CTRL
from ..core.platform import watch_keys
from ..settings import CONFIG_DIR, SETTINGS

ROUTES = CONFIG_DIR / "routes"
DEFAULTS = Path(__file__).resolve().parent.parent / "data" / "routes"     # routes that come with Nova
SLOT_TILES = 9.2                                                        # hive slots are this far apart


def _file(name):
    """Your own taught route if you have one, else the one that comes with Nova."""
    mine = ROUTES / f"{name}.json"
    return mine if mine.exists() else DEFAULTS / f"{name}.json"


def is_default(name):
    return not (ROUTES / f"{name}.json").exists() and (DEFAULTS / f"{name}.json").exists()
RECORDED = {"w", "a", "s", "d", "space", ",", ".", "pageup", "pagedown", "i", "o", "shift"}
MOVE_KEYS = {"w", "a", "s", "d"}


def exists(name):
    """A taught route that's real (a too-short recording from an older Nova doesn't count)."""
    p = _file(name)
    if not p.exists():
        return False
    try:
        return _walk_seconds(json.loads(p.read_text())["events"]) >= 3
    except (ValueError, KeyError, TypeError):
        return False


def names():
    return sorted(p.stem for p in ROUTES.glob("*.json")) if ROUTES.exists() else []


def ding(kind="start"):
    """A sound so you know when to go / that it saved (you're looking at Roblox, not Nova)."""
    import subprocess
    import sys
    try:
        if sys.platform == "win32":
            import winsound
            winsound.MessageBeep(0x40 if kind == "start" else 0)
        else:
            sound = {"heard": "button-pressed", "start": "bell", "done": "complete", "bad": "dialog-warning"}[kind]
            subprocess.Popen(["canberra-gtk-play", "-i", sound], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def record(game, name, timeout=600):
    """F4: Nova resets you and lines the camera up, then dings. Recording starts at your first key after
    the ding. F5 where the E prompt shows: saved. Returns True if a route was saved."""
    events, start, finish = [], threading.Event(), threading.Event()
    state = {"ready": False, "t0": None, "held_before": set()}

    def on_key(name_, pressed):
        if name_ == "f4" and pressed:
            start.set(); return
        if name_ == "f5" and pressed and state["t0"] is not None:
            finish.set(); return
        if name_ not in RECORDED:
            return
        if not state["ready"]:                      # before the ding: ignore, but remember what's held
            (state["held_before"].add if pressed else state["held_before"].discard)(name_)
            return
        if not pressed and name_ in state["held_before"]:
            state["held_before"].discard(name_); return
        if state["t0"] is None:
            if not pressed:
                return
            state["t0"] = time.monotonic()          # the clock starts at your first key after the ding
        events.append((round(time.monotonic() - state["t0"], 4), name_, int(pressed)))
    watch_keys(on_key, finish)

    CTRL.set_status(f"Teaching '{label(name)}': go into Roblox and press F4")
    t_wait = time.monotonic()
    while not start.wait(0.2):
        CTRL.check()
        if time.monotonic() - t_wait > timeout:
            CTRL.log("route teaching timed out (F4 was never pressed)"); finish.set(); return False
    ding("heard")                                 # F4 heard
    CTRL.set_status("Resetting you - wait for the ding, then walk")
    game.reset()                                  # every route starts at the hive, camera lined up
    game.io.release_all()
    state["ready"] = True
    ding("start")
    CTRL.set_status(f"Recording '{label(name)}': walk there (turn the camera with , and . only), "
                    "press F5 where the E prompt shows")
    t_ready = time.monotonic()
    while not finish.wait(0.2):
        CTRL.check()
        if time.monotonic() - t_ready > timeout:
            CTRL.log("route teaching timed out (F5 was never pressed)"); finish.set(); return False
    # let go of anything still held, so a replay never leaves a key down
    held = {}
    for t, key, val in events:
        held[key] = val
    end = round(time.monotonic() - state["t0"], 4) if state["t0"] else 0
    events += [(end, k, 0) for k, v in held.items() if v]
    walked = _walk_seconds(events)
    if walked < 3:
        ding("bad")
        CTRL.log(f"only {walked:.1f} s of walking was recorded - route not saved. Press F4, wait for the ding "
                 "after you respawn, then walk the whole way and press F5 at the E prompt.")
        return False
    ROUTES.mkdir(parents=True, exist_ok=True)
    (ROUTES / f"{name}.json").write_text(json.dumps({"speed": game.speed, "events": events,
                                                     "slot": SETTINGS["general"].get("hive_slot", 6)}))
    ding("done")
    at_e = game.e_button()
    CTRL.log(f"saved route to {label(name)} ({walked:.0f} s of walking)"
             + ("" if at_e else " - no E prompt showed at the end, you may want to teach it again"))
    CTRL.set_status(f"Saved the route to {label(name)}")
    return True


def _walk_seconds(events):
    """How long any of W/A/S/D was held in total."""
    down, total, since = set(), 0.0, None
    for t, k, v in events:
        if k not in MOVE_KEYS:
            continue
        if v and not down:
            since = t
        (down.add if v else down.discard)(k)
        if not down and since is not None:
            total += t - since; since = None
    return total


def forget(name):
    (ROUTES / f"{name}.json").unlink(missing_ok=True)


def label(name):
    return name.replace("giver_", "").replace("_", " ").title()


def play(game, name):
    data = json.loads(_file(name).read_text())
    slot = SETTINGS["general"].get("hive_slot", 6)
    taught_at = data.get("slot", slot)
    if taught_at != slot:                       # taught from another hive: walk over to that hive first
        from ..game import FWD, BACK, LEFT, RIGHT
        game.walk(5, FWD)
        side = SLOT_TILES * (slot - taught_at)
        game.walk(abs(side), RIGHT if side > 0 else LEFT)
        game.walk(5, BACK)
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
