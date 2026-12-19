"""In-game: reset with the real camera line-up, then save what the camera faces."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2
from nova.core.control import CTRL
from nova.core.inputs import Inputs
from nova.core.screen import Screen
from nova.game import Game
CTRL.listeners.append(print)
io = Inputs(); scr = Screen(); g = Game(io, scr)
from nova.core import vision as V
from nova.game import HIVE_COLORS
OUT = Path(__file__).resolve().parent / "align_out"; OUT.mkdir(exist_ok=True)
step = [0]
def hive_in_view():
    f = g.frame(); n = V.color_blocks(f[3 * g.H // 4:], HIVE_COLORS, 4, 22, 4); need = g.W * g.W // 3200
    step[0] += 1; cv2.imwrite(str(OUT / f"step{step[0]}.png"), f)
    print(f"step {step[0]}: hive blocks {n} (need {need}) frame {f.shape}", flush=True)
    return n >= need
g.hive_in_view = hive_in_view
for i in range(5, 0, -1):
    print(f"starting in {i}... hands off", flush=True); time.sleep(1)
g.bring_to_front()
g.reset()
time.sleep(0.8)
cv2.imwrite(str(Path(__file__).resolve().parent / "align_after.png"), g.frame())
print("RESULT hive confirmed:", getattr(g, "hive_confirmed", None))
scr.close()
