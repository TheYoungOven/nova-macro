"""Virtual keyboard + mouse through /dev/uinput (works on Wayland and X11), and global hotkeys via evdev."""
import threading
import time

import evdev
from evdev import UInput, AbsInfo, ecodes as E

from .control import CTRL

KEYS = {
    "w": E.KEY_W, "a": E.KEY_A, "s": E.KEY_S, "d": E.KEY_D, "e": E.KEY_E, "r": E.KEY_R, "l": E.KEY_L,
    "i": E.KEY_I, "o": E.KEY_O, "space": E.KEY_SPACE, "esc": E.KEY_ESC, "escape": E.KEY_ESC,
    "enter": E.KEY_ENTER, "tab": E.KEY_TAB, "shift": E.KEY_LEFTSHIFT, "lshift": E.KEY_LEFTSHIFT,
    "ctrl": E.KEY_LEFTCTRL, ",": E.KEY_COMMA, ".": E.KEY_DOT, "/": E.KEY_SLASH, "\\": E.KEY_BACKSLASH,
    "pageup": E.KEY_PAGEUP, "pgup": E.KEY_PAGEUP, "pagedown": E.KEY_PAGEDOWN, "pgdn": E.KEY_PAGEDOWN,
    "super": E.KEY_LEFTMETA, "f11": E.KEY_F11, "backspace": E.KEY_BACKSPACE,
    "left": E.KEY_LEFT, "right": E.KEY_RIGHT, "up": E.KEY_UP, "down": E.KEY_DOWN,
    **{str(n): getattr(E, f"KEY_{n}") for n in range(10)},
    **{c: getattr(E, f"KEY_{c.upper()}") for c in "bcfghjkmnpqtuvxyz"},
}
VIRTUAL_NAMES = ("nova virtual keyboard", "nova virtual mouse", "nova virtual wheel")
ABS_MAX = 65535


class Inputs:
    def __init__(self):
        self.kb = UInput({E.EV_KEY: sorted(set(KEYS.values()))}, name=VIRTUAL_NAMES[0])
        # absolute pointer: compositor maps 0..65535 onto the screen, so we can click at exact spots
        # A screen pen tablet: libinput needs the pen/stylus buttons and a resolution, or it ignores it
        self.mouse = UInput({
            E.EV_KEY: [E.BTN_TOOL_PEN, E.BTN_TOUCH, E.BTN_STYLUS, E.BTN_STYLUS2],
            E.EV_ABS: [(E.ABS_X, AbsInfo(0, 0, ABS_MAX, 0, 0, 100)), (E.ABS_Y, AbsInfo(0, 0, ABS_MAX, 0, 0, 100)),
                       (E.ABS_PRESSURE, AbsInfo(0, 0, 4095, 0, 0, 0))],
        }, name=VIRTUAL_NAMES[1], input_props=[E.INPUT_PROP_DIRECT])
        self.pen_in = False
        self.pointer = None           # a Remote Desktop session (Screen) that moves the real cursor
        # a plain relative mouse just for the scroll wheel (tablets can't scroll on every compositor)
        self.wheel = UInput({E.EV_KEY: [E.BTN_LEFT, E.BTN_RIGHT, E.BTN_MIDDLE],
                             E.EV_REL: [E.REL_X, E.REL_Y, E.REL_WHEEL, E.REL_WHEEL_HI_RES]},
                            name=VIRTUAL_NAMES[2])
        self.held = set()
        self.mouse_down = False
        self.key_delay = 0.02
        self.screen_size = (1920, 1080)
        self.origin = (0, 0)          # top-left of the game area on screen (Sober windowed: below the title bar)
        self._paused_keys = set()
        CTRL.on_pause = self._pause
        CTRL.on_resume = self._resume
        time.sleep(0.6)   # let the compositor notice the new devices

    # --- keyboard
    def down(self, *keys):
        for k in keys:
            code = KEYS.get(k.lower())
            if code is None:
                continue
            self.kb.write(E.EV_KEY, code, 1)
            self.held.add(k.lower())
        self.kb.syn()

    def up(self, *keys):
        for k in keys:
            code = KEYS.get(k.lower())
            if code is None:
                continue
            self.kb.write(E.EV_KEY, code, 0)
            self.held.discard(k.lower())
        self.kb.syn()

    def tap(self, key, n=1, gap=None):
        gap = self.key_delay if gap is None else gap
        for _ in range(int(n)):
            self.down(key); time.sleep(0.03); self.up(key); time.sleep(gap)

    def release_all(self):
        self.up(*list(self.held))
        if self.mouse_down:
            self.click_up()

    def _pause(self):
        self._paused_keys = set(self.held)
        self.release_all()

    def _resume(self):
        if self._paused_keys:
            self.down(*self._paused_keys)

    # --- mouse
    def move(self, x, y):
        """x, y are game-area coordinates (like Natro's windowX/windowY-relative ones)."""
        sw, sh = self.screen_size
        x, y = x + self.origin[0], y + self.origin[1]
        if self.pointer is not None:
            self.pointer.pointer_move(x, y); return
        if not self.pen_in:                 # bring the pen into range so the cursor follows it
            self.mouse.write(E.EV_KEY, E.BTN_TOOL_PEN, 1); self.pen_in = True
        self.mouse.write(E.EV_ABS, E.ABS_X, int(x / max(1, sw - 1) * ABS_MAX))
        self.mouse.write(E.EV_ABS, E.ABS_Y, int(y / max(1, sh - 1) * ABS_MAX))
        self.mouse.syn()

    def click_down(self):
        if self.pointer is not None:
            self.pointer.pointer_button(0x110, True); self.mouse_down = True; return
        if not self.pen_in:
            self.mouse.write(E.EV_KEY, E.BTN_TOOL_PEN, 1); self.pen_in = True
        self.mouse.write(E.EV_ABS, E.ABS_PRESSURE, 2048)
        self.mouse.write(E.EV_KEY, E.BTN_TOUCH, 1); self.mouse.syn(); self.mouse_down = True

    def click_up(self):
        if self.pointer is not None:
            self.pointer.pointer_button(0x110, False); self.mouse_down = False; return
        self.mouse.write(E.EV_ABS, E.ABS_PRESSURE, 0)
        self.mouse.write(E.EV_KEY, E.BTN_TOUCH, 0); self.mouse.syn(); self.mouse_down = False

    def scroll(self, clicks, x=None, y=None, gap=0.05):
        """Scroll the wheel: positive = up (like AHK WheelUp), negative = down."""
        if x is not None:
            self.move(x, y); time.sleep(0.03)
        step = 1 if clicks > 0 else -1
        if self.pointer is not None:
            for _ in range(abs(int(clicks))):
                self.pointer.pointer_scroll(step); time.sleep(gap)
            return
        for _ in range(abs(int(clicks))):
            self.wheel.write(E.EV_REL, E.REL_WHEEL, step)
            self.wheel.write(E.EV_REL, E.REL_WHEEL_HI_RES, 120 * step)
            self.wheel.syn()
            time.sleep(gap)

    def drag(self, x1, y1, x2, y2, steps=12, hold=0.15):
        self.move(x1, y1); time.sleep(0.05)
        self.click_down(); time.sleep(hold)
        for i in range(1, steps + 1):
            self.move(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps); time.sleep(0.02)
        time.sleep(hold); self.click_up()

    def click(self, x=None, y=None):
        if x is not None:
            self.move(x, y); time.sleep(0.05)
        self.click_down(); time.sleep(0.05); self.click_up()


def real_keyboards():
    out = []
    for p in evdev.list_devices():
        try:
            d = evdev.InputDevice(p)
        except OSError:
            continue
        if d.name in VIRTUAL_NAMES or "ydotool" in d.name:
            continue
        caps = d.capabilities().get(E.EV_KEY, [])
        if E.KEY_W in caps and E.KEY_F1 in caps:
            out.append(d)
    return out


class Hotkeys:
    """Global F-key hotkeys read straight from the keyboards (Natro-style F1 start, F2 pause, F3 stop)."""
    CODES = {"F1": E.KEY_F1, "F2": E.KEY_F2, "F3": E.KEY_F3, "F4": E.KEY_F4, "F5": E.KEY_F5,
             "F6": E.KEY_F6, "F7": E.KEY_F7, "F8": E.KEY_F8, "F9": E.KEY_F9, "F10": E.KEY_F10,
             "F11": E.KEY_F11, "F12": E.KEY_F12}

    def __init__(self, bindings):
        """bindings: {"F1": callable, ...}"""
        self.bindings = {self.CODES[k]: fn for k, fn in bindings.items() if k in self.CODES}
        for dev in real_keyboards():
            threading.Thread(target=self._watch, args=(dev,), daemon=True).start()

    def _watch(self, dev):
        try:
            for ev in dev.read_loop():
                if ev.type == E.EV_KEY and ev.value == 1 and ev.code in self.bindings:
                    try:
                        self.bindings[ev.code]()
                    except Exception as ex:
                        CTRL.log("hotkey error:", ex)
        except OSError:
            pass


WATCH_CODES = {"w": E.KEY_W, "a": E.KEY_A, "s": E.KEY_S, "d": E.KEY_D, "space": E.KEY_SPACE, ",": E.KEY_COMMA,
               ".": E.KEY_DOT, "pageup": E.KEY_PAGEUP, "pagedown": E.KEY_PAGEDOWN, "i": E.KEY_I, "o": E.KEY_O,
               "shift": E.KEY_LEFTSHIFT, "f4": E.KEY_F4, "f5": E.KEY_F5}


def watch_keys(callback, stop):
    """Call callback(name, pressed) for the keys in WATCH_CODES on your real keyboards until stop is set."""
    names = {v: k for k, v in WATCH_CODES.items()}

    def run(dev):
        try:
            for ev in dev.read_loop():
                if stop.is_set():
                    return
                if ev.type == E.EV_KEY and ev.value != 2 and ev.code in names:
                    callback(names[ev.code], bool(ev.value))
        except OSError:
            pass
    for dev in real_keyboards():
        threading.Thread(target=run, args=(dev,), daemon=True).start()
