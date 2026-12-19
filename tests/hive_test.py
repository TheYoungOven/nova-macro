"""In-game: reset, then look around in 90° steps and measure the hive colours. Saves views to ./hive_test_out/."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2, numpy as np
from nova.core.control import CTRL
from nova.core.inputs import Inputs
from nova.core.screen import Screen
from nova.core import vision as V
from nova.game import Game, HIVE_COLORS, ROT_RIGHT, ROT_DOWN, ROT_UP
OUT = Path(__file__).resolve().parent / "hive_test_out"; OUT.mkdir(exist_ok=True)
CTRL.listeners.append(print)
io = Inputs(); scr = Screen(); g = Game(io, scr)
for i in range(5, 0, -1):
    print(f"starting in {i}... hands off", flush=True); time.sleep(1)
g.reset(align=False)
need = g.W * g.W // 3200
for tilt in (False, True):
    if tilt:
        io.tap(ROT_DOWN)
    for step in range(4):
        time.sleep(0.6)
        f = g.frame()
        low = f[3 * g.H // 4:]
        total = V.color_blocks(low, HIVE_COLORS, 4, 22, 4)
        each = {hex(c): V.color_blocks(low, [c], 4, 22, 4) for c in HIVE_COLORS}
        loose = V.color_blocks(low, HIVE_COLORS, 12, 22, 4)
        name = f"{'down' if tilt else 'level'}_{step * 90}"
        cv2.imwrite(str(OUT / f"{name}.png"), f)
        print(f"{name}: blocks={total} (need {need}) loose(tol12)={loose} best={max(each.values())}", flush=True)
        g.rotate(ROT_RIGHT, 2)
io.tap(ROT_UP)
print("done")
