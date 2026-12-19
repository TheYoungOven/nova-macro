"""Presets (quick-swap configs) and saving/loading your config as a file.

A preset holds everything except things that belong to this computer/session (move speed,
hive slot, Sober app id, Discord client id), so switching presets never breaks those."""
import copy
import json
from pathlib import Path

from .settings import SETTINGS, CONFIG_DIR, DEFAULTS, _merge

PRESETS = CONFIG_DIR / "presets"
KEEP = {"general": ["movespeed", "hive_slot", "sober_app_id", "auto_movespeed"], "discord": ["client_id"]}
FORMAT = "nova-macro-config"


def _portable():
    data = copy.deepcopy(SETTINGS.data)
    for section, keys in KEEP.items():
        for k in keys:
            data.get(section, {}).pop(k, None)
    return data


def _apply(data):
    kept = {s: {k: SETTINGS.data[s][k] for k in keys if k in SETTINGS.data.get(s, {})} for s, keys in KEEP.items()}
    SETTINGS.data = _merge(DEFAULTS, data)
    for s, vals in kept.items():
        SETTINGS.data[s].update(vals)
    SETTINGS.save()


def names():
    return sorted(p.stem for p in PRESETS.glob("*.json")) if PRESETS.exists() else []


def _safe(name):
    name = "".join(c for c in name.strip() if c.isalnum() or c in " -_").strip()
    if not name:
        raise ValueError("give the preset a name")
    return name


def save_preset(name):
    PRESETS.mkdir(parents=True, exist_ok=True)
    name = _safe(name)
    (PRESETS / f"{name}.json").write_text(json.dumps({"format": FORMAT, "settings": _portable()}, indent=2))
    SETTINGS.data["active_preset"] = name; SETTINGS.save()
    return name


def load_preset(name):
    _apply(_read(PRESETS / f"{_safe(name)}.json"))
    SETTINGS.data["active_preset"] = name; SETTINGS.save()


def delete_preset(name):
    (PRESETS / f"{_safe(name)}.json").unlink(missing_ok=True)


def export_file(path):
    Path(path).write_text(json.dumps({"format": FORMAT, "settings": _portable()}, indent=2))


def import_file(path):
    _apply(_read(Path(path)))


def _read(path):
    data = json.loads(Path(path).read_text())
    if isinstance(data, dict) and data.get("format") == FORMAT:
        return data["settings"]
    if isinstance(data, dict) and "general" in data:      # a plain settings.json works too
        return data
    raise ValueError(f"{Path(path).name} isn't a Nova config file")
