"""Bee Swarm Simulator tokens and items: names, hints and icons (icons from the Bee Swarm Simulator wiki;
the art belongs to Onett)."""
from pathlib import Path

ICONS = Path(__file__).parent / "data" / "icons"

# ability tokens you pick up while gathering: key -> (name, hint)
TOKENS = {
    "token_link": ("Token Link", "Pulls in every token on the field"),
    "focus": ("Focus", "Critical power"),
    "melody": ("Melody", "Instant conversion and pollen"),
    "haste": ("Haste", "Walk faster"),
    "precise_mark": ("Precise Mark", "Super-crit power"),
    "inspire": ("Inspire", "Pollen x2 for bees in range"),
    "baby_love": ("Baby Love", "Bees work faster"),
    "pollen_mark": ("Pollen Mark", "More pollen in the marked area"),
    "honey_mark": ("Honey Mark", "More honey in the marked area"),
    "bubble": ("Bubbles", "Pop them for pollen"),
    "red_boost": ("Red Boost", "More red pollen"),
    "blue_boost": ("Blue Boost", "More blue pollen"),
    "white_boost": ("White Boost", "More white pollen"),
    "rage": ("Rage", "Bees deal more damage"),
    "blue_bomb_plus": ("Blue Bomb+", "Big blue pollen burst"),
    "red_bomb_plus": ("Red Bomb+", "Big red pollen burst"),
    "blue_bomb": ("Blue Bomb", "Blue pollen burst"),
    "red_bomb": ("Red Bomb", "Red pollen burst"),
    "fuzz_bomb": ("Fuzz Bombs", "Fuzzy Bee pollen bombs"),
    "pollen_haze": ("Pollen Haze", "Fuzzy Bee haze"),
    "honey_token": ("Honey", "A little honey"),
    "inferno": ("Inferno", "Flames on the field"),
    "summon_frog": ("Summon Frog", "Frog that pops bubbles"),
    "tabby_love": ("Tabby Love", "Tabby Bee power"),
    "glitch": ("Glitch", "Digital Bee"),
    "mind_hack": ("Mind Hack", "Digital Bee"),
    "map_corruption": ("Map Corruption", "Digital Bee"),
    "scratch": ("Scratch", "Tabby Bee"),
    "impale": ("Impale", "Vicious Bee spikes"),
    "puppy_love": ("Puppy Love", "Puppy Bee"),
    "beamstorm": ("Beamstorm", "Photon Bee"),
    "target_practice": ("Target Practice", "Precise Bee"),
    "mark_surge": ("Mark Surge", "Powers up marks"),
    "triangulate": ("Triangulate", "Cobalt/Crimson-style marks"),
    "surprise_party": ("Surprise Party", "Party pollen"),
    "rain_cloud": ("Rain Cloud", "Waters the field"),
    "tornado": ("Tornado", "Collects pollen and tokens"),
    "festive_mark": ("Festive Mark", "Beesmas mark"),
}

# items that drop as tokens (bug loot, field drops, Memory Match prizes): key -> (name, hint)
LOOT = {
    "mythic_egg": ("Mythic Egg", "Hatches a mythic bee"),
    "star_treat": ("Star Treat", "Makes a bee gifted"),
    "diamond_egg": ("Diamond Egg", "Hatches a rare+ bee"),
    "turpentine": ("Turpentine", ""),
    "atomic_treat": ("Atomic Treat", "Rerolls a bee's type"),
    "swirled_wax": ("Swirled Wax", ""),
    "caustic_wax": ("Caustic Wax", ""),
    "star_jelly": ("Star Jelly", "Rerolls into a gifted bee"),
    "gold_egg": ("Gold Egg", "Hatches an epic+ bee"),
    "magic_bean": ("Magic Bean", "Plants a sprout"),
    "cloud_vial": ("Cloud Vial", ""),
    "box_o_frogs": ("Box-O-Frogs", ""),
    "super_smoothie": ("Super Smoothie", ""),
    "purple_potion": ("Purple Potion", ""),
    "tropical_drink": ("Tropical Drink", ""),
    "hard_wax": ("Hard Wax", ""),
    "soft_wax": ("Soft Wax", ""),
    "royal_jelly": ("Royal Jelly", "Rerolls a bee"),
    "neonberry": ("Neonberry", ""),
    "bitterberry": ("Bitterberry", "Bee bond"),
    "moon_charm": ("Moon Charm", ""),
    "glitter": ("Glitter", ""),
    "micro_converter": ("Micro-Converter", "Empties your bag"),
    "field_dice": ("Field Dice", ""),
    "smooth_dice": ("Smooth Dice", ""),
    "loaded_dice": ("Loaded Dice", ""),
    "silver_egg": ("Silver Egg", "Hatches a rare+ bee"),
    "basic_egg": ("Basic Egg", "Hatches a bee"),
    "enzymes": ("Enzymes", ""),
    "oil": ("Oil", ""),
    "glue": ("Glue", "Crafting"),
    "red_extract": ("Red Extract", "Crafting"),
    "blue_extract": ("Blue Extract", "Crafting"),
    "gumdrops": ("Gumdrops", "Goo on the field"),
    "jelly_beans": ("Jelly Beans", ""),
    "stinger": ("Stinger", ""),
    "coconut": ("Coconut", "Crafting"),
    "whirligig": ("Whirligig", ""),
    "honeysuckle": ("Honeysuckle", ""),
    "pineapple": ("Pineapple", "Treat for bee XP"),
    "strawberry": ("Strawberry", "Treat for bee XP"),
    "blueberry": ("Blueberry", "Treat for bee XP"),
    "sunflower_seed": ("Sunflower Seed", "Treat for bee XP"),
    "treat": ("Treat", "Bee XP"),
    "ticket": ("Ticket", "Shops and Memory Match"),
    "night_bell": ("Night Bell", "Makes it night"),
    "ant_pass": ("Ant Pass", "Ant Challenge"),
    "robo_pass": ("Robo Pass", "Robo Bear Challenge"),
    "cog": ("Cog", "Robo Bear"),
    "translator": ("Translator", "Unlocks quests"),
    "snowflake": ("Snowflake", "Beesmas"),
    "festive_bean": ("Festive Bean", "Beesmas sprout"),
    "gingerbread_bear": ("Gingerbread Bear", "Beesmas"),
    "honey": ("Honey", "Honey"),
}
# Which prizes each Memory Match game can give (from Natro Macro's memorymatch data).
# Bits: 1 Normal, 2 Mega, 4 Night, 8 Extreme, 16 Winter.
MM_BITS = {"normal": 1, "mega": 2, "night": 4, "extreme": 8, "winter": 16}
MM_PRIZES = {"treat": 31, "sunflower_seed": 11, "blueberry": 11, "strawberry": 11, "pineapple": 11,
             "royal_jelly": 11, "gumdrops": 27, "moon_charm": 7, "ticket": 31, "jelly_beans": 27,
             "micro_converter": 31, "field_dice": 23, "magic_bean": 31, "oil": 15, "enzymes": 15, "glitter": 31,
             "night_bell": 21, "glue": 22, "red_extract": 10, "blue_extract": 10, "stinger": 14, "coconut": 10,
             "star_jelly": 30, "tropical_drink": 26, "cloud_vial": 8, "soft_wax": 16, "hard_wax": 16,
             "swirled_wax": 16, "honeysuckle": 16, "super_smoothie": 16, "smooth_dice": 16, "neonberry": 16,
             "gingerbread_bear": 16, "silver_egg": 16, "gold_egg": 24, "diamond_egg": 25}
MM_DEFAULT_TIERS = [["diamond_egg", "star_jelly"], ["gold_egg", "swirled_wax", "super_smoothie"],
                    ["cloud_vial", "magic_bean", "neonberry", "hard_wax"], ["glitter", "moon_charm", "smooth_dice"],
                    ["royal_jelly", "field_dice", "tropical_drink", "silver_egg"],
                    ["oil", "enzymes", "glue", "red_extract", "blue_extract"],
                    ["micro_converter", "ticket", "night_bell", "soft_wax"]]
MM_DEFAULT_TIERS += [[k] for k in MM_PRIZES if not any(k in t for t in MM_DEFAULT_TIERS)]


def mm_prizes(game=None):
    """Prize keys a Memory Match game can give (all games if game is None)."""
    bit = MM_BITS.get(game, 31)
    return {k: LOOT[k] for k, b in MM_PRIZES.items() if b & bit and k in LOOT}


EGGS = ("mythic_egg", "diamond_egg", "gold_egg", "silver_egg", "basic_egg")

DEFAULT_TOKEN_TIERS = [["token_link"], ["focus", "melody"], ["precise_mark", "haste"], ["inspire", "baby_love"],
                       ["pollen_mark", "honey_mark"], ["bubble"], ["red_boost", "blue_boost", "white_boost"],
                       ["blue_bomb_plus", "red_bomb_plus", "fuzz_bomb"], ["blue_bomb", "red_bomb", "pollen_haze"],
                       ["rage"]] + [[k] for k in TOKENS if k not in (
                           "token_link", "focus", "melody", "precise_mark", "haste", "inspire", "baby_love",
                           "pollen_mark", "honey_mark", "bubble", "red_boost", "blue_boost", "white_boost",
                           "blue_bomb_plus", "red_bomb_plus", "fuzz_bomb", "blue_bomb", "red_bomb", "pollen_haze",
                           "rage")]
DEFAULT_LOOT_TIERS = [["mythic_egg", "star_treat", "turpentine"], ["diamond_egg", "atomic_treat", "swirled_wax"],
                      ["star_jelly", "caustic_wax", "gold_egg"], ["magic_bean", "cloud_vial", "super_smoothie"],
                      ["royal_jelly", "hard_wax", "purple_potion"], ["neonberry", "moon_charm", "glitter"],
                      ["enzymes", "oil", "glue", "red_extract", "blue_extract"], ["stinger", "coconut", "gumdrops"],
                      ["ticket", "soft_wax", "micro_converter"]] + [[k] for k in LOOT if k not in (
                          "mythic_egg", "star_treat", "turpentine", "diamond_egg", "atomic_treat", "swirled_wax",
                          "star_jelly", "caustic_wax", "gold_egg", "magic_bean", "cloud_vial", "super_smoothie",
                          "royal_jelly", "hard_wax", "purple_potion", "neonberry", "moon_charm", "glitter", "enzymes",
                          "oil", "glue", "red_extract", "blue_extract", "stinger", "coconut", "gumdrops", "ticket",
                          "soft_wax", "micro_converter")]


def name(key):
    return (TOKENS.get(key) or LOOT.get(key) or (key.replace("_", " ").title(),))[0]


def icon(key):
    """Path to the item's icon, or None."""
    p = ICONS / f"{key}.png"
    return p if p.exists() else None


def tier_weights(tiers, ignore=()):
    """[[a, b], [c]] -> {a: 4, b: 4, c: 2}: items in the same tier are worth the same."""
    n = len(tiers)
    return {k: 2.0 ** (n - i) for i, tier in enumerate(tiers) for k in tier if k not in ignore}


def fix_tiers(tiers, catalog, default):
    """Keep a saved tier list valid: drop unknown keys and empty tiers, add new items at the end."""
    if not isinstance(tiers, list) or not tiers or not all(isinstance(t, list) for t in tiers):
        return [list(t) for t in default]
    seen, out = set(), []
    for t in tiers:
        t = [k for k in t if k in catalog and k not in seen]
        seen.update(t)
        if t:
            out.append(t)
    out += [[k] for k in catalog if k not in seen]
    return out
