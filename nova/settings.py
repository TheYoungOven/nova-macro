"""Nova settings (what the user chose) and state (timers Nova remembers), stored as JSON in ~/.config/nova-macro."""
import copy
import json
import os
import threading
from pathlib import Path

CONFIG_DIR = (Path(os.environ.get("APPDATA", Path.home())) if os.name == "nt"
              else Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))) / "nova-macro"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
STATE_FILE = CONFIG_DIR / "state.json"
DATA = Path(__file__).resolve().parent / "data"

FIELD_DEFAULTS = json.loads((DATA / "field_defaults.json").read_text())
FIELDS = list(FIELD_DEFAULTS)
PATTERNS = ["Nova AI (tokens)"] + sorted(p.stem for p in (DATA / "natro" / "patterns").glob("*.ahk"))

COLLECTIBLES = {  # name: (natro gtc path, cooldown seconds, label)
    "clock": ("clock", 3600, "Wealth Clock"),
    "honeydis": ("honeydis", 3600, "Honey Dispenser"),
    "treatdis": ("treatdis", 3600, "Treat Dispenser"),
    "blueberrydis": ("blueberrydis", 14400, "Blueberry Dispenser"),
    "strawberrydis": ("strawberrydis", 14400, "Strawberry Dispenser"),
    "coconutdis": ("coconutdis", 14400, "Coconut Dispenser"),
    "gluedis": ("gluedis", 79200, "Glue Dispenser"),
    "royaljellydis": ("royaljellydis", 79200, "Royal Jelly Dispenser (cannon)"),
    "antpass": ("antpass", 7200, "Ant Pass Dispenser"),
    "robopass": ("robopass", 79200, "Robo Pass Dispenser"),
    "honeystorm": ("honeystorm", 14400, "Honeystorm"),
    "stickerprinter": ("stickerPrinter", 3600, "Sticker Printer"),
    "WindShrine": ("WindShrine", 3600, "Wind Shrine"),
    "stockings": ("stockings", 3600, "Stockings (Beesmas)"),
    "wreath": ("wreath", 1800, "Honey Wreath (Beesmas)"),
    "feast": ("feast", 5400, "Beesmas Feast"),
    "gingerbread": ("gingerbread", 7200, "Gingerbread House (Beesmas)"),
    "snowmachine": ("snowmachine", 7200, "Snow Machine (Beesmas)"),
    "candles": ("candles", 14400, "Candles (Beesmas)"),
    "samovar": ("samovar", 21600, "Samovar (Beesmas)"),
    "lidart": ("lidart", 28800, "Lid Art (Beesmas)"),
    "gummybeacon": ("gummybeacon", 28800, "Gummy Beacon (cannon)"),
}

# Beesmas (Christmas event) collectibles only show up when the Beesmas switch in Settings is on.
BEESMAS = {k for k, v in COLLECTIBLES.items() if "(Beesmas)" in v[2] or k == "feast"}

BUGS = {  # name: (fields it spawns in, respawn seconds, min bees, label)
    "ladybugs": (["Strawberry", "Mushroom", "Clover"], 330, 0, "Ladybugs"),
    "rhinobeetles": (["Blue Flower", "Clover", "Bamboo", "Pineapple"], 330, 0, "Rhino Beetles"),
    "spider": (["Spider"], 1830, 5, "Spider"),
    "mantis": (["Pineapple", "Pine Tree"], 1230, 10, "Mantis"),
    "scorpions": (["Rose"], 1230, 10, "Scorpions"),
    "werewolf": (["Pumpkin"], 3630, 15, "Werewolf"),
}

DEFAULTS = {
    "general": {
        "move_method": "cannon",        # walk | cannon
        "movespeed": 28.0,               # measured automatically, can be overridden
        "auto_movespeed": True,
        "movespeed_method": "settings",  # settings = read it from the in-game settings menu; hive = time a walk
        "movespeed_recheck_minutes": 60,
        "hive_bees": 50,
        "hive_slot": 6,                  # updated automatically when Nova claims a hive
        "hive_auto": True,               # find the hive slot by itself (claim / look for your hive)
        "load_wait_seconds": 30,
        "sober_app_id": "org.vinegarhq.Sober",
        "auto_fullscreen": False,
        "gifted_vicious": False,         # Gifted Vicious Bee hive bonus: -15% monster respawn time
        "beesmas": False,                # show and collect the Beesmas event items
        "place_id": 1537690962,
        "private_server": "",            # optional private server link to (re)join
        "reconnect": True,
        "key_delay_ms": 20,
    },
    "gather": {
        "enabled": True,
        "sprinkler": "Supreme",          # None, Basic, Silver, Golden, Diamond, Supreme
        "fields": [
            dict(name="Pine Tree", enabled=True, **FIELD_DEFAULTS["Pine Tree"]),
            dict(name="Pineapple", enabled=False, **FIELD_DEFAULTS["Pineapple"]),
            dict(name="Sunflower", enabled=False, **FIELD_DEFAULTS["Sunflower"]),
        ],
    },
    "collect": {k: False for k in COLLECTIBLES} | {"clock": True, "ant_challenge": False},
    "bugs": {"enabled": False, "loot": True, "gather_seconds": 0, "minutes": {k: 0 for k in BUGS},
             "fields": {k: list(v[0]) for k, v in BUGS.items()}} | {k: False for k in BUGS},
    "planters": {
        "enabled": False,
        "slots": [
            {"enabled": False, "hotbar": 3, "planter": "", "field": "Sunflower", "hours": 4.0},
            {"enabled": False, "hotbar": 4, "planter": "", "field": "Dandelion", "hours": 4.0},
            {"enabled": False, "hotbar": 5, "planter": "", "field": "Blue Flower", "hours": 4.0},
        ],
        "owned": ["PlasticPlanter", "CandyPlanter", "BlueClayPlanter", "RedClayPlanter"],
        "nectar_priority": ["Motivating", "Satisfying", "Comforting", "Refreshing", "Invigorating"],
        "harvest_every": 0,              # 0 = full growth
    },
    "boost": {"blue": False, "red": False, "mountain": False,
              "chase": False,             # gather in the field a booster boosted, while the boost lasts
              "chase_fields": []},        # only these (empty = any boosted field)
    "commando": {"enabled": False, "minutes": 30, "max_fight_minutes": 10},
    "mondo": {"enabled": False, "action": "Kill", "buff_seconds": 120, "loot": True},
    "memory_match": {"normal": False, "mega": False, "night": False, "extreme": False, "winter": False,
                     "tiers": [], "ignore": []},
    "loot": {"tiers": [], "ignore": []},
    "bees": {"jelly_xy": None, "feed_xy": None, "jelly_locked": "", "level_method": "play", "treats_per_visit": 50,
             "jelly_stop": {"mythic": True, "legendary": False, "event": True, "gifted": True}},
    "quests": {
        "enabled": False,
        "check_minutes": 5,
        "givers": {"polar": True, "black": False, "brown": False, "bucko": False, "riley": False, "honey": False},
        "order": ["polar", "black", "brown", "bucko", "riley", "honey", "panda", "science", "mother", "spirit",
                  "dapper", "gummy", "onett", "stickbug", "beebear"],
        "color_fields": {"white": "Pineapple", "blue": "Pine Tree", "red": "Rose"},
    },
    "sprouts": {
        "enabled": False, "max_minutes": 10,
        "types": {"Basic": False, "Rare": True, "Epic": True, "Legendary": True, "Supreme": True,
                  "Moon": True, "Gummy": True, "Festive": True},
    },
    "crafting": {"enabled": False, "goals": [], "blender": True, "session_only": False},
    "vicious": {
        "enabled": False,
        "server_hop": False,             # hop servers hunting night instead of waiting in one server
        "fields": ["Pepper", "Mountain Top", "Rose", "Cactus", "Spider", "Clover"],
        "after_kill_wait": 5,
    },
    "ai": {
        "token_pickup": True,
        "smart_nav": True,
        "token_tiers": [],               # filled from items.DEFAULT_TOKEN_TIERS
        "token_ignore": [],
    },
    "discord": {
        "enabled": True,
        "client_id": "",
        "show_honey_stats": True,
        "stats": {"honey_session": True, "honey_total": True, "honey_trips": False, "bugs": False, "vicious": True,
                  "quests": False, "ant_challenges": False, "runtime": True},
    },
    "hotkeys": {"start": "F1", "pause": "F2", "stop": "F3"},
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Store:
    def __init__(self, path, defaults):
        self.path, self.defaults = path, defaults
        self.lock = threading.RLock()
        self.data = self.load()

    def load(self):
        try:
            return _merge(self.defaults, json.loads(self.path.read_text()))
        except (OSError, ValueError):
            return copy.deepcopy(self.defaults)

    def save(self):
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2))
            tmp.replace(self.path)

    def __getitem__(self, k):
        return self.data[k]


SETTINGS = Store(SETTINGS_FILE, DEFAULTS)


def _migrate():
    """Bring older settings files up to date."""
    from . import items
    d = SETTINGS.data
    ai = d["ai"]
    ai.pop("token_priority", None)
    ai["token_tiers"] = items.fix_tiers(ai.get("token_tiers"), items.TOKENS, items.DEFAULT_TOKEN_TIERS)
    ai["token_ignore"] = [k for k in ai.get("token_ignore", []) if k in items.TOKENS]
    d["loot"]["tiers"] = items.fix_tiers(d["loot"].get("tiers"), items.LOOT, items.DEFAULT_LOOT_TIERS)
    mm_default = [list(items.EGGS[:2])] + [t for t in items.DEFAULT_LOOT_TIERS if not set(t) & set(items.EGGS[:2])]
    d["memory_match"]["tiers"] = items.fix_tiers(d["memory_match"].get("tiers"), items.LOOT, mm_default)
    if d.get("version", 0) < 4:            # 0.4: the cannon is the default way to travel (it's much faster)
        d["general"]["move_method"] = "cannon"
        d["version"] = 4


_migrate()
STATE = Store(STATE_FILE, {"timers": {}, "stats": {"honey_trips": 0, "bugs": 0, "vicious": 0, "servers": 0,
                                                    "quests": 0, "bosses": 0, "sprouts": 0}})


def last(name):
    return STATE["timers"].get(name, 0)


def mark(name, when=None):
    import time
    STATE["timers"][name] = time.time() if when is None else when
    STATE.save()


def stat(name, n=1):
    STATE["stats"][name] = STATE["stats"].get(name, 0) + n
    STATE.save()


def respawn_seconds(bug):
    """A monster's respawn time, with the Gifted Vicious Bee's -15% when you have one."""
    t = BUGS[bug][1]
    return t * 0.85 if SETTINGS["general"].get("gifted_vicious") else t


def bug_interval(bug):
    """How often to hunt this monster: your own number of minutes, or its respawn time (never sooner than that)."""
    own = (SETTINGS["bugs"].get("minutes") or {}).get(bug) or 0
    return max(respawn_seconds(bug), own * 60)
