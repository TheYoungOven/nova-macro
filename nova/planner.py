"""Planter schedule generator.

Pick the planters you own and the nectars you want most; Nova builds a rotation:
- each planter slot works on one of your top nectars;
- it picks a field for that nectar, moving to the nectar's next field every cycle (fields lose
  growth if you plant in the same one over and over);
- it picks the best planter you own for that field from Natro's per-field rankings (nectar bonus x
  growth speed), never the same planter in two slots;
- harvest time is the planter's full growth time, or your "harvest every" limit if that's shorter.
"""
import json

from .settings import DATA

_D = json.loads((DATA / "planters.json").read_text())
FIELD_PLANTERS = _D["fields"]            # "PineTree": [[planter, nectar_bonus, speed_bonus, hours], ...] best first
NECTAR_FIELDS = _D["nectar_fields"]      # "Comforting": ["Dandelion", "Bamboo", "Pine Tree"]
NECTARS = list(NECTAR_FIELDS)
PLANTERS = ["PlasticPlanter", "CandyPlanter", "BlueClayPlanter", "RedClayPlanter", "TackyPlanter",
            "PesticidePlanter", "HeatTreatedPlanter", "HydroponicPlanter", "PetalPlanter",
            "PlanterOfPlenty", "PaperPlanter", "TicketPlanter"]


def pretty(planter):
    return {"PlanterOfPlenty": "Planter of Plenty", "HeatTreatedPlanter": "Heat-Treated Planter"}.get(
        planter, planter.replace("Planter", " Planter").replace("Clay", " Clay").replace("Red ", "Red").replace("Blue ", "Blue")
        .replace("BlueClay", "Blue Clay").replace("RedClay", "Red Clay")).strip()


def best_planter(field, owned, taken=()):
    rows = FIELD_PLANTERS.get(field.replace(" ", ""), [])
    for name, nectar_bonus, speed_bonus, hours in rows:
        if name in owned and name not in taken:
            return {"planter": name, "nectar_bonus": nectar_bonus, "speed_bonus": speed_bonus, "hours": hours}
    return None


def generate(owned, nectar_priority, slots=3, harvest_every=None, cycles=4):
    """Returns {"slots": [...], "timeline": [...], "notes": [...]}.
    owned: planter names; nectar_priority: nectars best-first; harvest_every: hours or None."""
    owned = [p for p in owned if p in PLANTERS]
    notes = []
    if not owned:
        return {"slots": [], "timeline": [], "notes": ["Pick at least one planter you own."]}
    nectars = [n for n in nectar_priority if n in NECTAR_FIELDS] or NECTARS
    slots = max(1, min(int(slots), 3, len(owned)))
    plan = []
    for s in range(slots):
        nectar = nectars[s % len(nectars)]
        plan.append({"slot": s + 1, "nectar": nectar, "rotation": []})
    # build each cycle's assignments
    timeline = []
    for c in range(cycles):
        taken, used_fields = set(), set()
        for slot in plan:
            fields = NECTAR_FIELDS[slot["nectar"]]
            choice = None
            for k in range(len(fields)):
                field = fields[(c + k) % len(fields)]
                if field in used_fields:
                    continue
                bp = best_planter(field, owned, taken)
                if bp:
                    choice = (field, bp)
                    break
            if not choice:
                if c == 0:
                    notes.append(f"Slot {slot['slot']}: no free planter for {slot['nectar']} fields.")
                continue
            field, bp = choice
            taken.add(bp["planter"]); used_fields.add(field)
            hours = bp["hours"] if not harvest_every else min(bp["hours"], float(harvest_every))
            entry = {"cycle": c + 1, "slot": slot["slot"], "nectar": slot["nectar"], "field": field,
                     "planter": bp["planter"], "planter_name": pretty(bp["planter"]), "hours": round(hours, 2),
                     "full_growth_hours": bp["hours"],
                     "nectar_per_hour": round(bp["nectar_bonus"] * bp["speed_bonus"], 3)}
            slot["rotation"].append(entry)
            timeline.append(entry)
    if harvest_every:
        notes.append(f"Harvesting at most every {harvest_every} h (early harvest gives less nectar and loot).")
    if len(nectars) < slots:
        notes.append("You picked fewer nectars than planter slots, so some nectars get two planters.")
    return {"slots": plan, "timeline": timeline, "notes": notes}


def to_settings(result):
    """Planter slot settings from a generated schedule (first cycle now, the rest rotate in)."""
    out = []
    for slot in result["slots"]:
        if slot["rotation"]:
            first = slot["rotation"][0]
            out.append({"enabled": True, "hotbar": 0, "planter": first["planter"], "field": first["field"],
                        "hours": first["hours"], "rotation": slot["rotation"]})
    return out


def describe(result):
    lines = []
    for slot in result["slots"]:
        lines.append(f"Slot {slot['slot']} - {slot['nectar']}:")
        for e in slot["rotation"]:
            lines.append(f"   cycle {e['cycle']}: {e['planter_name']} in {e['field']}, harvest after {e['hours']} h")
    lines += result["notes"]
    return "\n".join(lines)
