"""Honey stats: how much honey this session made, next to your total.

Nova reads the honey counter at the top of the screen when it starts and after every trip to the hive."""
import time

from .core.control import CTRL

SESSION = {"start": None, "now": None, "started_at": None}


def update(game, start=False):
    """Read the honey counter. start=True begins a new session."""
    try:
        from .tasks.menus import read_honey
        value = read_honey(game)
    except Exception as ex:                       # OCR trouble should never stop the macro
        CTRL.log("couldn't read your honey:", ex)
        return None
    if not value or value <= 0:
        return None
    if start or SESSION["start"] is None:
        SESSION.update(start=value, now=value, started_at=time.time())
    elif SESSION["now"] * 0.5 <= value <= SESSION["now"] * 20:   # ignore misreads (a digit dropped or doubled)
        SESSION["now"] = value
    return value


def made():
    if SESSION["start"] is None or SESSION["now"] is None:
        return None
    return max(0, SESSION["now"] - SESSION["start"])


def short(n):
    """2768376151 -> 2.77B, 15300 -> 15.3K."""
    if n is None:
        return "?"
    for size, unit in ((1e15, "Q"), (1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= size:
            return f"{n / size:.3g}{unit}" if n / size < 100 else f"{n / size:.0f}{unit}"
    return f"{n:.0f}"


def summary():
    """'+1.23B honey (2.77B total)', or '' before the first reading."""
    if SESSION["now"] is None:
        return ""
    return f"+{short(made())} honey ({short(SESSION['now'])} total)"
