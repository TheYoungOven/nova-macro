"""Crafting goals: pick what you want to craft (one or more, in order) and Nova works out everything it
needs, gets it, and goes back to the normal loop.

- Nova reads your inventory itself (item names and counts), so you never type what you have.
  The last counts are saved, so progress survives restarts.
- Materials the Blender makes (extracts, Enzymes, Oil, Glue, Glitter, Star Jelly, waxes, potions...)
  are planned all the way down to their ingredients, and Nova runs the Blender (Natro's routine).
  Blender recipes are from the Bee Swarm Simulator wiki.
- Raw materials come from where they really come from: fields, dispensers, the Vicious Bee,
  Memory Match, or a giver's quests (Spirit Petals only come from Spirit Bear's quests).
"""
import json
import math
import time

from .core.control import CTRL
from .settings import SETTINGS, STATE, DATA, COLLECTIBLES, last

RECIPES = json.loads((DATA / "recipes.json").read_text())
ITEMS = RECIPES["items"]                     # gear you can craft at a shop: honey + materials

# The Blender (Badge Bearer's Guild): each item takes 5 minutes.
BLENDER = {
    "Red Extract": {"Royal Jelly": 10, "Strawberry": 50},
    "Blue Extract": {"Royal Jelly": 10, "Blueberry": 50},
    "Enzymes": {"Royal Jelly": 10, "Pineapple": 50},
    "Oil": {"Royal Jelly": 10, "Sunflower Seed": 50},
    "Glue": {"Royal Jelly": 10, "Gumdrops": 50},
    "Tropical Drink": {"Coconut": 10, "Enzymes": 2, "Oil": 2},
    "Gumdrops": {"Pineapple": 3, "Strawberry": 3, "Blueberry": 3},
    "Moon Charm": {"Royal Jelly": 1, "Pineapple": 5, "Gumdrops": 5},
    "Glitter": {"Moon Charm": 25, "Magic Bean": 1},
    "Star Jelly": {"Royal Jelly": 100, "Glitter": 3},
    "Purple Potion": {"Neonberry": 3, "Red Extract": 3, "Blue Extract": 3, "Glue": 3},
    "Soft Wax": {"Honeysuckle": 5, "Oil": 1, "Enzymes": 1, "Royal Jelly": 10},
    "Hard Wax": {"Soft Wax": 3, "Enzymes": 3, "Bitterberry": 33, "Royal Jelly": 33},
    "Swirled Wax": {"Hard Wax": 3, "Soft Wax": 9, "Purple Potion": 6, "Royal Jelly": 3333},
    "Caustic Wax": {"Hard Wax": 5, "Enzymes": 5, "Neonberry": 25, "Royal Jelly": 5252},
    "Smooth Dice": {"Field Dice": 3, "Soft Wax": 3, "Whirligig": 3, "Oil": 3},
    "Loaded Dice": {"Smooth Dice": 3, "Hard Wax": 3, "Oil": 3, "Glue": 1},
    "Super Smoothie": {"Neonberry": 3, "Star Jelly": 3, "Purple Potion": 3, "Tropical Drink": 6},
    "Turpentine": {"Super Smoothie": 10, "Caustic Wax": 10, "Star Jelly": 100, "Honeysuckle": 1000},
}
BLENDER_IMAGES = {"Red Extract": "RedExtractB", "Blue Extract": "BlueExtractB", "Enzymes": "EnzymesB", "Oil": "OilB",
                  "Glue": "GlueB", "Tropical Drink": "TropicalDrinkB", "Gumdrops": "GumdropsB",
                  "Moon Charm": "MoonCharmsB", "Glitter": "GlitterB", "Star Jelly": "StarJellyB",
                  "Purple Potion": "PurplePotionB", "Soft Wax": "SoftWaxB", "Hard Wax": "HardWaxB",
                  "Swirled Wax": "SwirledWaxB", "Caustic Wax": "CausticWaxB", "Smooth Dice": "SmoothDiceB",
                  "Loaded Dice": "LoadedDiceB", "Super Smoothie": "SuperSmoothieB", "Turpentine": "TurpentineB"}
BLEND_SECONDS = 300

# Where raw materials come from, in the order Nova tries them.
SOURCES = {
    "Honey": [("gather", None)],
    "Coconut": [("collect", "coconutdis"), ("field", "Coconut")],
    "Pineapple": [("field", "Pineapple")],
    "Sunflower Seed": [("field", "Sunflower")],
    "Strawberry": [("collect", "strawberrydis"), ("field", "Strawberry")],
    "Blueberry": [("collect", "blueberrydis"), ("field", "Blue Flower")],
    "Treat": [("collect", "treatdis")],
    "Royal Jelly": [("collect", "royaljellydis"), ("task", "memory_match")],
    "Glue": [("collect", "gluedis")],
    "Stinger": [("task", "vicious")],
    "Spirit Petal": [("quest", "spirit")],
    "Magic Bean": [("task", "memory_match"), ("quest", None)],
    "Neonberry": [("task", "memory_match"), ("quest", None)],
    "Bitterberry": [("task", "memory_match"), ("quest", None)],
    "Honeysuckle": [("task", "memory_match"), ("quest", None)],
    "Whirligig": [("task", "memory_match"), ("quest", None)],
    "Field Dice": [("task", "memory_match"), ("quest", None)],
    "Diamond Egg": [("task", "memory_match"), ("quest", None)],
    "Moon Charm": [("task", "memory_match")],
    "Glitter": [("task", "memory_match")],
    "Star Jelly": [("task", "memory_match")],
}
MANUAL = {k: "Nova can't get this one by itself yet - get it yourself and Nova will see it in your inventory"
          for k in ("Comforting Vial", "Invigorating Vial", "Motivating Vial", "Refreshing Vial", "Satisfying Vial")}
# Expensive to blend from scratch (thousands of fruit): only blend these when you already have the ingredients,
# otherwise get them from Memory Match / quests.
PREFER_DROPS = {"Glitter", "Star Jelly", "Moon Charm", "Super Smoothie", "Turpentine", "Swirled Wax", "Caustic Wax",
                "Loaded Dice", "Smooth Dice"}


# Hard to get again: when you queue several goals, Nova keeps these for later goals instead of using them up.
HARD = {"Spirit Petal", "Star Jelly", "Glitter", "Magic Bean", "Diamond Egg", "Neonberry", "Bitterberry",
        "Honeysuckle", "Whirligig", "Field Dice", "Moon Charm", "Royal Jelly", "Super Smoothie", "Turpentine",
        "Swirled Wax", "Caustic Wax", "Hard Wax", "Purple Potion", "Stinger"} | set(MANUAL)
SESSION = {"baseline": None}      # what you had when Nova first looked this session


def use_blender():
    return SETTINGS["crafting"].get("blender", True)


# ------------------------------------------------------------------ goals & counts
def goals():
    c = SETTINGS["crafting"]
    if "goals" not in c:                         # older settings had one goal
        c["goals"] = [c.get("goal")] if c.get("goal") in ITEMS else []
    c["goals"] = [g for g in c["goals"] if g in ITEMS]
    return c["goals"]


def have():
    return STATE.data.setdefault("materials", {})


def set_have(material, n):
    have()[material] = int(n)
    STATE.data["materials_read_at"] = time.time()
    STATE.save()


def needs(item):
    r = ITEMS[item]
    return {"Honey": r["honey"], **r["materials"]}


def finished():
    return STATE.data.setdefault("crafted", [])


def active_goal():
    if not SETTINGS["crafting"]["enabled"]:
        return None
    for g in goals():
        if g not in finished():
            return g
    return None


def available(item):
    """What Nova may use for `item`: everything you have, or only what you got this session (Crafting setting),
    minus hard-to-get materials your later goals need."""
    h = dict(have())
    if SETTINGS["crafting"].get("session_only") and SESSION["baseline"] is not None:
        h = {m: max(0, n - SESSION["baseline"].get(m, 0)) for m, n in h.items()}
    todo = [g for g in goals() if g not in finished()]
    later = todo[todo.index(item) + 1:] if item in todo else []
    for g in later:
        for m, n in needs(g).items():
            if m in HARD:
                h[m] = max(0, h.get(m, 0) - n)
    return h


def plan(item):
    """Everything still needed for `item`: {'raw': {material: n}, 'blend': [(item, n), ...] (ingredients first),
    'manual': {material: n}}. Uses what you already have at every level."""
    stock = available(item)
    raw, manual, blend = {}, {}, []

    def need(mat, n):
        take = min(stock.get(mat, 0), n)
        stock[mat] = stock.get(mat, 0) - take
        n -= take
        if n <= 0:
            return
        ready = all(stock.get(i, 0) >= k * n for i, k in BLENDER.get(mat, {}).items())
        if use_blender() and mat in BLENDER and (mat not in PREFER_DROPS or ready):
            for ing, k in BLENDER[mat].items():
                need(ing, k * n)
            blend.append((mat, n))
        elif mat in MANUAL:
            manual[mat] = manual.get(mat, 0) + n
        else:
            raw[mat] = raw.get(mat, 0) + n

    for mat, n in needs(item).items():
        need(mat, n)
    merged = {}
    for mat, n in blend:
        merged[mat] = merged.get(mat, 0) + n
    order = []
    for mat, _ in blend:
        if mat not in order:
            order.append(mat)
    return {"raw": raw, "blend": [(m, merged[m]) for m in order], "manual": manual}


def missing(item):
    h = have()
    return {m: n - h.get(m, 0) for m, n in needs(item).items() if h.get(m, 0) < n}


def can_blend(mat, n, item=None):
    h = available(item) if item else have()
    return all(h.get(ing, 0) >= k * n for ing, k in BLENDER[mat].items())


def blender_busy():
    return time.time() < STATE.data.get("blender_until", 0)


def next_action():
    """What to do next: ('blender', (item, amount)) / ('collect', key) / ('field', name) / ('task', name) /
    ('quest', giver) / ('honey', None) / ('done', item) / None."""
    item = active_goal()
    if not item:
        return None
    p = plan(item)
    if not p["raw"] and not p["blend"] and not p["manual"]:
        return ("done", item)
    if p["blend"] and not blender_busy():
        for mat, n in p["blend"]:
            if can_blend(mat, 1, item):
                h = available(item)
                most = min(h.get(ing, 0) // k for ing, k in BLENDER[mat].items())
                return ("blender", (mat, int(min(n, most, 999))))
    for mat in list(p["raw"]) + [m for m, _ in p["blend"]]:
        for kind, what in SOURCES.get(mat, []):
            if kind == "collect" and what in COLLECTIBLES and time.time() - last(f"collect_{what}") > COLLECTIBLES[what][1]:
                return ("collect", what)
    for mat in p["raw"]:
        for kind, what in SOURCES.get(mat, []):
            if kind == "field":
                return ("field", what)
    for mat in p["raw"]:
        for kind, what in SOURCES.get(mat, []):
            if kind in ("task", "quest"):
                return (kind, what)
    return ("honey", None)


def refresh_counts(game, all_goals=False):
    """Read honey from the screen and the materials from your inventory (for the current goal, or all goals)."""
    from .tasks import menus
    todo = [g for g in goals() if g not in finished()] if all_goals else [active_goal()]
    todo = [g for g in todo if g]
    if not todo:
        return
    honey = menus.read_honey(game)
    if honey:
        set_have("Honey", honey)
    wanted = set()
    for item in todo:
        p = plan(item)
        wanted |= set(needs(item)) | set(p["raw"]) | set(p["manual"]) | {m for m, _ in p["blend"]}
        for m, _ in p["blend"]:
            wanted |= set(BLENDER[m])
    wanted.discard("Honey")
    counts = menus.scan_inventory(game, wanted)
    for m in wanted:
        set_have(m, counts.get(m, 0))        # not in the inventory = you have none
    if SESSION["baseline"] is None:
        SESSION["baseline"] = dict(have())   # "this session" starts from here
    menus.close_menus(game)


def summary(item):
    h, lines = have(), []
    for m, n in needs(item).items():
        got = h.get(m, 0)
        lines.append(f"{'✓' if got >= n else '·'} {m}: {got:,} / {n:,}")
    return "\n".join(lines)


def how_to_get(mat):
    """A short plain-English line on how Nova gets a material."""
    if mat in MANUAL:
        return MANUAL[mat]
    if use_blender() and mat in PREFER_DROPS:
        recipe = ", ".join(f"{k} {i}" for i, k in BLENDER[mat].items())
        return f"Memory Match, quests (or the Blender once you have {recipe})"
    if use_blender() and mat in BLENDER:
        extra = [COLLECTIBLES[w][2] for k, w in SOURCES.get(mat, []) if k == "collect"]
        recipe = ", ".join(f"{k} {i}" for i, k in BLENDER[mat].items())
        return "Blender" + (f" (and the {extra[0]})" if extra else "") + ": " + recipe
    words = []
    for kind, what in SOURCES.get(mat, []):
        if kind == "collect":
            words.append(COLLECTIBLES[what][2])
        elif kind == "field":
            words.append(f"gathering in {what}")
        elif kind == "task":
            words.append({"vicious": "Vicious Bee", "memory_match": "Memory Match"}.get(what, what))
        elif kind == "quest":
            words.append("Spirit Bear's quests" if what == "spirit" else "quests")
        elif kind == "gather":
            words.append("gathering")
    return ", ".join(words) or "Memory Match / quests"


def blend_minutes_left():
    return max(0, math.ceil((STATE.data.get("blender_until", 0) - time.time()) / 60))
