"""Using items on your bees for quests: Royal Jelly, feeding treats/berries, levelling.

Nova never guesses which bee to use. You pick the bee once by clicking it in a screenshot of your hive
(the same camera view Nova gets after every reset). Then, like Natro's tools, Nova drags the item from
your inventory onto that bee, confirms, and reads what the game shows:
- Royal Jelly: the new bee's card. If it rolled something you protect (like a Mythic), Nova stops
  using jelly on that bee and tells you. Every roll is written down.
- Feeding: types the amount into the Feed box."""
import re
import time

import cv2
import numpy as np

from ..core import vision as V
from ..core.control import CTRL
from ..settings import SETTINGS, STATE, CONFIG_DIR, stat
from . import menus

HIVE_SHOT = CONFIG_DIR / "hive.png"
FOOD = {"treat": "Treat", "treats": "Treat", "blueberr": "Blueberry", "strawberr": "Strawberry",
        "pineapple": "Pineapple", "sunflower seed": "SunflowerSeed", "bitterberr": "Bitterberry",
        "neonberr": "Neonberry"}
RARITIES = ("common", "rare", "epic", "legendary", "mythic", "event")
MYTHIC_BGR = (255, 164, 189)                 # Natro's mythic colour 0xbda4ff


def cfg():
    return SETTINGS["bees"]


def snap_hive(game):
    """Reset (so the camera is where it always is) and save a screenshot of the hive for picking a bee."""
    game.reset()
    CTRL.sleep(0.5)
    cv2.imwrite(str(HIVE_SHOT), game.frame())
    CTRL.log("took a picture of your hive - click your bee in Nova")
    back_to_nova(game)


def back_to_nova(game):
    """Switch back to Nova's window so you see the picture straight away."""
    from ..core.platform import IS_WINDOWS
    if IS_WINDOWS:
        return                                   # Nova brings its own window up on Windows
    game.io.release_all()
    game.io.tap("super"); CTRL.sleep(0.8)        # GNOME: search for Nova in the overview and switch to it
    for c in "nova macro":
        game.io.tap("space" if c == " " else c); CTRL.sleep(0.05)
    CTRL.sleep(0.8); game.io.tap("enter")


def _drag_item_to_bee(game, item_img, bee):
    """Natro's feeder: find the item in the inventory and drag it onto the bee. True if dropped."""
    pos = menus.inventory_search(game, item_img, max_scrolls=40)
    if pos is None:
        CTRL.log(f"couldn't find {item_img} in your inventory")
        return False
    bx, by = bee
    game.io.move(*pos); CTRL.sleep(0.1)
    game.io.click_down(); CTRL.sleep(0.1)
    game.io.move(bx, by); CTRL.sleep(0.15)
    game.io.click_up()
    return True


def _wait_for(game, name, x, y, w, h, tol=2, tries=10):
    for _ in range(tries):
        CTRL.sleep(0.1)
        hit = V.find(V.crop(game.frame(), x, y, w, h)[0], name, tol)
        if hit:
            return x + hit[0], y + hit[1]
    return None


def _yes(game):
    W, H = game.W, game.H
    hit = _wait_for(game, "yes", W // 2 - 250, H // 2 - 52, 500, 150)
    if hit:
        game.io.move(hit[0] + 5, hit[1] + 5); CTRL.sleep(0.1); game.io.click()
    return bool(hit)


def read_card(game):
    """The bee card the game shows after Royal Jelly: (name, rarity, gifted)."""
    W, H = game.W, game.H
    x, y = W // 2 - 155, int(H * 0.4) - 135
    card = V.crop(game.frame(), x, y, 310, 205)[0]
    text = menus.ocr(card, psm=6).lower()
    m = re.search(r"([a-z]+)\s+bee\b", text)
    name = (m.group(1).title() + " Bee") if m else "?"
    rarity = next((r for r in RARITIES if r in text), None)
    a = card.astype(int)
    if rarity is None and np.any(np.all(np.abs(a - MYTHIC_BGR) <= 6, axis=2)):
        rarity = "mythic"
    gifted = False                             # Royal Jelly never makes a gifted bee
    return name, rarity or "?", gifted


def use_royal_jelly(game, count=1):
    """Use Royal Jelly on your picked bee up to `count` times. Returns how many were used."""
    c = cfg()
    bee = c.get("jelly_xy")
    if not bee:
        CTRL.log("Royal Jelly quest: pick a bee for Royal Jelly first (Quests page)")
        return 0
    if c.get("jelly_locked"):
        CTRL.log(f"Royal Jelly quest skipped: your jelly bee became a {c['jelly_locked']} - pick another bee")
        return 0
    used = 0
    for _ in range(count):
        CTRL.check()
        game.reset(); CTRL.sleep(0.4)
        CTRL.set_status(f"Using Royal Jelly ({used + 1}/{count})")
        if not _drag_item_to_bee(game, "RoyalJelly", bee):
            break
        if not _yes(game):
            CTRL.log("no Yes button after dropping the Royal Jelly - is the bee picked right?")
            menus.close_menus(game); break
        CTRL.sleep(0.9)
        name, rarity, gifted = read_card(game)
        used += 1
        stat("royal_jellies")
        hist = STATE.data.setdefault("jelly_history", [])
        hist.append({"t": int(time.time()), "bee": name, "rarity": rarity, "gifted": gifted})
        del hist[:-50]
        STATE.save()
        CTRL.log(f"Royal Jelly: rolled {'gifted ' if gifted else ''}{name} ({rarity})")
        stop = c.get("jelly_stop", {})
        if stop.get(rarity):
            what = f"{'gifted ' if gifted else ''}{rarity} {name}".strip()
            c["jelly_locked"] = what
            SETTINGS.save()
            CTRL.log(f"you got a {what}! Nova won't use Royal Jelly on that bee any more.")
            menus.close_menus(game)
            break
        menus.close_menus(game)
    return used


def feed(game, food, count):
    """Feed `count` of a food (Treat, Blueberry...) to your feeding bee. Returns True if it fed."""
    c = cfg()
    bee = c.get("feed_xy") or c.get("jelly_xy")
    if not bee:
        CTRL.log("feeding quest: pick a bee to feed first (Quests page)")
        return False
    have = menus.inventory_count(game, food)
    menus.close_menus(game)
    if have is not None and have < count:
        if food == "Treat":
            from .others import do_collect
            from ..settings import last, COLLECTIBLES
            if time.time() - last("collect_treatdis") > COLLECTIBLES["treatdis"][1]:
                do_collect(game, "treatdis")
                have = menus.inventory_count(game, food); menus.close_menus(game)
        if not have:
            CTRL.log(f"feeding quest: you have no {food} left")
            return False
        count = min(count, have)
    game.reset(); CTRL.sleep(0.4)
    CTRL.set_status(f"Feeding {count} {food}")
    if not _drag_item_to_bee(game, food, bee):
        return False
    W, H = game.W, game.H
    x, y = (54 * W) // 100 - 300, game.yoff + (46 * H) // 100 - 59
    hit = _wait_for(game, "feed", x, y, 250, 100)
    if not hit:
        CTRL.log("the Feed box didn't open")
        menus.close_menus(game)
        return False
    game.io.move(hit[0] + 140, hit[1] + 5); CTRL.sleep(0.1); game.io.click(); CTRL.sleep(0.1)
    for ch in str(int(count)):
        game.io.tap(ch); CTRL.sleep(0.1)
    game.io.move(hit[0] + 5, hit[1] + 5); CTRL.sleep(0.1); game.io.click()
    CTRL.sleep(0.8)
    menus.close_menus(game)
    CTRL.log(f"fed {count} {food}")
    return True


def quest_action(game, a):
    """Run a quest objective about bees. Returns True if it did something, False to skip."""
    obj = a.get("_obj", "").lower()
    n = re.search(r"(\d[\d,]*)", obj)
    count = int(n.group(1).replace(",", "")) if n else 1
    kind = a["do"]
    if kind == "jelly":
        return use_royal_jelly(game, min(count, 10)) > 0
    if kind == "feed":
        food = next((v for k, v in FOOD.items() if k in obj), "Treat")
        return feed(game, food, min(count, 500))
    if kind == "level":
        if cfg().get("level_method") != "treats":
            CTRL.log("levelling quest: your bees level up as Nova plays (Quests page to feed treats instead)")
            return False
        return feed(game, "Treat", int(cfg().get("treats_per_visit", 50)))
    return False
