"""In-game: one gather trip in your first field, capped at 2 minutes. Ctrl-C in this terminal stops it."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nova.core.control import CTRL
from nova.core.inputs import Inputs
from nova.core.screen import Screen
from nova.game import Game
from nova.settings import SETTINGS
from nova.tasks.gather import Gatherer
CTRL.listeners.append(lambda s: print(s, flush=True))
CTRL.status_listeners.append(lambda s: print("status:", s, flush=True)) if hasattr(CTRL, "status_listeners") else None
field = next(f for f in SETTINGS["gather"]["fields"] if f.get("enabled"))
field["gathertime"] = 1     # only for this test, not saved
print("field:", field["name"], "pattern:", field["pattern"], "move speed:", SETTINGS["general"]["movespeed"], flush=True)
io = Inputs(); scr = Screen(); g = Game(io, scr)
_bag, _last = g.bag_percent, [0.0]
def bag_logged(f=None):
    v = _bag(f)
    if time.time() - _last[0] > 10:
        _last[0] = time.time(); print(f"  bag: {v if v is None else round(v, 1)}%", flush=True)
    return v
g.bag_percent = bag_logged
for i in range(5, 0, -1):
    print(f"starting in {i}... hands off", flush=True); time.sleep(1)
try:
    g.bring_to_front()
    Gatherer(g, lambda: None).gather_once()
    print("RESULT trip finished", flush=True)
finally:
    io.release_all(); scr.close()
