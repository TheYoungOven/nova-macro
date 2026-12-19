"""Move the real cursor in a small square (no clicks) through the Remote Desktop portal, then screenshot."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2
from nova.core.inputs import Inputs
from nova.core.screen import Screen
scr = Screen()
print("remote desktop session:", scr.remote, flush=True)
io = Inputs(); io.screen_size = scr.size
if scr.remote:
    io.pointer = scr
for x, y in ((960, 540), (1160, 540), (1160, 740), (960, 740), (1300, 300)):
    io.move(x, y); time.sleep(0.6)
f = scr.grab()
cv2.imwrite(str(Path(__file__).resolve().parent / "mouse_test.png"), f[200:400, 1200:1400])
print("done")
