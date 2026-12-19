"""In-game test: read move speed from the settings menu. Saves what Nova saw to ./speed_test_out/."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2

from nova.core.control import CTRL
from nova.core.inputs import Inputs
from nova.core.screen import Screen
from nova.game import Game
from nova.tasks import menus

OUT = Path(__file__).resolve().parent / "speed_test_out"
OUT.mkdir(exist_ok=True)
CTRL.listeners.append(print)
CTRL.status_listeners.append(lambda s: print("status:", s))

shots = [0]
real_ocr = menus.ocr


def ocr_logged(img, *a, **k):
    text = real_ocr(img, *a, **k)
    shots[0] += 1
    cv2.imwrite(str(OUT / f"ocr_{shots[0]:02d}.png"), img)
    (OUT / f"ocr_{shots[0]:02d}.txt").write_text(text)
    return text


menus.ocr = ocr_logged
io = Inputs()
scr = Screen()
g = Game(io, scr)
print("game area:", g.client, "top bar offset:", g.yoff)
for i in range(10, 0, -1):
    print(f"starting in {i}... hands off the mouse and keyboard", flush=True)
    time.sleep(1)
try:
    v = menus.update_movespeed(g)
    print("RESULT move speed:", v)
finally:
    io.release_all()
    cv2.imwrite(str(OUT / "final.png"), g.frame())
