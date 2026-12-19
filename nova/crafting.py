"""Crafting goals: pick something to craft and Nova works on its materials, then goes back to the
normal loop.

For each missing material Nova uses what it knows gets it: gathering in the field it drops in
(Coconuts, Pineapples, Sunflower Seeds...), its dispenser, Vicious Bee for Stingers, and Memory
Matches / quests for the rest (Glitter, Enzymes, Oil, Star Jelly...). Honey is read from the screen;
other counts are read from your inventory where Nova has the item's picture, otherwise you type
what you have in the Crafting tab."""
import json

from .core.control import CTRL
from .settings import SETTINGS, STATE, DATA, COLLECTIBLES, last

RECIPES = json.loads((DATA / "recipes.json").read_text())
ITEMS = RECIPES["items"]
SOURCES = RECIPES["sources"]


def needs(item):
    r = ITEMS[item]
    return {"Honey": r["honey"], **r["materials"]}


def have():
    return STATE.data.setdefault("materials", {})


def set_have(material, n):
    have()[material] = int(n); STATE.save()


def missing(item):
    h = have()
    return {m: n - h.get(m, 0) for m, n in needs(item).items() if h.get(m, 0) < n}


def active_goal():
    g = SETTINGS["crafting"]
    return g["goal"] if g["enabled"] and g["goal"] in ITEMS else None


def source(material):
    return SOURCES.get(material, {"task": "memory_match"} if material != "Honey" else {"field": None})


def next_action():
    """What to do next for the goal: ('field', name) / ('collect', key) / ('task', name) / ('honey', None)
    / ('done', None). Dispensers come first when ready, then fields, then other tasks, honey last."""
    item = active_goal()
    if not item:
        return None
    miss = missing(item)
    if not miss:
        return ("done", item)
    import time
    for m in miss:
        src = source(m)
        key = src.get("collect")
        if key and key in COLLECTIBLES and time.time() - last(f"collect_{key}") > COLLECTIBLES[key][1]:
            return ("collect", key)
    for m in miss:
        if source(m).get("field"):
            return ("field", source(m)["field"])
    for m in miss:
        if source(m).get("task"):
            return ("task", source(m)["task"])
    return ("honey", None)


def refresh_counts(game):
    """Read honey from the screen and inventory counts where possible."""
    from .tasks import menus
    item = active_goal()
    if not item:
        return
    honey = menus.read_honey(game)
    if honey:
        set_have("Honey", honey)
    for m in missing(item):
        img = RECIPES["inventory_images"].get(m)
        if img:
            n = menus.inventory_count(game, img)
            if n is not None:
                set_have(m, n)
    menus.close_menus(game)


def summary(item):
    h, lines = have(), []
    for m, n in needs(item).items():
        got = h.get(m, 0)
        lines.append(f"{'✓' if got >= n else '·'} {m}: {got:,} / {n:,}")
    return "\n".join(lines)
