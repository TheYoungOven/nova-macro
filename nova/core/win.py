"""Windows versions of the Linux-only parts: screen capture of the Roblox window, keyboard/mouse through
SendInput (scan codes, like Natro/AutoHotkey), F-key hotkeys, and starting/finding Roblox.
Only imported on Windows."""
import ctypes
import os
import subprocess
import threading
import time
from ctypes import wintypes

import numpy as np

from .control import CTRL

user32 = ctypes.WinDLL("user32", use_last_error=True)
try:
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)      # real pixels, not scaled ones
except (OSError, AttributeError):
    user32.SetProcessDPIAware()

ROBLOX_TITLE = "Roblox"
ROBLOX_EXE = "RobloxPlayerBeta.exe"


# ------------------------------------------------------------------ the Roblox window
def roblox_window():
    hwnd = user32.FindWindowW(None, ROBLOX_TITLE)
    return hwnd or None


def client_rect(hwnd=None):
    """(x, y, w, h) of the Roblox game area on screen."""
    hwnd = hwnd or roblox_window()
    if not hwnd:
        return None
    r = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, r.right - r.left, r.bottom - r.top


def roblox_running():
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {ROBLOX_EXE}", "/NH"], capture_output=True, text=True,
                         creationflags=0x08000000).stdout
    return ROBLOX_EXE.lower() in out.lower()


def close_roblox():
    subprocess.run(["taskkill", "/F", "/IM", ROBLOX_EXE], capture_output=True, creationflags=0x08000000)


def open_uri(uri):
    os.startfile(uri)                                   # roblox://... opens the Roblox player


def bring_to_front():
    hwnd = roblox_window()
    if not hwnd:
        return False
    user32.ShowWindow(hwnd, 9)                          # SW_RESTORE
    # Windows only lets the foreground app switch windows; a tap of Alt makes us allowed to
    user32.keybd_event(0x12, 0, 0, 0); user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    return True


# ------------------------------------------------------------------ screen
class Screen:
    """Captures just the Roblox game area. Frames are BGR numpy arrays, like on Linux."""

    def __init__(self, remote=True):
        import mss
        self.mss = mss.mss()
        self.last = None
        self.size = self._rect()[2:]

    def _rect(self):
        r = client_rect()
        if not r or r[2] < 100:
            mon = self.mss.monitors[1]
            return mon["left"], mon["top"], mon["width"], mon["height"]
        return r

    def grab(self):
        x, y, w, h = self._rect()
        self.size = (w, h)
        shot = self.mss.grab({"left": x, "top": y, "width": w, "height": h})
        self.last = np.ascontiguousarray(np.asarray(shot)[:, :, :3])
        return self.last

    def close(self):
        try:
            self.mss.close()
        except Exception:
            pass


# ------------------------------------------------------------------ keyboard + mouse
SCAN = {"esc": 0x01, "escape": 0x01, "1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06, "6": 0x07,
        "7": 0x08, "8": 0x09, "9": 0x0A, "0": 0x0B, "backspace": 0x0E, "tab": 0x0F, "q": 0x10, "w": 0x11,
        "e": 0x12, "r": 0x13, "t": 0x14, "y": 0x15, "u": 0x16, "i": 0x17, "o": 0x18, "p": 0x19, "enter": 0x1C,
        "ctrl": 0x1D, "a": 0x1E, "s": 0x1F, "d": 0x20, "f": 0x21, "g": 0x22, "h": 0x23, "j": 0x24, "k": 0x25,
        "l": 0x26, "shift": 0x2A, "lshift": 0x2A, "\\": 0x2B, "z": 0x2C, "x": 0x2D, "c": 0x2E, "v": 0x2F,
        "b": 0x30, "n": 0x31, "m": 0x32, ",": 0x33, ".": 0x34, "/": 0x35, "space": 0x39, "f11": 0x57}
EXTENDED = {"pageup": 0x49, "pgup": 0x49, "pagedown": 0x51, "pgdn": 0x51, "left": 0x4B, "right": 0x4D,
            "up": 0x48, "down": 0x50, "super": 0x5B}

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _key(scan, up, ext=False):
    flags = 0x0008 | (0x0002 if up else 0) | (0x0001 if ext else 0)     # SCANCODE, KEYUP, EXTENDED
    return INPUT(type=1, u=_U(ki=KEYBDINPUT(0, scan, flags, 0, 0)))


def _mouse(flags, dx=0, dy=0, data=0):
    return INPUT(type=0, u=_U(mi=MOUSEINPUT(dx, dy, data, flags, 0, 0)))


class Inputs:
    """Same interface as the Linux Inputs: game-area coordinates, F-key names, held keys."""

    def __init__(self):
        self.held = set()
        self.mouse_down = False
        self.pointer = None
        self.origin = (0, 0)
        self.screen_size = (user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
        self._paused_keys = set()
        CTRL.on_pause = self._pause
        CTRL.on_resume = self._resume

    def _press(self, k, up):
        k = k.lower()
        if k in SCAN:
            _send(_key(SCAN[k], up))
        elif k in EXTENDED:
            _send(_key(EXTENDED[k], up, ext=True))
        else:
            return False
        return True

    def down(self, *keys):
        for k in keys:
            if self._press(k, False):
                self.held.add(k.lower())

    def up(self, *keys):
        for k in keys:
            if self._press(k, True):
                self.held.discard(k.lower())

    def tap(self, key, n=1, gap=None):
        for i in range(n):
            self.down(key); time.sleep(0.03); self.up(key)
            if i < n - 1:
                time.sleep(gap if gap is not None else 0.05)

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

    def move(self, x, y):
        """x, y in the Roblox game area."""
        r = client_rect() or (0, 0, 0, 0)
        sx, sy = int(x + r[0]), int(y + r[1])
        vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)      # virtual desktop
        vw, vh = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
        nx = int((sx - vx) * 65535 / max(1, vw - 1))
        ny = int((sy - vy) * 65535 / max(1, vh - 1))
        _send(_mouse(0x0001 | 0x8000 | 0x4000, nx, ny))     # MOVE | ABSOLUTE | VIRTUALDESK

    def click_down(self):
        _send(_mouse(0x0002)); self.mouse_down = True

    def click_up(self):
        _send(_mouse(0x0004)); self.mouse_down = False

    def scroll(self, clicks, x=None, y=None, gap=0.05):
        if x is not None:
            self.move(x, y); time.sleep(0.03)
        step = 120 if clicks > 0 else -120
        for _ in range(abs(int(clicks))):
            _send(_mouse(0x0800, data=ctypes.c_uint32(step).value)); time.sleep(gap)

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


class Hotkeys:
    """F1/F2/F3... watched with GetAsyncKeyState (works whatever window is in front)."""
    VK = {f"F{i}": 0x6F + i for i in range(1, 13)}

    def __init__(self, bindings):
        self.bindings = {self.VK[k]: fn for k, fn in bindings.items() if k in self.VK}
        threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self):
        down = set()
        while True:
            for vk, fn in self.bindings.items():
                pressed = user32.GetAsyncKeyState(vk) & 0x8000
                if pressed and vk not in down:
                    down.add(vk)
                    try:
                        fn()
                    except Exception as ex:
                        CTRL.log("hotkey error:", ex)
                elif not pressed:
                    down.discard(vk)
            time.sleep(0.03)


WATCH_VK = {"w": 0x57, "a": 0x41, "s": 0x53, "d": 0x44, "space": 0x20, ",": 0xBC, ".": 0xBE, "pageup": 0x21,
            "pagedown": 0x22, "i": 0x49, "o": 0x4F, "shift": 0x10, "f4": 0x73, "f5": 0x74}


def watch_keys(callback, stop):
    """Call callback(name, pressed) for the keys in WATCH_VK until stop is set (polls the keyboard)."""
    def run():
        state = {}
        while not stop.is_set():
            for name, vk in WATCH_VK.items():
                now = bool(user32.GetAsyncKeyState(vk) & 0x8000)
                if now != state.get(name, False):
                    state[name] = now
                    callback(name, now)
            time.sleep(0.01)
    threading.Thread(target=run, daemon=True).start()
