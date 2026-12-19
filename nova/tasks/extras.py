"""Field boosters, Commando Chick, Mondo Chick and Memory Match (ported from Natro Macro)."""
import datetime
import random
import time

import numpy as np

from ..core import vision as V
from ..core.control import CTRL
from ..settings import SETTINGS, last, mark, stat
from ..game import FWD, LEFT, BACK, RIGHT, ROT_LEFT, ROT_RIGHT, ZOOM_IN, ZOOM_OUT
from .others import loot


def _lowright(game, name, tol=50):
    f = game.frame()
    return V.find(f[game.H // 2:, game.W // 2:], name, tol) is not None


def _utc_minute():
    return datetime.datetime.now(datetime.timezone.utc).minute

# ------------------------------------------------------------------ boosters
BOOSTERS = {"blue": "Blue Field Booster", "red": "Red Field Booster", "mountain": "Mountain Top Booster"}
BOOSTER_COOLDOWN = 2700     # 45 minutes
BOOSTER_EXIT = {"mountain": [(8, LEFT)], "red": [(8, BACK), (4.5, FWD, RIGHT)], "blue": [(8, RIGHT)]}
BOOSTER_FIELDS = {  # which fields each booster can boost (Natro's FieldBooster table)
    "blue": ["Pine Tree", "Bamboo", "Blue Flower", "Stump"],
    "red": ["Rose", "Strawberry", "Mushroom", "Pepper"],
    "mountain": ["Cactus", "Pumpkin", "Pineapple", "Spider", "Clover", "Dandelion", "Sunflower"],
}
BOOST_SECONDS = 900         # a field boost lasts 15 minutes


def boosted_field(game, candidates, tries=10):
    """Which of these fields shows a boost icon in the buff bar (Natro's nm_fieldBoostCheck)."""
    for _ in range(tries):
        strip = V.crop(game.frame(), 0, game.yoff + 36, game.W, 38)[0]
        for name in candidates:
            if V.find(strip, f"boost_{name.replace(' ', '').lower()}1", 35) is not None:
                return name
        CTRL.sleep(0.2)
    return None


def chase_field():
    """The boosted field to gather in right now, if 'gather in the boosted field' is on and a boost is running."""
    b = SETTINGS["boost"]
    from ..settings import STATE
    cur = STATE["timers"].get("boosted_field")
    if not b.get("chase") or not cur or time.time() - last("boosted_at") > BOOST_SECONDS:
        return None
    return cur


def boosters_due():
    b, now = SETTINGS["boost"], time.time()
    return [k for k in BOOSTERS if b.get(k) and now - last(f"boost_{k}") > BOOSTER_COOLDOWN]


def do_booster(game, key):
    for attempt in range(2):
        game.reset()
        CTRL.set_status(f"Using the {BOOSTERS[key]}")
        game.run_path("gtb", key)
        CTRL.sleep(0.5)
        if game.e_button():
            game.press_e()
            CTRL.sleep(1)
            mark(f"boost_{key}")
            for step in BOOSTER_EXIT[key]:
                game.walk(*step)
            CTRL.log(f"used the {BOOSTERS[key]}")
            allowed = SETTINGS["boost"].get("chase_fields") or BOOSTER_FIELDS[key]
            field = boosted_field(game, BOOSTER_FIELDS[key])
            if field:
                CTRL.log(f"{BOOSTERS[key]} boosted {field}")
                if SETTINGS["boost"].get("chase") and field in allowed:
                    from ..settings import STATE
                    STATE["timers"]["boosted_field"] = field
                    mark("boosted_at")
            return True
    # not ready yet (someone else used it / timer off): try again in 20 minutes
    mark(f"boost_{key}", time.time() - BOOSTER_COOLDOWN + 1200)
    return False

# ------------------------------------------------------------------ Ant Challenge (Natro's nm_Ant)
def ant_prompt(game, name):
    """Find a Natro prompt bitmap (keep / passnone / passfull) in the middle of the screen."""
    area, (ax, ay) = V.crop(game.frame(), game.W // 2 - 250, 0, 500, game.H)
    hit = V.find(area, name, 2)
    return (ax + hit[0], ay + hit[1]) if hit else None


def do_ant_challenge(game, max_seconds=300):
    """Collect an Ant Pass on the way, then play the Ant Challenge: sprinkler down, attack until it ends,
    keep your old amulet. Returns True if a challenge was played."""
    for attempt in range(2):
        game.reset()
        CTRL.set_status("Ant Challenge: getting an Ant Pass" + (" (attempt 2)" if attempt else ""))
        game.run_path("gtc", "antpass")
        CTRL.sleep(0.5)
        if game.e_button():
            game.press_e(); CTRL.sleep(0.5)
            mark("collect_antpass")
        game.walk(12, FWD, RIGHT); game.walk(4, FWD)
        CTRL.sleep(0.5)
        if not game.e_button():
            if ant_prompt(game, "passnone"):
                CTRL.log("Ant Challenge: you have no Ant Pass")
                return False
            continue
        game.press_e(); CTRL.sleep(0.5)
        CTRL.set_status("Ant Challenge: attacking")
        game.io.tap("1")                         # sprinkler
        game.walk(9, BACK); game.walk(3, RIGHT, FWD); game.walk(1, FWD)
        game.io.move(350, game.yoff + 100)
        game.io.click_down()
        start = time.monotonic()
        try:
            while time.monotonic() - start < max_seconds:
                CTRL.sleep(1)
                keep = ant_prompt(game, "keep")
                if keep:                         # the challenge ended with an amulet offer
                    game.io.click_up()
                    game.io.click(keep[0] + 10, keep[1] + 10)
                    CTRL.log("Ant Challenge done (kept your old amulet)")
                    break
        finally:
            game.io.click_up()
        stat("ant_challenges")
        return True
    CTRL.log("couldn't start the Ant Challenge")
    return False

# ------------------------------------------------------------------ Commando Chick (Natro's walk route)
COMMANDO_ROUTE = """
nm_gotoramp()
nm_Walk(44.75, BackKey, LeftKey)
nm_Walk(42.5, LeftKey)
nm_Walk(8.5, BackKey)
nm_Walk(22.5, LeftKey)
send "{" RotLeft " 2}"
nm_Walk(27, FwdKey)
nm_Walk(12, LeftKey, FwdKey)
nm_Walk(11, FwdKey)
nm_Walk(10, LeftKey)
HyperSleep(50)
nm_Walk(6, RightKey)
HyperSleep(50)
nm_Walk(2, LeftKey)
HyperSleep(50)
nm_Walk(7, FwdKey)
HyperSleep(750)
send "{space down}"
HyperSleep(50)
send "{space up}"
nm_Walk(%STEP1%, FwdKey)
HyperSleep(750)
Loop 3
{
    send "{space down}"
    HyperSleep(50)
    send "{space up}"
    nm_Walk(%STEP2%, FwdKey)
    HyperSleep(750)
}
nm_Walk(1, FwdKey)
send "{space down}"
HyperSleep(50)
send "{space up}"
nm_Walk(6, FwdKey)
HyperSleep(750)
nm_Walk(5, FwdKey)
HyperSleep(50)
nm_Walk(9, BackKey)
Sleep 4000
send "{space down}"
HyperSleep(50)
send "{space up}"
nm_Walk(0.5, BackKey)
HyperSleep(1500)
"""


def commando_due():
    c = SETTINGS["commando"]
    return c["enabled"] and time.time() - last("commando") > c["minutes"] * 60


def do_commando(game):
    fast = game.speed >= 34
    route = COMMANDO_ROUTE.replace("%STEP1%", "4.5" if fast else "5.5").replace("%STEP2%", "5" if fast else "6")
    for attempt in range(2):
        game.reset()
        CTRL.set_status("Commando Chick: walking to the Commando tunnel")
        game.run_ahk(route)
        if _lowright(game, "ChickFled"):
            CTRL.log("Commando Chick fled, trying again")
            continue
        game.io.tap(ZOOM_IN, 4)
        if not any(game.health_bars() or CTRL.sleep(0.25) for _ in range(20)):
            CTRL.log("no Commando Chick - checking again in 30 minutes")
            break
        CTRL.set_status("Fighting Commando Chick")
        limit = SETTINGS["commando"]["max_fight_minutes"] * 60
        start, misses = time.monotonic(), 0
        while time.monotonic() - start < limit:
            game.io.click(); CTRL.sleep(0.1)
            if _lowright(game, "ChickDead"):
                stat("bosses"); CTRL.log("Commando Chick defeated")
                break
            if game.health_bars():
                misses = 0
            else:
                misses += 1
                if misses > 60:
                    CTRL.log("Commando Chick's health bar is gone, assuming it's dead"); break
        break
    game.io.tap(ZOOM_OUT, 4)
    mark("commando")

# ------------------------------------------------------------------ Mondo Chick
def mondo_due():
    m = SETTINGS["mondo"]
    return m["enabled"] and _utc_minute() < 14 and time.time() - last("mondo") > 960


def do_mondo(game):
    """Mondo Chick spawns on Mountain Top at the start of every hour. Kill it, or just stand there for its buff."""
    action = SETTINGS["mondo"]["action"]
    CTRL.set_status(f"Mondo Chick ({action})")
    game.reset()
    game.run_path("gtp", "mountaintop")
    game.walk(14, RIGHT); game.rotate(ROT_LEFT)
    found = False
    for _ in range(20):
        bars = game.health_bars()
        if any(frac < 0.999 for _, _, frac in bars):     # Mondo damages itself; a full bar is a planter
            found = True
            break
        CTRL.sleep(0.25)
    if not found:
        CTRL.log("no Mondo Chick on Mountain Top")
        mark("mondo"); return
    if action == "Buff":
        CTRL.sleep(SETTINGS["mondo"]["buff_seconds"])
    else:
        start, quiet = time.monotonic(), 0
        while time.monotonic() - start < 900 and _utc_minute() < 15:
            bars = game.health_bars()
            quiet = quiet + 1 if not bars or all(fr >= 0.999 for _, _, fr in bars) else 0
            if quiet >= 60 or _lowright(game, "mondo3"):
                CTRL.log("Mondo Chick defeated"); stat("bosses")
                if SETTINGS["mondo"]["loot"]:
                    game.rotate(ROT_LEFT); game.walk(7.5, FWD, RIGHT); game.walk(7.5, RIGHT)
                    loot(game, 16, 5, LEFT)
                break
            CTRL.sleep(0.25)
    mark("mondo")

# ------------------------------------------------------------------ Memory Match
MM_GAMES = {"normal": ("Memory Match", 7200), "mega": ("Mega Memory Match", 14400),
            "night": ("Night Memory Match", 28800), "extreme": ("Extreme Memory Match", 28800),
            "winter": ("Winter Memory Match", 14400)}


def memory_due():
    m, now = SETTINGS["memory_match"], time.time()
    return [k for k in MM_GAMES if m.get(k) and now - last(f"mm_{k}") > MM_GAMES[k][1]]


def do_memory_match(game, key):
    label = MM_GAMES[key][0]
    for attempt in range(2):
        game.reset()
        CTRL.set_status(f"Going to {label}")
        game.run_path("gtc", f"{key}mm")
        CTRL.sleep(0.5)
        if game.e_button():
            game.press_e(); CTRL.sleep(1.5)
            break
    else:
        mark(f"mm_{key}", time.time() - MM_GAMES[key][1] + 1800)
        return
    solve_memory_match(game, key)
    mark(f"mm_{key}")


def _mm_title(game):
    mx, my = game.W // 2, game.H // 2
    area = V.crop(game.frame(), mx - 250, my - 210, 500, 50)[0]
    if V.find(area, "MMTitleWide", 8):
        return 20
    if V.find(area, "MMTitle", 8):
        return 16
    return 0


def _tile_shot(game, x, y):
    return V.crop(game.frame(), x - 25, y - 25, 50, 50)[0].astype(np.int16)


def _same(a, b, tol=10):
    if a is None or b is None or a.shape != b.shape:
        return False
    return float(np.mean(np.abs(a - b) <= tol)) > 0.9


def solve_memory_match(game, key=None):
    """Natro's nm_SolveMemoryMatch: flip tiles two at a time, remember what each one showed and
    click known pairs first. Up to 10 chances."""
    tiles = {"extreme": 20, "winter": 20}.get(key) or _mm_title(game) or 16
    xoff = 40 if tiles == 20 else 0
    mx, my = game.W // 2, game.H // 2
    grid = [(mx - 200 + 80 * c - xoff, my - 200 + 80 * r) for c in range(1, 6) for r in range(1, 5)][:tiles]
    seen = {}            # tile index -> image
    done = set()
    CTRL.set_status("Solving Memory Match")

    def flip(i):
        x, y = grid[i]
        game.io.move(x, y); CTRL.sleep(0.4)
        game.io.click(); CTRL.sleep(0.1)
        game.io.move(mx, my - 190); CTRL.sleep(0.8)
        img = _tile_shot(game, x, y)
        seen[i] = img
        return img

    def known_pair():
        open_ = [i for i in seen if i not in done]
        for a in open_:
            for b in open_:
                if a < b and _same(seen[a], seen[b]):
                    return a, b
        return None

    for chance in range(10):
        CTRL.check()
        if not _mm_title(game) and chance > 0:
            break
        pair = known_pair()
        if pair:
            a, b = pair
            flip(a); flip(b)
            done.update(pair)
            continue
        unknown = [i for i in range(tiles) if i not in seen and i not in done]
        if not unknown:
            break
        a = random.choice(unknown)
        img = flip(a)
        match = next((j for j in seen if j != a and j not in done and _same(seen[j], img)), None)
        if match is None:
            rest = [i for i in unknown if i != a]
            if not rest:
                break
            b = random.choice(rest)
            img_b = flip(b)
            if _same(img, img_b):
                done.update((a, b))
        else:
            flip(match)
            done.update((a, match))
    # wait for the game window to close
    for _ in range(50):
        if not _mm_title(game):
            break
        CTRL.sleep(0.25)
    CTRL.log(f"Memory Match finished ({len(done) // 2} pairs)")
