"""Timed tasks: bug runs, collectibles/dispensers, planters, and the Vicious Bee hunt."""
import time

from ..core.control import CTRL
from ..core import vision as V
from ..settings import SETTINGS, STATE, COLLECTIBLES, BEESMAS, BUGS, last, mark, stat, bug_interval
from ..game import FWD, LEFT, BACK, RIGHT, ROT_UP, ROT_DOWN, ROT_LEFT, ROT_RIGHT, ZOOM_OUT, random_server

# ---------------------------------------------------------------- collectibles
def collect_due():
    now = time.time()
    beesmas = SETTINGS["general"].get("beesmas")
    return [k for k, on in SETTINGS["collect"].items()
            if on and k in COLLECTIBLES and (beesmas or k not in BEESMAS)
            and now - last(f"collect_{k}") > COLLECTIBLES[k][1]]


def do_collect(game, key):
    if key == "antpass" and SETTINGS["collect"].get("ant_challenge"):
        from .extras import do_ant_challenge
        do_ant_challenge(game)                     # collects the pass on the way
        mark("collect_antpass")
        return
    path, _, label = COLLECTIBLES[key]
    for attempt in range(2):
        game.reset()
        CTRL.set_status(f"Collecting {label}")
        game.run_path("gtc", path)
        CTRL.sleep(0.5)
        if game.e_button():
            game.press_e()
            CTRL.sleep(1.5)
            # some dispensers open a dialog/confirmation; close it with E again if the prompt is still there
            if game.e_button():
                game.press_e()
            CTRL.log(f"collected {label}")
            break
        CTRL.log(f"no E prompt at {label} (attempt {attempt + 1})")
    mark(f"collect_{key}")

# ---------------------------------------------------------------- bug runs
def bugs_due():
    b, now, bees = SETTINGS["bugs"], time.time(), SETTINGS["general"]["hive_bees"]
    if not b["enabled"]:
        return []
    return [k for k, (fields, respawn, min_bees, label) in BUGS.items()
            if b.get(k) and bug_fields(k) and bees >= min_bees and now - last(f"bug_{k}") > bug_interval(k)]


def bug_fields(key):
    """The fields you picked for this monster (all of them if you never changed it)."""
    chosen = SETTINGS["bugs"].get("fields", {}).get(key)
    return [f for f in BUGS[key][0] if chosen is None or f in chosen]


def fight_in_field(game, field, label, timeout=40):
    """Stand in a field, look for monster health bars and let the bees fight until they're gone."""
    game.reset()
    CTRL.set_status(f"Bug run: {label} in {field}")
    game.goto_field(field)
    seen = False
    for _ in range(20):
        if game.health_bars():
            seen = True
            break
        CTRL.sleep(0.15)
    if not seen:
        CTRL.log(f"no {label} in {field}")
        return False
    game.rotate(ROT_UP, 4)
    game.io.move(350, 100); game.io.click_down()
    start, quiet = time.monotonic(), 0
    rotated = False
    try:
        while time.monotonic() - start < timeout:
            if game.health_bars():
                quiet = 0
            else:
                quiet += 1
                if quiet == 10 and not rotated:
                    game.rotate(ROT_LEFT, 2); rotated = True
                if quiet >= 20:
                    break
            game.io.tap(ZOOM_OUT)
            CTRL.sleep(0.1)
    finally:
        game.io.click_up()
        game.rotate(ROT_DOWN, 4)
        if rotated:
            game.rotate(ROT_RIGHT, 2)
    stat("bugs")
    if SETTINGS["bugs"]["loot"]:
        loot(game)
        chase_loot(game, field)
    secs = SETTINGS["bugs"].get("gather_seconds", 0)
    if secs:
        CTRL.set_status(f"Bug run: gathering in {field} for {secs} s")
        gather_for(game, secs)
    return True


def gather_for(game, seconds):
    """Gather in place for a while with a simple back-and-forth sweep (bug runs, boss loot)."""
    end = time.monotonic() + seconds
    game.io.click_down()
    try:
        side = LEFT
        while time.monotonic() < end:
            game.walk(4, FWD); game.walk(1.5, side)
            game.walk(4, BACK); game.walk(1.5, side)
            side = RIGHT if side == LEFT else LEFT
    finally:
        game.io.click_up()


def loot(game, length=9, reps=3, side=LEFT):
    """Natro's nm_loot: sweep the field to pick up the drops."""
    CTRL.set_status("Collecting loot")
    game.io.click_down()
    try:
        for _ in range(reps):
            game.walk(length, FWD); game.walk(1.5, side)
            game.walk(length, BACK); game.walk(1.5, side)
    finally:
        game.io.click_up()


class _LootDone(Exception):
    pass


def chase_loot(game, field, seconds=12):
    """After the sweep, walk to any loot still lying around, best first (your Loot priority)."""
    from .. import items
    from ..ai import tokenwalk
    want = items.tier_weights(SETTINGS["loot"]["tiers"], SETTINGS["loot"]["ignore"])
    end = time.monotonic() + seconds

    def check():
        if time.monotonic() > end:
            raise _LootDone
    CTRL.set_status("Picking up the best loot")
    game.io.click_down()
    try:
        tokenwalk.run(game, field, check, margin=0.9, prefer=want, step_tiles=3.0)
    except _LootDone:
        pass
    finally:
        game.io.click_up()


def do_bug(game, key):
    label = BUGS[key][3]
    for field in bug_fields(key):
        fight_in_field(game, field, label)
    mark(f"bug_{key}")

# ---------------------------------------------------------------- planters (hotbar based)
def planters_due():
    p = SETTINGS["planters"]
    if not p["enabled"]:
        return []
    now, out = time.time(), []
    for i, slot in enumerate(p["slots"]):
        if not slot["enabled"]:
            continue
        placed = last(f"planter_{i}")
        if placed == 0 or now - placed > slot["hours"] * 3600:
            out.append(i)
    return out


def do_planter(game, i):
    slot = SETTINGS["planters"]["slots"][i]
    rot = slot.get("rotation") or []
    if last(f"planter_{i}") and rot:                       # harvest the current one, then move on in the rotation
        cur = rot[STATE["timers"].get(f"planter_rot_{i}", 0) % len(rot)]
        _harvest(game, i, cur["field"])
        STATE["timers"][f"planter_rot_{i}"] = STATE["timers"].get(f"planter_rot_{i}", 0) + 1
        nxt = rot[STATE["timers"][f"planter_rot_{i}"] % len(rot)]
        slot.update(field=nxt["field"], planter=nxt["planter"], hours=nxt["hours"])
        SETTINGS.save()
    elif last(f"planter_{i}"):
        _harvest(game, i, slot["field"])
    field = slot["field"]
    game.reset()
    CTRL.set_status(f"Planter {i + 1}: placing in {field}")
    if slot.get("planter") and not slot.get("hotbar"):
        from .menus import inventory_search, close_menus
        pos = inventory_search(game, slot["planter"])       # find it in the item menu first, like Natro
        game.run_path("gtp", field.replace(" ", "").lower())
        if pos is None:
            CTRL.log(f"couldn't find {slot['planter']} in your inventory")
            close_menus(game)
            mark(f"planter_{i}", time.time() - slot["hours"] * 3600 + 1800)
            return
        pos = inventory_search(game, slot["planter"]) or pos
        game.io.drag(pos[0], pos[1], game.W // 2, game.H // 2)
        CTRL.sleep(0.8)
        yes = V.find(V.crop(game.frame(), game.W // 2 - 250, 0, 500, game.H)[0], "yes", 2)
        if yes:
            game.io.click(game.W // 2 - 250 + yes[0] + 10, yes[1] + 10)
        close_menus(game)
    else:
        game.run_path("gtp", field.replace(" ", "").lower())
        game.io.tap(str(slot.get("hotbar") or 3))
    CTRL.sleep(1.0)
    CTRL.log(f"placed {slot.get('planter') or 'planter'} in {field}")
    mark(f"planter_{i}")


def _harvest(game, i, field):
    game.reset()
    CTRL.set_status(f"Planter {i + 1}: harvesting in {field}")
    game.run_path("gtp", field.replace(" ", "").lower())
    CTRL.sleep(0.5)
    if game.e_button():
        game.press_e(); CTRL.sleep(1.0)
        if game.e_button():                    # "are you sure" style prompt
            game.press_e()
        CTRL.log(f"harvested planter in {field}")
        CTRL.sleep(1.0)
        loot(game, length=5, reps=2)

# ---------------------------------------------------------------- vicious bee
VB_SEARCH = {  # Natro's per-field data: min bees, sweep reps, sweep size, start offset
    "Pepper": dict(bees=35, reps=1, lr=20, fb=7, right=10, fwd=7),
    "Mountain Top": dict(bees=25, reps=2, lr=17, fb=5.5, right=8.5, fwd=10.5),
    "Rose": dict(bees=15, reps=2, lr=13, fb=6, right=6.5, fwd=12),
    "Cactus": dict(bees=15, reps=1, lr=26, fb=5.5, right=13, fwd=3.7),
    "Spider": dict(bees=5, reps=2, lr=21, fb=5.7, right=10.5, fwd=9.5),
    "Clover": dict(bees=0, reps=2, lr=22, fb=5.7, right=11, fwd=10),
}


def _moves_with_chat(game, moves, stop_on):
    for tiles, *keys in moves:
        r = game.walk(tiles, *keys, check=lambda: (v := game.vicious_chat()) in stop_on and v)
        if r:
            return r
    return None


def hunt_vicious(game):
    """Visit each vicious field, sweep it watching chat; fight if found. Returns True if killed."""
    bees = SETTINGS["general"]["hive_bees"]
    for field in SETTINGS["vicious"]["fields"]:
        d = VB_SEARCH.get(field)
        if not d or bees <= d["bees"]:
            continue
        game.reset()
        CTRL.set_status(f"Looking for Vicious Bee in {field}")
        game.goto_field(field)
        game.open_chat()
        plans = [[(d["right"], RIGHT), (d["fwd"], FWD)]]
        plans += [[(d["lr"], LEFT), (d["fb"], BACK), (d["lr"], RIGHT), (d["fb"], BACK)]] * d["reps"]
        plans += [[(d["lr"], LEFT)]]
        game.io.move(350, 100); game.io.click_down()
        try:
            for moves in plans:
                r = _moves_with_chat(game, moves, ("found", "dead"))
                if r == "dead":
                    CTRL.log("someone already killed the Vicious Bee")
                    return False
                if r == "found":
                    CTRL.set_status(f"Fighting Vicious Bee in {field}")
                    if fight_vicious(game, field):
                        stat("vicious")
                        CTRL.log("Vicious Bee defeated!")
                        CTRL.sleep(SETTINGS["vicious"]["after_kill_wait"])
                        return True
                    return False
        finally:
            game.io.click_up()
    CTRL.log("no Vicious Bee found")
    return False


# Damage buffs first: Rage and other red tokens raise your bees' attack; bubbles and the rest are pollen.
VB_TOKENS = {"rage": 64.0, "color:red": 40.0, "focus": 32.0, "precise_mark": 32.0, "red_boost": 16.0, "haste": 16.0,
             "token_link": 8.0, "melody": 8.0, "inspire": 6.0, "bubble": 4.0, "color:yellow": 4.0, "color:white": 2.0,
             "color:blue": 2.0, "color:green": 2.0, "color:purple": 2.0, "color:pink": 2.0}
VB_DODGE_LOOP = [("w", 2), ("d", 2), ("s", 2), ("a", 2), ("d", 2), ("w", 2), ("a", 2), ("s", 2)]


class _FightOver(Exception):
    pass


def fight_vicious(game, field="Clover", timeout=300):
    """Fight with Nova's token AI: never stand still (its spikes land where you were standing),
    grab red damage-buff tokens first, and keep the mouse held so you gather the whole time."""
    from ..ai import tokenwalk
    start, last_read = time.monotonic(), [0.0]

    def check():
        now = time.monotonic()
        if now - last_read[0] < 0.25:
            time.sleep(0.02)
            return False
        last_read[0] = now
        if time.monotonic() - game.chat_opened > 35:
            game.open_chat()
        state = game.vicious_chat()
        if state == "dead":
            raise _FightOver(True)
        if time.monotonic() - start > timeout:
            raise _FightOver(False)
        return False

    game.io.move(350, game.yoff + 100); game.io.click_down()
    try:
        tokenwalk.run(game, field, check, margin=0.8, prefer=VB_TOKENS, step_tiles=2.0, idle_loop=VB_DODGE_LOOP)
    except _FightOver as end:
        if not end.args[0]:
            CTRL.log("Vicious Bee fight timed out")
        return end.args[0]
    finally:
        game.io.click_up()
    return False


def vicious_hop_loop(game):
    """Server-hop mode: join random servers until one is at night, then hunt; repeat."""
    visited = set()
    while True:
        job = random_server(visited)
        if job:
            visited.add(job)
        game.close_roblox()
        game.join(job, private=False)
        if not game.confirm_night():
            continue
        if not game.claim_hive():
            continue
        hunt_vicious(game)
