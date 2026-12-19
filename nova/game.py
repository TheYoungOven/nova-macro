"""Nova game engine: everything that touches Bee Swarm Simulator directly.

Much of the logic here is ported from Natro Macro (GPL-3.0): walking in tiles, resetting and
lining the camera up with the hive, claiming a hive, the backpack meter, converting, the cannon,
night detection, chat-based Vicious Bee detection and monster health bars."""
import json
import random
import subprocess

from .core.platform import IS_WINDOWS, GAME_APP
if IS_WINDOWS:
    from .core import win
import time
import urllib.request
from pathlib import Path

import numpy as np

from .ahk import Interpreter, parse_send, MATH
from .core import vision as V
from .core.control import CTRL
from .settings import SETTINGS, STATE, DATA, mark, stat

FWD, LEFT, BACK, RIGHT = "w", "a", "s", "d"
ROT_LEFT, ROT_RIGHT, ROT_UP, ROT_DOWN = ",", ".", "pageup", "pagedown"   # one rotate press = 45°
ZOOM_IN, ZOOM_OUT = "i", "o"
STUDS_PER_TILE = 4
HIVE_SPACING_TILES = 9.2

HIVE_COLORS = [0xd28f0c, 0xc08200, 0x916507, 0x845c00, 0xb97e03, 0xaa7400, 0xffb325, 0x694a00, 0xe39d1f, 0xa28645]
NIGHT_CONFIRM = [0x17481F, 0x56646B]       # Natro confirm_night (grass, snow)
NIGHT_QUICK = [0x17481F, 0x11471D]         # Natro background night check
DAY_IMAGES = ["day_ground", "day_dande", "day_stump", "day_pa", "day_clovb", "day_beesmas", "day_ant"]
HEALTH_GREEN, HEALTH_RED = 0x1fe744, 0x6b131a
# backpack meter: green channel of the pixel at (W/2+62, 6) falls as the bag fills (from Natro's table)
BAG_X0, BAG_LEN = 59, 221        # bag meter: starts 59 px right of centre, 221 px long
FIELD_PATH_NAME = lambda field: field.replace(" ", "").lower()   # "Pine Tree" -> "pinetree"


def find_client(f):
    """Find the game area: skip a light, flat title bar at the top and a flat dark dock at the bottom."""
    H, W = f.shape[:2]
    rows = f.astype(np.int16)
    top = 0
    while top < 80 and rows[top].std() < 25 and rows[top].mean() > 150:
        top += 1
    if top < 20:              # too thin to be a title bar: it's the game itself
        top = 0
    bottom = H
    dock = np.median(rows[H - 1], axis=0)
    if dock.max() < 60:
        while bottom > H - 100 and np.array_equal(np.median(rows[bottom - 1], axis=0), dock):
            bottom -= 1
        if H - bottom < 24:   # not a dock, just dark game pixels
            bottom = H
    return 0, top, W, bottom - top


class Lost(Exception):
    """Raised when Nova notices it isn't where it should be (smart navigation)."""


def meter_like(px):
    """A bag-meter pixel: filled (strongly green..red) or empty (the meter's mid grey)."""
    px = px.astype(int)
    return px.max() - px.min() > 60 or (90 <= px.mean() <= 135 and px.max() - px.min() < 25)


class Game:
    def __init__(self, inputs, screen):
        self.io, self.scr = inputs, screen
        self.io.screen_size = screen.size
        if getattr(screen, "remote", False):
            self.io.pointer = screen          # move the real cursor through the Remote Desktop portal
        self.io.key_delay = SETTINGS["general"]["key_delay_ms"] / 1000
        self.hive_confirmed = False
        self.chat_opened = 0.0
        self.bag_history = []

    # ------------------------------------------------------------------ basics
    @property
    def W(self):
        return self.client[2]

    @property
    def H(self):
        return self.client[3]

    _client = None

    @property
    def client(self):
        """(x, y, w, h) of the game inside the captured screen. Fullscreen Sober = the whole screen;
        a maximised window loses GNOME's title bar on top and the dock at the bottom."""
        if self._client is None and IS_WINDOWS:     # Windows captures just the Roblox game area
            self.scr.grab()
            self._client = (0, 0, *self.scr.size)
            self.io.origin = (0, 0)
        if self._client is None:
            self._client = find_client(self.scr.grab())
            self.io.origin = self._client[:2]
            if self._client != getattr(self, "_client_logged", None) and (self._client[1] or self._client[3] != self.scr.size[1]):
                self._client_logged = self._client
                CTRL.log(f"Sober is in a window: game area is {self._client[2]}x{self._client[3]} "
                         f"at y={self._client[1]}")
        return self._client

    def game_visible(self, f=None):
        """Bee Swarm is on screen (its Pollen bar shows at the top) - nothing else is in front."""
        f = self.frame() if f is None else f
        x0 = self.W // 2 - 40
        area = V.crop(f, x0, 0, 140, 130)[0]
        for hx, hy in V.search(area, "toppollen", 20, limit=4):
            y = hy - 14 + 6                       # Natro's bag meter row, relative to this label
            if 0 <= y < f.shape[0] and all(meter_like(f[y, self.W // 2 + dx]) for dx in (62, 150)):
                return True
        return False

    def focus(self):
        """Click an empty spot of the game (Natro's mouse park spot) so key presses go to Sober,
        even if you were typing in a window on another monitor."""
        self.io.click(350, self.yoff + 100)
        CTRL.sleep(0.15)

    def windowed(self):
        c = self.client
        return bool(c[1]) or c[3] != self.scr.size[1]

    def bring_to_front(self):
        """Make sure Bee Swarm is open, in front and fullscreen. Opens Sober and joins if it isn't running.
        Returns True when the game is showing."""
        if not self.game_visible():
            if not self.roblox_running():
                CTRL.log(f"{GAME_APP} isn't open - starting it and joining Bee Swarm")
                self.join()
            elif IS_WINDOWS:
                CTRL.log("Bringing Roblox to the front")
                self.io.release_all()
                win.bring_to_front(); CTRL.sleep(1)
            else:
                CTRL.log("Bringing Sober to the front")
                self.io.release_all()
                # GNOME: Super opens the overview, the search finds Sober, Enter switches to its window.
                self.io.tap("super"); CTRL.sleep(0.8)
                for c in "sober":
                    self.io.tap(c); CTRL.sleep(0.05)
                CTRL.sleep(0.8); self.io.tap("enter"); CTRL.sleep(1.5)
            for _ in range(10):
                self._client = None
                if self.game_visible():
                    break
                CTRL.sleep(1)
            else:
                return False
        self._client = None
        if self.windowed() and SETTINGS["general"].get("auto_fullscreen", False):
            self.focus()
            CTRL.log("Making Sober fullscreen (F11)")
            self.io.tap("f11"); CTRL.sleep(1.5)
            self._client = None
        self.focus()
        return self.game_visible()

    def wait_for_game(self, why=""):
        """Never press anything unless the game is in front: wait until it is, then focus it."""
        if self.game_visible():
            self.focus()
            return
        self.io.release_all()
        if self.bring_to_front():
            return
        CTRL.set_status(f"Bring {GAME_APP} (Bee Swarm) to the front - Nova is waiting" + (f" to {why}" if why else ""))
        while not self.game_visible():
            CTRL.sleep(1)
            self._client = None          # the window may have moved or gone fullscreen
        CTRL.log("game is in front again")
        self.focus()

    def frame(self):
        x, y, w, h = self.client
        f = self.scr.grab()
        return f[y:y + h, x:x + w]

    _yoff = None

    @property
    def yoff(self):
        """Natro's GetYOffset: how far the Roblox top bar pushes the game UI down (0 in fullscreen Sober)."""
        if self._yoff is None:
            area = V.crop(self.frame(), self.W // 2, 0, 60, 100)[0]
            hit = V.find(area, "toppollen", 20)
            self._yoff = max(0, hit[1] - 14) if hit else 0
        return self._yoff

    @property
    def speed(self):
        return float(SETTINGS["general"]["movespeed"])

    def tiles_time(self, tiles):
        return max(0.0, (STUDS_PER_TILE * float(tiles) - 0.125) / self.speed)

    def sleep(self, s):
        CTRL.sleep(s)

    def walk(self, tiles, *keys, check=None):
        """Hold keys for `tiles` tiles (Natro's nm_Walk). check() may return truthy to stop early."""
        keys = [k for k in keys if k]
        self.io.down(*keys)
        try:
            end = time.monotonic() + self.tiles_time(tiles)
            while True:
                CTRL.check()
                left = end - time.monotonic()
                if left <= 0:
                    return None
                if check:
                    r = check()
                    if r:
                        return r
                else:
                    time.sleep(min(0.02, left))
        finally:
            self.io.up(*keys)

    def wait_tiles(self, tiles):
        """Natro's Walk(n): keys are already held, just wait the time it takes to cover n tiles."""
        CTRL.sleep(self.tiles_time(tiles))

    def rotate(self, key, n=1):
        self.io.tap(key, n, gap=0.12)

    def send(self, text):
        for key, act in parse_send(str(text), self._resolve_key):
            if act == "down":
                self.io.down(key)
            elif act == "up":
                self.io.up(key)
            else:
                self.io.tap(key, act)

    def _resolve_key(self, k):
        aliases = {"fwdkey": FWD, "leftkey": LEFT, "backkey": BACK, "rightkey": RIGHT}
        return aliases.get(k.lower(), k)

    # ------------------------------------------------------------------ Natro path / pattern runner
    def key_vars(self, invert_fb=False, invert_lr=False):
        return dict(FwdKey=FWD, LeftKey=LEFT, BackKey=BACK, RightKey=RIGHT,
                    RotLeft=ROT_LEFT, RotRight=ROT_RIGHT, RotUp=ROT_UP, RotDown=ROT_DOWN,
                    ZoomIn=ZOOM_IN, ZoomOut=ZOOM_OUT, SC_E="e", SC_R="r", SC_L="l", SC_Esc="esc",
                    SC_Enter="enter", SC_LShift="lshift", SC_Space="space", SC_1="1", SC_Slash="/",
                    TCFBKey=BACK if invert_fb else FWD, AFCFBKey=FWD if invert_fb else BACK,
                    TCLRKey=RIGHT if invert_lr else LEFT, AFCLRKey=LEFT if invert_lr else RIGHT,
                    HiveSlot=int(SETTINGS["general"]["hive_slot"]), MoveMethod=SETTINGS["general"]["move_method"],
                    MoveSpeedNum=self.speed, KeyDelay=20, A_KeyDelay=20)

    def run_ahk(self, source, extra_vars=None, check=None, invert_fb=False, invert_lr=False):
        vars_ = self.key_vars(invert_fb, invert_lr) | (extra_vars or {})

        def sleep_ms(ms=0, *_):
            CTRL.sleep(float(ms or 0) / 1000); return 0

        def walk(n, *_):
            self.wait_tiles(n); return 0

        def nm_walk(n, k1, k2=None, *_):
            self.walk(n, k1, k2 or None); return 0

        def jump(*segments):
            self.io.down("space"); CTRL.sleep(0.1); self.io.up("space")
            for seg in segments:
                if isinstance(seg, list) and seg:
                    self.walk(seg[0], *seg[1:])
            return 0

        def click(*a):
            arg = str(a[0]).lower() if a else ""
            if arg == "down":
                self.io.click_down()
            elif arg == "up":
                self.io.click_up()
            else:
                self.io.click()
            return 0

        def set_key_delay(d=20, *_):
            self.io.key_delay = max(0.0, float(d or 0) / 1000); return 0

        def camera_rotation(direction, count):
            self.rotate({"left": ROT_LEFT, "right": ROT_RIGHT, "up": ROT_UP, "down": ROT_DOWN}[str(direction).lower()], int(count))
            return 0

        builtins = {**MATH,
                    "Send": lambda t="", *_: self.send(t) or 0, "SendInput": lambda t="", *_: self.send(t) or 0,
                    "SendEvent": lambda t="", *_: self.send(t) or 0,
                    "Sleep": sleep_ms, "HyperSleep": sleep_ms, "Walk": walk, "nm_Walk": nm_walk, "Jump": jump,
                    "nm_gotoramp": lambda: self.goto_ramp() or 0, "nm_gotocannon": lambda: self.goto_cannon() or 0,
                    "Click": click, "SetKeyDelay": set_key_delay, "nm_CameraRotation": camera_rotation,
                    "MouseMove": lambda *a: 0, "KeyWait": lambda *a: 0, "DllCall": lambda *a: 0}

        def chk():
            CTRL.check()
            if check:
                check()
        try:
            Interpreter(vars_, builtins, chk).run(source)
        finally:
            self.io.key_delay = SETTINGS["general"]["key_delay_ms"] / 1000
            self.io.up(*[k for k in list(self.io.held)])

    def natro_file(self, kind, name):
        p = DATA / "natro" / kind / f"{name}.ahk"
        if not p.exists():
            raise FileNotFoundError(f"Natro {kind} file {name}.ahk not found")
        return p.read_text(encoding="utf-8-sig")

    def run_path(self, prefix, name, check=None):
        CTRL.log(f"walking: {prefix}-{name}")
        self.hive_confirmed = False
        self.run_ahk(self.natro_file("paths", f"{prefix}-{name}"), check=check)

    def goto_field(self, field):
        self.run_path("gtf", FIELD_PATH_NAME(field))

    def walk_from_field(self, field):
        self.run_path("wf", FIELD_PATH_NAME(field))

    def goto_ramp(self):
        self.walk(5, FWD)
        self.walk(HIVE_SPACING_TILES * int(SETTINGS["general"]["hive_slot"]) - 4, RIGHT)

    # ------------------------------------------------------------------ prompts / images
    def top_center(self, f=None, y=36, h=120):
        """y is measured from the Roblox top bar (Natro's offsetY), like every Natro position."""
        f = self.frame() if f is None else f
        return V.crop(f, self.W // 2 - 200, self.yoff + y, 400, h)[0]

    def e_button(self, f=None):
        return V.find(self.top_center(f), "e_button", 6) is not None

    def prompt(self, name, tol=2, f=None):
        return V.find(self.top_center(f, 0, 160), name, tol) is not None

    def press_e(self):
        self.io.down("e"); time.sleep(0.1); self.io.up("e")

    # ------------------------------------------------------------------ backpack
    def bag_percent(self, f=None):
        """Backpack fill in %, from how far the coloured fill reaches along the bag meter
        (it fills left to right; the unfilled part is grey). None if the meter isn't showing."""
        f = self.frame() if f is None else f
        y = self.yoff + 6
        x0 = self.W // 2 + BAG_X0
        if not 0 <= y < f.shape[0]:
            return None
        row = f[y, x0:x0 + BAG_LEN].astype(int)
        if len(row) < BAG_LEN or not meter_like(row[0].astype(np.uint8)):
            return None   # not the meter (menu open / loading / another window)
        filled = (row.max(1) - row.min(1)) > 60
        # rightmost coloured pixel (the white numbers drawn over the bar aren't coloured)
        n = int(np.flatnonzero(filled)[-1]) + 1 if filled.any() else 0
        return 100.0 * n / BAG_LEN

    def bag_filtered(self):
        p = self.bag_percent()
        if p is not None:
            self.bag_history = (self.bag_history + [p])[-5:]
        return sorted(self.bag_history)[len(self.bag_history) // 2] if self.bag_history else 0

    # ------------------------------------------------------------------ reset & hive
    def reset(self, align=True):
        self.wait_for_game("reset")
        CTRL.set_status("Resetting")
        self.io.release_all()
        for k in ("esc", "r", "enter"):
            self.io.tap(k); CTRL.sleep(0.27)
        CTRL.sleep(7)
        if align:
            self.face_away_from_hive()

    def hive_in_view(self):
        f = self.frame()
        return V.color_blocks(f[3 * self.H // 4:], HIVE_COLORS, 4, 22, 4) >= self.W * self.W // 3200

    def face_away_from_hive(self):
        """Natro's camera line-up: look around in 90° steps (two full turns, tilting down for the
        second) until the hive fills the bottom of the screen, then turn 180°."""
        down = False
        for i in range(8):
            CTRL.sleep(0.5)                       # let the camera finish turning before looking
            if self.hive_in_view():
                self.rotate(ROT_RIGHT, 4)
                if down:
                    self.io.tap(ROT_UP)
                self.io.tap(ZOOM_OUT, 5)
                self.hive_confirmed = True
                return True
            self.rotate(ROT_RIGHT, 2)
            if i == 3:
                down = True
                self.io.tap(ROT_DOWN)
        if down:
            self.io.tap(ROT_UP)
        CTRL.log("couldn't see the hive to line up the camera")
        return False

    def claim_hive(self):
        """From spawn on a fresh server: walk the hive row and claim the first free slot.
        If the next slot is free too, it times the walk between them to measure your move speed."""
        CTRL.set_status("Claiming a hive")
        self.io.tap(ZOOM_OUT, 8)
        self.io.down(RIGHT); self.wait_tiles(4); self.io.down(FWD); self.wait_tiles(20); self.io.up(RIGHT, FWD)
        for slot in range(1, 7):
            if slot > 1:
                self.walk(HIVE_SPACING_TILES, LEFT)
            CTRL.sleep(0.5)
            if self.prompt("claimhive", 6):
                if SETTINGS["general"]["auto_movespeed"] and slot < 6:
                    self.measure_speed_between_hives()
                    CTRL.sleep(0.4)
                    if not self.prompt("claimhive", 6):
                        CTRL.log("lost the claim prompt after measuring; retrying this slot")
                        continue
                self.press_e()
                SETTINGS["general"]["hive_slot"] = slot
                SETTINGS.save()
                STATE.data["hive_slot_known"] = True
                STATE.save()
                CTRL.log(f"claimed hive slot {slot}")
                self.hive_confirmed = True
                CTRL.sleep(1)
                return True
        CTRL.log("no free hive slot found")
        return False

    def measure_speed_between_hives(self):
        """Stand at a free hive, walk one hive over and back. Leaving our hive's prompt range takes r/v
        and reaching the next one's takes (36.8 - r)/v, so the two times add up to 36.8 studs / speed."""
        t0 = time.monotonic()
        t_fall = t_rise = None
        self.io.down(LEFT)
        try:
            while time.monotonic() - t0 < 4:
                CTRL.check()
                on = self.prompt("claimhive", 6)
                now = time.monotonic() - t0
                if t_fall is None and not on:
                    t_fall = now
                elif t_fall is not None and on:
                    t_rise = now
                    break
        finally:
            self.io.up(LEFT)
        walked = time.monotonic() - t0
        if t_fall is not None and t_rise is not None and 0.3 < t_fall + t_rise < 6:
            v = HIVE_SPACING_TILES * STUDS_PER_TILE / (t_fall + t_rise)
            if 14 <= v <= 120:
                SETTINGS["general"]["movespeed"] = round(v, 1)
                SETTINGS.save()
                CTRL.log(f"measured move speed: {v:.1f}")
        else:
            CTRL.log("next hive is taken, couldn't measure speed this time")
        # walk back the same time we walked
        self.io.down(RIGHT); CTRL.sleep(walked); self.io.up(RIGHT)

    def save_debug(self, name, f=None):
        """Keep a screenshot of something that went wrong (the newest 20) in ~/.config/nova-macro/debug."""
        import cv2
        from .settings import CONFIG_DIR
        d = CONFIG_DIR / "debug"; d.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(d / f"{time.strftime('%H%M%S')}_{name}.jpg"), self.frame() if f is None else f,
                    [cv2.IMWRITE_JPEG_QUALITY, 80])
        for old in sorted(d.glob("*.jpg"))[:-20]:
            old.unlink()

    # ------------------------------------------------------------------ convert
    def convert(self):
        """At the hive: press E on 'Make Honey' and wait for the bag to empty (Natro's nm_convert)."""
        CTRL.sleep(0.5)
        f = self.frame()
        if not (self.e_button(f) or self.prompt("makehoney", 2, f)):
            CTRL.log("not at the hive (no Make Honey prompt)")
            self.save_debug("missed_hive", f)
            return False
        CTRL.set_status("Converting honey")
        if self.prompt("makehoney", 2, f):
            self.press_e()
        start = time.monotonic()
        self.bag_history = []
        while time.monotonic() - start < 300:
            CTRL.sleep(1)
            f = self.frame()
            if self.prompt("makehoney", 2, f):
                self.press_e()
            bag = self.bag_filtered()
            if bag <= 0 or not self.e_button(f):
                break
        stat("honey_trips")
        mark("last_convert")
        from . import honey
        honey.update(self)
        return True

    # ------------------------------------------------------------------ cannon
    def goto_cannon(self):
        """From the ramp, step right until the red cannon prompt shows (Natro's nm_gotoCannon)."""
        for _ in range(10):
            self.io.down("space", RIGHT); CTRL.sleep(0.1); self.io.up("space")
            self.wait_tiles(2)
            self.io.down(FWD); self.wait_tiles(1.5); self.io.up(FWD)
            end = time.monotonic() + 20
            seen = False
            while time.monotonic() < end:
                CTRL.check()
                if self.prompt("redcannon", 2):
                    seen = True
                    break
            self.io.up(RIGHT)
            if seen:
                for _ in range(9):
                    CTRL.sleep(0.5)
                    if self.prompt("redcannon", 2):
                        return True
                    self.walk(1.5, LEFT)
            self.reset()
            self.goto_ramp()
        raise Lost("couldn't find the red cannon")

    # ------------------------------------------------------------------ night
    def night_quick(self, f=None):
        """Natro's background check: night-coloured ground visible and no daytime ground."""
        f = self.frame() if f is None else f
        lower = f[self.H // 2:]
        if any(V.find(lower, n, 6) for n in DAY_IMAGES):
            return False
        return V.color_blocks(lower, NIGHT_QUICK, 4, 5, 5) > 0

    def confirm_night(self):
        self.rotate(ROT_UP, 10)
        self.io.tap(ZOOM_OUT, 7, gap=0.025)
        CTRL.sleep(0.4)
        f = self.frame()
        n = V.color_blocks(f[self.H // 2 + 50:, 300:self.W - 300], NIGHT_CONFIRM, 4, 10, 10)
        self.rotate(ROT_DOWN, 4)
        CTRL.log(f"night check: {'NIGHT' if n else 'day'}")
        return n > 0

    # ------------------------------------------------------------------ chat (Vicious Bee)
    def open_chat(self):
        self.io.tap("/"); time.sleep(0.05); self.io.tap("enter")
        self.chat_opened = time.monotonic()

    def vicious_chat(self):
        f = self.frame()
        cw = 475 if self.W >= 1195 else int(self.W / 2.5)
        ch = 334 if self.H >= 1156 else int(self.H / 3.464)
        area = V.crop(f, self.W - 8 - cw, self.yoff + 40, cw, ch)[0]
        if V.find(area, "viciousbee_dead_2", 5) or V.find(area, "viciousbee_dead_3", 5):
            return "dead"
        if V.find(area, "viciousbee_found_2", 5) or V.find(area, "viciousbee_found_3", 5):
            return "found"
        return None

    # ------------------------------------------------------------------ monsters
    def health_bars(self, f=None, right_half=False):
        """Monster health bars on screen: list of (x, y, fraction_left)."""
        f = self.frame() if f is None else f
        if right_half:
            f = f[:, self.W // 2:]
        g = V.color_mask(f, [HEALTH_GREEN], 0)
        r = V.color_mask(f, [HEALTH_RED], 0)
        mask = (g | r).astype(np.uint8)
        import cv2
        n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        bars = []
        for i in range(1, n):
            x, y, w, h, area = stats[i]
            if w >= 10 and 3 <= h <= 12 and w > 2 * h:
                green = int(g[y:y + h, x:x + w].sum())
                bars.append((int(x), int(y), green / max(1, area)))
        return bars

    # ------------------------------------------------------------------ sprinkler / drift (Natro FDC)
    def place_sprinkler(self, field, loc, dist, kind):
        if kind == "None":
            return
        sizes = {"sunflower": (1250, 2000), "dandelion": (2500, 1000), "mushroom": (1250, 1750),
                 "blue flower": (2750, 750), "clover": (2000, 1500), "spider": (2000, 2000),
                 "strawberry": (1500, 2000), "bamboo": (3000, 1250), "pineapple": (1750, 3000),
                 "stump": (1500, 1500), "cactus": (1500, 2500), "pumpkin": (1500, 2500),
                 "pine tree": (2500, 1750), "rose": (2500, 1500), "mountain top": (2250, 1500),
                 "pepper": (1500, 2250), "coconut": (1500, 2250)}
        flen, fwid = (v * float(dist) / 10 for v in sizes.get(field.lower(), (1500, 1500)))
        factor = 18 / self.speed

        def move(ms, *keys):
            self.io.down(*keys); CTRL.sleep(ms * factor / 1000); self.io.up(*keys)

        loc = loc.lower()
        if "upper" in loc: move(flen, FWD)
        elif "lower" in loc: move(flen, BACK)
        if "left" in loc: move(fwid, LEFT)
        elif "right" in loc: move(fwid, RIGHT)
        if loc == "center": CTRL.sleep(1)

        def jump_place():
            self.io.down("space"); CTRL.sleep(0.3); self.io.tap("1"); self.io.up("space"); CTRL.sleep(0.9)

        if kind in ("Supreme", "Basic"):
            self.io.tap("1"); return
        jump_place()
        vert = BACK if "upper" in loc else FWD
        horiz = RIGHT if "left" in loc else LEFT
        if kind in ("Silver", "Golden", "Diamond"):
            move(1000, vert); CTRL.sleep(0.5); jump_place()
        if kind == "Silver":
            move(1000, FWD if vert == BACK else BACK)
        if kind in ("Golden", "Diamond"):
            move(1000, horiz); CTRL.sleep(0.5); jump_place()
        if kind == "Golden":
            move(1400, FWD if vert == BACK else BACK, LEFT if horiz == RIGHT else RIGHT)
        if kind == "Diamond":
            move(1000, FWD if vert == BACK else BACK); CTRL.sleep(0.5); jump_place()
            move(1000, LEFT if horiz == RIGHT else RIGHT)

    def locate_sprinkler(self):
        f = self.frame()
        area = f[self.yoff + 75:]
        best = None
        for name in ("saturator", "saturatorWS"):
            for x, y in V.search(area, name, 50, limit=8):
                d = (x - self.W / 2) ** 2 + (y + 75 - self.H / 2) ** 2
                if best is None or d < best[0]:
                    best = (d, x, y + 75)
        return None if best is None else best[1:]

    def drift_compensate(self):
        """Walk back so the sprinkler sits in the middle of the screen again (Natro's FDC)."""
        up, down = self.H / 2.14, self.H / 1.88
        left, right = self.W / 2.14, self.W / 1.88
        pos = self.locate_sprinkler()
        if not pos:
            return
        for _ in range(150):
            x, y = pos
            h = LEFT if x < left else RIGHT if x > right else None
            v = FWD if y < up else BACK if y > down else None
            for k in (FWD, BACK, LEFT, RIGHT):
                (self.io.down if k in (h, v) else self.io.up)(k)
            if not h and not v:
                break
            CTRL.sleep(0.02)
            pos = self.locate_sprinkler()
            if not pos:
                break
        self.io.up(FWD, BACK, LEFT, RIGHT)

    # ------------------------------------------------------------------ Roblox (Sober) control
    def roblox_running(self):
        if IS_WINDOWS:
            return win.roblox_running()
        out = subprocess.run(["flatpak", "ps", "--columns=application"], capture_output=True, text=True).stdout
        return SETTINGS["general"]["sober_app_id"] in out

    def close_roblox(self):
        if IS_WINDOWS:
            win.close_roblox(); CTRL.sleep(2); return
        subprocess.run(["flatpak", "kill", SETTINGS["general"]["sober_app_id"]],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        CTRL.sleep(2)

    def join(self, job_id=None, private=True):
        g = SETTINGS["general"]
        link = g["private_server"].strip() if private else ""
        if link:
            uri = link
            if link.startswith("http"):
                import urllib.parse as up
                q = up.parse_qs(up.urlparse(link).query)
                code = (q.get("privateServerLinkCode") or q.get("code") or [""])[0]
                uri = f"roblox://experiences/start?placeId={g['place_id']}&linkCode={code}" if code else link
        else:
            uri = f"roblox://experiences/start?placeId={g['place_id']}"
            if job_id:
                uri += f"&gameInstanceId={job_id}"
        CTRL.set_status("Joining Bee Swarm Simulator")
        if IS_WINDOWS:
            win.open_uri(uri)
        else:
            subprocess.Popen(["flatpak", "run", g["sober_app_id"], uri],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        stat("servers")
        self.wait_loaded()
        self.hive_confirmed = False

    def wait_loaded(self):
        """Wait until the game screen shows the backpack meter (or the fixed wait runs out)."""
        start = time.monotonic()
        limit = SETTINGS["general"]["load_wait_seconds"] + 60
        CTRL.sleep(8)
        while time.monotonic() - start < limit:
            if self.bag_percent() is not None and time.monotonic() - start > 12:
                CTRL.sleep(3)
                return True
            CTRL.sleep(1)
        return False

    def disconnected(self):
        f = self.frame()
        mid = V.crop(f, self.W // 2 - 300, self.H // 2 - 200, 600, 400)[0]
        return V.find(mid, "disconnected", 10) is not None

    def ensure_in_game(self):
        """Reconnect if Roblox closed or shows the disconnect screen. Returns True if it had to rejoin."""
        if not SETTINGS["general"]["reconnect"]:
            return False
        if self.roblox_running() and not self.disconnected():
            return False
        CTRL.log("Roblox isn't running or got disconnected - rejoining")
        self.close_roblox()
        self.join()
        if not self.claim_or_confirm_hive():
            raise Lost("couldn't get a hive after rejoining")
        return True

    def tiles_to_cannon(self, timeout=25):
        """From your hive (after a reset): how many tiles it takes to walk right to the red cannon."""
        self.walk(5, FWD)
        self.io.down("space", RIGHT); CTRL.sleep(0.1); self.io.up("space")
        t0 = time.monotonic()
        try:
            while time.monotonic() - t0 < timeout:
                CTRL.check()
                if self.prompt("redcannon", 2):
                    return (time.monotonic() - t0) * self.speed / STUDS_PER_TILE
        finally:
            self.io.up(RIGHT)
        return None

    def calibrate_cannon(self):
        """With a known hive slot, remember how far past the ramp the cannon is (used to detect slots later)."""
        self.reset()
        tiles = self.tiles_to_cannon()
        if tiles:
            slot = int(SETTINGS["general"]["hive_slot"])
            STATE.data.setdefault("calib", {})["cannon_extra"] = round(tiles - (HIVE_SPACING_TILES * slot - 4), 2)
            STATE.save()

    def detect_hive_slot(self):
        """Work out your hive slot by timing the walk from your hive to the cannon (slot 1 is nearest)."""
        CTRL.set_status("Finding your hive slot")
        self.reset()
        tiles = self.tiles_to_cannon()
        if tiles is None:
            CTRL.log("couldn't reach the cannon to find your hive slot - keeping slot", SETTINGS["general"]["hive_slot"])
            return None
        extra = STATE.data.get("calib", {}).get("cannon_extra", 6.0)
        slot = max(1, min(6, round((tiles - extra + 4) / HIVE_SPACING_TILES)))
        SETTINGS["general"]["hive_slot"] = slot
        SETTINGS.save()
        STATE.data["hive_slot_known"] = True
        STATE.save()
        CTRL.log(f"found your hive: slot {slot} ({tiles:.0f} tiles from the cannon)")
        return slot

    def claim_or_confirm_hive(self):
        """After joining: if we already have a hive (rejoin to own server) reset finds it; otherwise claim."""
        if self.claim_hive():
            return True
        self.reset()
        return self.hive_confirmed


def public_servers(place_id, visited, limit=100):
    url = (f"https://games.roblox.com/v1/games/{place_id}/servers/Public"
           f"?sortOrder=Asc&limit={limit}&excludeFullGames=true")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        data = json.load(urllib.request.urlopen(req, timeout=10))["data"]
        return [s["id"] for s in data if s["id"] not in visited and s.get("playing", 0) < s.get("maxPlayers", 6)]
    except Exception as ex:
        CTRL.log("server list failed:", ex)
        return []


def random_server(visited):
    ids = public_servers(SETTINGS["general"]["place_id"], visited)
    return random.choice(ids) if ids else None
