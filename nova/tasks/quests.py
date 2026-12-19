"""Quests for every quest giver, with a small planner that works around blockers.

How it works:
1. read the quest log with OCR, split it into quests per giver, and each quest into objectives
   ("Collect 25,000 Pollen from the Rose Field  12,345/25,000");
2. turn each unfinished objective into an action with the rules in data/quest_rules.json
   (gather in a field, a bug run, Memory Match, donate to the Wind Shrine, talk to someone...);
3. if a rule needs something you don't have yet (an item or an unlock), it first works on the
   thing that gets it - for example doing another giver's quests - then comes back;
4. when every objective of a quest is done, walk to the giver and hand it in.
Objectives Nova can't understand are logged and that giver is skipped until the quest changes."""
import json
import re
import time

from ..core import vision as V
from ..core.control import CTRL
from ..settings import SETTINGS, STATE, DATA, BUGS, COLLECTIBLES, CONFIG_DIR, last, mark, stat
from . import menus, routes

GIVERS = {  # key: (name in the quest log, Natro route or None = needs a taught route)
    "black": ("Black Bear", "gtq-black"),
    "brown": ("Brown Bear", "gtq-brown"),
    "polar": ("Polar Bear", "gtq-polar"),
    "panda": ("Panda Bear", None),
    "science": ("Science Bear", None),
    "mother": ("Mother Bear", None),
    "spirit": ("Spirit Bear", None),
    "dapper": ("Dapper Bear", None),
    "gummy": ("Gummy Bear", None),
    "bucko": ("Bucko Bee", "gtq-bucko"),
    "riley": ("Riley Bee", "gtq-riley"),
    "honey": ("Honey Bee", "gtq-honey"),
    "onett": ("Onett", None),
    "stickbug": ("Stick Bug", None),
    "beebear": ("Bee Bear", None),
}
COLOR_WORDS = ("white", "blue", "red")
FIELD_NAMES = ["Sunflower", "Dandelion", "Mushroom", "Blue Flower", "Clover", "Strawberry", "Spider", "Bamboo",
               "Pineapple", "Stump", "Cactus", "Pumpkin", "Pine Tree", "Rose", "Mountain Top", "Pepper", "Coconut"]
PROGRESS_RE = re.compile(r"(\d[\d,.]*\s*[kKmMbB]?)\s*/\s*(\d[\d,.]*\s*[kKmMbB]?)")
VERBS = re.compile(r"^\s*(collect|gather|defeat|kill|destroy|use|donate|feed|complete|catch|chase|pop|"
                   r"talk|visit|hatch|craft|claim|find|get|earn|make|convert|plant|harvest|play|win|bring|give)\b", re.I)


def load_rules():
    rules = json.loads((DATA / "quest_rules.json").read_text())
    user = CONFIG_DIR / "quest_rules.json"            # your own extra rules, checked first
    if user.exists():
        try:
            rules = json.loads(user.read_text()) + rules
        except ValueError:
            CTRL.log("your quest_rules.json isn't valid JSON - ignoring it")
    return rules

# ------------------------------------------------------------------ reading the quest log
def read_quest_log(game, max_scrolls=30):
    """Returns {giver_key: [objective dicts]} for every giver found in the log."""
    if not menus.open_menu(game, "questlog"):
        return {}
    x, y0 = 0, game.yoff + 150
    w, h = 310, max(400, game.H - y0 - 100)
    lines, prev = [], None
    try:
        game.io.scroll(50, 30, game.yoff + 200, gap=0.02)
        CTRL.sleep(0.4)
        for _ in range(max_scrolls):
            area = V.crop(game.frame(), x, y0, w, h)[0]
            if prev is not None and area.shape == prev.shape and (abs(area.astype(int) - prev).mean() < 1.0):
                break                                   # didn't move: end of the log
            prev = area.astype(int)
            for line in menus.ocr(area, psm=6).splitlines():
                line = line.strip()
                if line and (not lines or line not in lines[-12:]):
                    lines.append(line)
            game.io.scroll(-3, 30, game.yoff + 200)
            CTRL.sleep(0.5)
    finally:
        menus.close_menus(game)
    return parse_log(lines)


def parse_log(lines):
    quests, giver, current = {}, None, None
    for raw in lines:
        line = raw.strip()
        found = next((k for k, (name, _) in GIVERS.items() if name.lower() in line.lower()), None)
        if found and not VERBS.match(line):
            giver = found
            quests.setdefault(giver, [])
            current = None
            continue
        if giver is None:
            continue
        if re.fullmatch(r"\(?(complete|completed|done)\)?[.!]?", line, re.I):
            if current is not None:
                current["done"] = True
            continue
        if VERBS.match(line):
            current = parse_objective(line)
            quests[giver].append(current)
        elif current is not None:
            m = PROGRESS_RE.search(line)
            if m and current["have"] is None:
                current["have"], current["need"] = _num(m.group(1)), _num(m.group(2))
            elif re.search(r"\bcomplete\b|\bdone\b|✓", line, re.I):
                current["done"] = True
            elif not m:
                current["text"] += " " + line              # objective wrapped onto the next line
                current.update({k: v for k, v in parse_objective(current["text"]).items()
                                if k not in ("have", "need", "done") and v})
    for objs in quests.values():
        for o in objs:
            if o["have"] is not None and o["need"]:
                o["done"] = o["done"] or o["have"] >= o["need"]
    return quests


def _num(s):
    return menus.parse_number(s.replace(" ", ""))


def parse_objective(text):
    m = PROGRESS_RE.search(text)
    field = next((f for f in FIELD_NAMES if f.lower() in text.lower()), None)
    color = next((c for c in COLOR_WORDS if re.search(rf"\b{c}\b", text, re.I)), None)
    amount = re.search(r"\b(\d[\d,]*)\b", text)
    return {"text": text, "field": field, "color": color,
            "amount": int(amount.group(1).replace(",", "")) if amount else None,
            "have": _num(m.group(1)) if m else None, "need": _num(m.group(2)) if m else None,
            "done": bool(re.search(r"\(complete\)|\bcompleted?\b\s*$", text, re.I))}

# ------------------------------------------------------------------ planning
def match_rule(obj, rules):
    for r in rules:
        m = re.search(r["match"], obj["text"], re.I)
        if m:
            return r, m
    return None, None


def has(req):
    """Requirements are things like {"have": "Translator"}; Nova remembers unlocks in its state,
    and you can tick the ones you already have in the Quests tab."""
    return bool(STATE.data.setdefault("unlocks", {}).get(req["have"]))


def plan(obj, rules, depth=0):
    """Return the action to work on for this objective (following requirements), or None."""
    rule, m = match_rule(obj, rules)
    if rule is None:
        return None
    for req in rule.get("requires", []):
        if not has(req):
            how = dict(req["how"])
            how["_for"] = req["have"]
            return how if depth < 3 else None
    action = dict(rule["action"])
    for k, v in action.items():                       # fill {1}, {field}, {color} placeholders
        if isinstance(v, str):
            v = v.replace("{field}", obj["field"] or "").replace("{color}", obj["color"] or "")
            for i, g in enumerate(m.groups() or (), 1):
                v = v.replace("{%d}" % i, g or "")
            action[k] = v
    action["_obj"] = obj["text"]
    return action

def giver_key(name):
    name = (name or "").strip().lower()
    if name in GIVERS:
        return name
    return next((k for k, (n, _) in GIVERS.items() if n.lower() == name), None)


def set_unlock(name, value):
    STATE.data.setdefault("unlocks", {})[name] = bool(value)
    STATE.data["quest_blocked"] = {}          # something changed: retry stuck quests
    STATE.save()

# ------------------------------------------------------------------ doing things
class QuestRunner:
    def __init__(self, game, gatherer, run_task):
        """run_task(name, *args): lets quests reuse the other tasks (bug runs, memory match...)."""
        self.g, self.gatherer, self.run_task = game, gatherer, run_task
        self.rules = load_rules()
        self.log = {}
        self.blocked = STATE.data.setdefault("quest_blocked", {})
        self.current = None       # repeatable action (gathering for a quest) between quest-log reads

    def continue_current(self):
        if not self.current or not SETTINGS["quests"]["enabled"]:
            return False
        action, key = self.current
        CTRL.set_status(f"Quest ({GIVERS[key][0]}): {action.get('_obj', '')[:60]}")
        return bool(self.do(action, key))

    def enabled(self):
        q = SETTINGS["quests"]
        return [k for k in q["order"] if q["givers"].get(k)]

    def due(self):
        return SETTINGS["quests"]["enabled"] and self.enabled() and time.time() - last("quest_check") > 60 * SETTINGS["quests"]["check_minutes"]

    def step(self):
        """Read the log and do one unit of quest work. Returns True if it did something."""
        mark("quest_check")
        self.current = None
        self.blocked = STATE.data.setdefault("quest_blocked", {})
        CTRL.set_status("Reading the quest log")
        self.log = read_quest_log(self.g)
        STATE.data["quest_log"] = {k: [o["text"] + (" ✓" if o["done"] else "") for o in v] for k, v in self.log.items()}
        STATE.save()
        for key in self.enabled():
            objs = self.log.get(key)
            name = GIVERS[key][0]
            if objs is None:
                # no quest from this giver in the log: go talk to them to get one
                if self.turn_in(key):
                    return True
                continue
            if objs and all(o["done"] for o in objs):
                if self.turn_in(key):
                    stat("quests")
                    self.blocked.pop(key, None)
                    self.grant_pending(key)
                    return True
                continue
            sig = "|".join(o["text"] for o in objs)
            if self.blocked.get(key) == sig:
                continue
            for o in objs:
                if o["done"]:
                    continue
                action = plan(o, self.rules)
                if action is None:
                    CTRL.log(f"{name}: don't know how to do \"{o['text']}\" - skipping this quest for now "
                             "(you can add a rule for it in quest_rules.json)")
                    self.blocked[key] = sig
                    STATE.save()
                    break
                CTRL.set_status(f"Quest ({name}): {o['text'][:60]}")
                self.current = (action, key) if action["do"] in ("gather", "bug") else None
                result = self.do(action, key)
                if result:
                    return True
                if result is None:            # detour started (another giver first): not stuck
                    break
                self.blocked[key] = sig
                STATE.save()
                break
        return False

    def do(self, a, giver):
        kind = a["do"]
        g = self.g
        if kind == "gather":
            color = a.get("color")
            if not color:                       # "Red Boost Tokens", "Goo from White Flowers" -> that colour's field
                m = re.search(r"\b(red|blue|white)\b", a.get("_obj", ""), re.I)
                color = m.group(1) if m else "white"
            field = a.get("field") or SETTINGS["quests"]["color_fields"].get(color.lower(), "Pine Tree")
            if field not in FIELD_NAMES:
                field = SETTINGS["quests"]["color_fields"]["white"]
            self.gatherer.gather_once(override=field)
            return True
        if kind == "bug":
            key = a["bug"]
            if key in BUGS:
                self.run_task("bug", key); return True
            return False
        if kind == "collect":
            if a["what"] in COLLECTIBLES:
                self.run_task("collect", a["what"]); return True
            return False
        if kind in ("memory_match", "commando", "mondo", "booster", "vicious", "ant"):
            self.run_task(kind, a.get("what")); return True
        if kind == "shrine":
            return donate_shrine(g, a["item"], int(a.get("amount") or 1))
        if kind == "talk":
            who = giver_key(a["who"])
            return self.turn_in(who) if who else False
        if kind == "quests":                    # work on another giver's quests until we get the unlock
            other = a["who"]
            CTRL.log(f"to get {a.get('_for', 'that')} first: doing {GIVERS[other][0]} quests")
            STATE.data.setdefault("quest_pending", {})[a.get("_for", "?")] = other
            SETTINGS["quests"]["givers"][other] = True
            if other not in SETTINGS["quests"]["order"]:
                SETTINGS["quests"]["order"].insert(0, other)
            SETTINGS.save()
            return True if (other not in self.log and self.turn_in(other)) else None
        if kind == "boss":                      # King Beetle, Tunnel Bear, Stump Snail, Coconut Crab
            from . import bosses
            name = re.sub(r"\s+", "", (a.get("_obj") or "").lower())
            key = next((k for k in bosses.BOSSES if k in name), None)
            return bosses.fight(g, key) if key else False
        if kind == "route":                     # a taught place: walk there and press E (red/blue portal...)
            name = a["route"].lower()
            if not routes.exists(name):
                CTRL.log(f"quest skipped: teach Nova the way to the {routes.label(name)} first (Quests page)")
                return False
            g.reset(); routes.play(g, name); CTRL.sleep(0.3); g.press_e(); CTRL.sleep(2)
            return True
        if kind == "badge":                     # earn it where it's earned, then claim it at the Badge Bearer's Guild
            return self.earn_badge(a.get("_obj", ""))
        if kind in ("jelly", "feed", "level"):  # Royal Jelly / feeding / levelling on the bee you picked
            from . import bees
            return bees.quest_action(g, a)
        if kind == "manual":                    # something Nova can't do: say what, skip this quest for now
            CTRL.log(f"quest skipped: \"{a.get('_obj', '?')}\" - {a.get('why', 'needs you')}")
            return False
        if kind == "unlock":                    # an objective that grants an unlock when done
            set_unlock(a["have"], True)
            return False
        CTRL.log(f"unknown quest action {kind}")
        return False

    def earn_badge(self, obj):
        low = obj.lower()
        field = next((f for f in sorted(FIELD_NAMES, key=len, reverse=True) if f.lower() in low), None)
        bug = next((k for k, v in BUGS.items() if v[3].lower().rstrip("s") in low), None)
        did = False
        if field:
            CTRL.log(f"badge quest: gathering in {field} to earn it")
            self.gatherer.gather_once(override=field); did = True
        elif bug:
            self.run_task("bug", bug); did = True
        if routes.exists("badge_guild"):
            CTRL.set_status("Claiming badges at the Badge Bearer's Guild")
            self.g.reset(); routes.play(self.g, "badge_guild"); CTRL.sleep(0.3); self.g.press_e(); CTRL.sleep(2)
            menus.close_menus(self.g)
        elif did:
            CTRL.log("teach Nova the way to the Badge Bearer's Guild (Quests page) so it can claim badges")
        else:
            CTRL.log(f"quest skipped: not sure how to earn \"{obj}\"")
        return did

    def grant_pending(self, key):
        pend = STATE.data.setdefault("quest_pending", {})
        for item, who in list(pend.items()):
            if who == key:
                CTRL.log(f"finished a {GIVERS[key][0]} quest - assuming you now have {item} "
                         "(untick it in the Quests tab if not)")
                set_unlock(item, True)
                pend.pop(item)

    def turn_in(self, key):
        name, path = GIVERS[key]
        for attempt in range(2):
            self.g.reset()
            CTRL.set_status(f"Going to {name}")
            if path:
                prefix, place = path.split("-", 1)
                self.g.run_path(prefix, place)
            elif routes.exists(f"giver_{key}"):
                routes.play(self.g, f"giver_{key}")
            else:
                CTRL.log(f"no route to {name} yet - teach one in the Quests tab (Teach route)")
                self.blocked[key] = "no route"
                return False
            CTRL.sleep(0.5)
            if self.g.e_button():
                self.g.press_e(); CTRL.sleep(2)
                click_through_dialog(self.g)
                return True
        return False


def click_through_dialog(game, limit=500):
    """Click the speech bubble until the NPC stops talking (Natro's dialog loop)."""
    for _ in range(limit):
        area, (ax, ay) = V.crop(game.frame(), game.W // 2 - 50, 2 * game.H // 3, 100, game.H // 3)
        hit = V.find(area, "dialog", 10)
        if not hit:
            break
        game.io.click(game.W // 2, ay + hit[1] - 15)
        CTRL.sleep(0.15)
    game.io.move(350, game.yoff + 100)


def donate_shrine(game, item, amount):
    """Wind Shrine donation (Natro's nm_shrine), picking the item by reading its name."""
    game.reset()
    CTRL.set_status(f"Donating {amount} {item} to the Wind Shrine")
    game.run_path("gtc", "WindShrine")
    if not game.e_button():
        return False
    game.press_e(); CTRL.sleep(2)
    W, H = game.W, game.H
    game.io.click(W // 2, int(0.74 * H) - 5); CTRL.sleep(0.3)
    cx, cy = int(0.515 * W), int(0.535 * H)
    stem = re.sub(r"(ies|es|s)$", lambda m: "y" if m.group(1) == "ies" else "", item.strip().lower())
    for _ in range(60):
        text = menus.ocr(V.crop(game.frame(), cx - 250, cy - 100, 500, 300)[0])
        if stem and stem in text.lower():
            for _ in range(max(0, amount - 1)):
                game.io.click(cx + 157, cy + 40); CTRL.sleep(0.035)
            CTRL.sleep(0.3)
            game.io.click(cx - 72, cy + 116); CTRL.sleep(2)
            click_through_dialog(game)
            mark("collect_WindShrine")
            return True
        game.io.click(cx + 157, cy - 45); CTRL.sleep(0.25)       # next item
    CTRL.log(f"couldn't find {item} in the Wind Shrine list")
    click_through_dialog(game)
    return False
