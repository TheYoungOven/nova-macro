"""Sprouts: when the game announces a sprout ("A Rare Sprout has appeared in the Clover Field!"),
go to that field and break it, if that sprout type is switched on.

The announcement text is read with OCR from the notification area at the bottom/right of the
screen, checked every few seconds while gathering."""
import re
import time

from ..core import vision as V
from ..core.control import CTRL
from ..settings import SETTINGS, stat
from . import menus
from .quests import FIELD_NAMES
from .others import loot

SPROUT_TYPES = ["Basic", "Rare", "Epic", "Legendary", "Supreme", "Moon", "Gummy", "Festive"]
SPROUT_RE = re.compile(r"(?:(" + "|".join(SPROUT_TYPES) + r")\s+)?sprout\b.{0,60}?\b(" +
                       "|".join(FIELD_NAMES) + r")", re.I | re.S)


class SproutWatch:
    def __init__(self, game):
        self.g = game
        self.last_check = 0.0
        self.seen = {}           # field -> time we handled a sprout there
        self.pending = None      # (type, field)

    def check(self, every=6):
        """Cheap periodic check; returns a reason string when a wanted sprout showed up."""
        s = SETTINGS["sprouts"]
        if not s["enabled"] or not menus.have_ocr() or time.time() - self.last_check < every:
            return None
        self.last_check = time.time()
        f = self.g.frame()
        W, H = self.g.W, self.g.H
        text = " ".join(menus.ocr(V.crop(f, *box)[0], psm=6) for box in
                        ((W // 4, int(H * 0.78), W // 2, int(H * 0.14)),        # bottom-centre banner
                         (int(W * 0.68), int(H * 0.45), int(W * 0.32), int(H * 0.45))))  # right-side feed
        m = SPROUT_RE.search(text.replace("\n", " "))
        if not m:
            return None
        kind = (m.group(1) or "Basic").title()
        field = next(fn for fn in FIELD_NAMES if fn.lower() == m.group(2).lower())
        if not s["types"].get(kind, False):
            return None
        if time.time() - self.seen.get(field, 0) < 600:
            return None
        self.pending = (kind, field)
        return f"{kind} Sprout in {field}"

    def handle(self):
        if not self.pending:
            return False
        kind, field = self.pending
        self.pending = None
        self.seen[field] = time.time()
        g = self.g
        g.reset()
        CTRL.set_status(f"Breaking the {kind} Sprout in {field}")
        g.goto_field(field)
        g.io.move(350, 100)
        g.io.click_down()
        start, gone = time.monotonic(), 0
        try:
            while time.monotonic() - start < SETTINGS["sprouts"]["max_minutes"] * 60:
                bars = g.health_bars()
                gone = 0 if bars else gone + 1
                if gone > 40 and time.monotonic() - start > 20:   # no sprout health bar for ~10 s
                    break
                CTRL.sleep(0.25)
        finally:
            g.io.click_up()
        stat("sprouts")
        loot(g, 10, 4)
        CTRL.log(f"{kind} Sprout in {field}: done")
        return True
