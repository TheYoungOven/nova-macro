"""Boss fights for quests: King Beetle, Tunnel Bear, Stump Snail (ported from Natro Macro), Coconut Crab.
Each returns True if the boss died. Bosses that aren't there are remembered for 2 hours."""
import time

from ..core import vision as V
from ..core.control import CTRL
from ..game import FWD, LEFT, BACK, RIGHT, ROT_LEFT, ROT_RIGHT, ROT_UP, ROT_DOWN
from ..settings import SETTINGS, last, mark, stat
from .others import loot, fight_in_field

BOSSES = {  # key: (label, respawn seconds, min bees)
    "kingbeetle": ("King Beetle", 86400, 10),
    "tunnelbear": ("Tunnel Bear", 172800, 25),
    "stumpsnail": ("Stump Snail", 345600, 20),
    "coconutcrab": ("Coconut Crab", 129600, 35),
}
MISSING_RETRY = 7200


def _move(game, ms, *keys):
    """Natro's nm_Move(ms * MoveSpeedFactor): hold keys for ms at speed 18-relative time."""
    keys = [k for k in keys if k]
    game.io.down(*keys)
    try:
        CTRL.sleep(ms / 1000 * 18 / game.speed)
    finally:
        game.io.up(*keys)


def _seen(game, name, region, tol=25):
    f = game.frame()
    H, W = f.shape[:2]
    area = {"lowright": f[H // 2:, W // 2:], "low": f[H // 2:], "high": f[:H // 2]}[region]
    return V.find(area, name, tol) is not None


def _found(game, right=False):
    for _ in range(20):
        if game.health_bars(right_half=right):
            return True
        CTRL.sleep(0.25)
    return False


def ready(key):
    label, respawn, _b = BOSSES[key]
    return time.time() - last(f"boss_{key}") > respawn


def _missing(key):
    """Not there: try again in 2 hours."""
    mark(f"boss_{key}", time.time() - BOSSES[key][1] + MISSING_RETRY)
    CTRL.log(f"{BOSSES[key][0]} isn't there - Nova will look again in 2 hours")


def _killed(key):
    mark(f"boss_{key}")
    stat("bosses")
    CTRL.log(f"defeated {BOSSES[key][0]}!")
    return True


def king_beetle(game):
    for attempt in range(2):
        game.reset()
        CTRL.set_status("Going to King Beetle's lair")
        game.goto_field("Blue Flower")
        _move(game, 5000, RIGHT, FWD); _move(game, 4000, FWD)
        game.rotate(ROT_RIGHT, 2); CTRL.sleep(1)
        game.walk(5, RIGHT)
        game.io.tap("space"); game.walk(3, RIGHT); game.walk(5, RIGHT, FWD)
        game.rotate(ROT_LEFT, 2)
        if not any(_seen(game, "kingfloor", "low", 10) or CTRL.sleep(0.2) for _ in range(5)):
            continue                                       # didn't get into the lair, try again
        CTRL.set_status("Looking for King Beetle")
        if not _found(game, right=True):
            if attempt:
                _missing("kingbeetle")
            continue
        CTRL.set_status("Fighting King Beetle")
        CTRL.sleep(2)
        dead = lambda: _seen(game, "king", "lowright")
        for step in ((2000, BACK), (2000, RIGHT), (2000, BACK), (2000, RIGHT), (2000, BACK, RIGHT), (2000, BACK, RIGHT)):
            if dead():
                break
            _move(game, *step); CTRL.sleep(0.5)
        else:
            game.rotate(ROT_LEFT)
            for _ in range(300):
                if dead():
                    break
                CTRL.sleep(1)
            else:
                return False
            game.rotate(ROT_RIGHT)
        if dead():
            game.io.tap("e")                               # "keep" the amulet prompt if it shows (closes it)
            loot(game, 13.5, 7, RIGHT)
            return _killed("kingbeetle")
    return False


def tunnel_bear(game):
    for attempt in range(2):
        game.reset()
        CTRL.set_status("Going to Tunnel Bear")
        game.goto_cannon()
        game.io.tap("e"); CTRL.sleep(1)
        game.io.down(LEFT); CTRL.sleep(0.1); game.io.tap("space", 2); CTRL.sleep(0.9); game.io.up(LEFT)
        CTRL.sleep(6)
        game.walk(10, FWD, LEFT); game.walk(5, BACK); game.walk(15, RIGHT); game.walk(10, BACK)
        CTRL.sleep(3)
        game.rotate(ROT_RIGHT, 4); game.rotate(ROT_UP, 3)
        game.rotate(ROT_LEFT, 2); game.rotate(ROT_DOWN, 3)
        CTRL.sleep(2)
        CTRL.set_status("Looking for Tunnel Bear")
        _move(game, 6000, BACK); _move(game, 550, LEFT)
        if not _found(game):
            _missing("tunnelbear"); return False
        game.rotate(ROT_UP, 3)
        CTRL.set_status("Fighting Tunnel Bear")
        for _ in range(120):
            for _ in range(15):                            # keep backing away while it's close
                if _seen(game, "tunnelbear", "high", 5):
                    break
                _move(game, 200, BACK)
            if _seen(game, "tunnelbeardead", "lowright"):
                game.rotate(ROT_DOWN, 3)
                _move(game, 12000, FWD); _move(game, 18000, BACK)   # walk over the loot
                return _killed("tunnelbear")
            CTRL.sleep(1)
    return False


def stump_snail(game, minutes=None):
    """Gather in Stump field while the bees fight the snail (it has a lot of health)."""
    minutes = minutes or SETTINGS["quests"].get("snail_minutes", 30)
    game.reset()
    CTRL.set_status("Going to Stump Snail")
    game.goto_field("Stump")
    if not _found(game):
        _missing("stumpsnail"); return False
    CTRL.set_status("Fighting Stump Snail")
    game.rotate(ROT_UP, 2)
    pattern = [(2.5, RIGHT), (2.5, FWD), (2.5, LEFT), (5, BACK), (2.5, LEFT), (2.5, FWD), (5, RIGHT),
               (2.5, BACK), (2.5, LEFT), (5, FWD), (2.5, LEFT), (2.5, BACK), (2.5, RIGHT)]
    end = time.monotonic() + minutes * 60
    game.io.click_down()
    try:
        while time.monotonic() < end:
            for step in pattern:
                game.walk(*step)
            if not game.health_bars():
                CTRL.sleep(2)
                if not game.health_bars():
                    game.io.click_up(); game.io.tap("e")   # keep/close the Shell Amulet prompt
                    return _killed("stumpsnail")
    finally:
        game.io.click_up()
    CTRL.log(f"Stump Snail still alive after {minutes} minutes - Nova will come back to it")
    mark("boss_stumpsnail", time.time() - BOSSES["stumpsnail"][1] + 1800)
    return False


def coconut_crab(game):
    if not fight_in_field(game, "Coconut", "Coconut Crab", timeout=300):
        _missing("coconutcrab"); return False
    return _killed("coconutcrab")


FIGHTS = {"kingbeetle": king_beetle, "tunnelbear": tunnel_bear, "stumpsnail": stump_snail,
          "coconutcrab": coconut_crab}


def fight(game, key):
    label, _r, bees = BOSSES[key]
    if SETTINGS["general"]["hive_bees"] < bees:
        CTRL.log(f"{label}: you need about {bees} bees to win - skipping for now"); return False
    if not ready(key):
        CTRL.log(f"{label} isn't back yet"); return False
    return FIGHTS[key](game)
