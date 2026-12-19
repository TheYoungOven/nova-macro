"""In-game menus (Natro's nm_OpenMenu), text reading (OCR), speed buffs, and the inventory.

Menu tabs sit in a row at the top-left of the screen; their x positions and the check images
come from Natro. Text is read with the tesseract OCR program."""
import re
import shutil
import subprocess
import time

import cv2
import numpy as np

from ..core import vision as V
from ..core.control import CTRL
from ..settings import SETTINGS

MENU_X = {"itemmenu": 30, "questlog": 85, "beemenu": 140, "badgelist": 195, "settingsmenu": 250, "shopmenu": 305}

# ------------------------------------------------------------------ menus
def panel_open(game, f=None):
    """A menu panel is open: its right border (around x=306) is a perfectly flat column."""
    f = game.frame() if f is None else f
    y0, y1 = game.yoff + 200, min(game.H - 60, game.yoff + 700)
    if y1 - y0 < 100:
        return False
    for x in range(298, 316):
        col = f[y0:y1, x].astype(np.int16)
        if col.std(axis=0).max() < 3 and np.abs(col[0] - f[y0, x + 16].astype(np.int16)).max() > 12:
            return True
    return False


def open_tab(game, f=None):
    """Which menu tab is open (its icon turns solid white), or None when no panel is open."""
    f = game.frame() if f is None else f
    if not panel_open(game, f):
        return None
    y = game.yoff + 108
    white = {k: int((f[y:y + 44, x - 20:x + 20].min(axis=2) > 235).sum()) for k, x in MENU_X.items()}
    best = max(white, key=white.get)
    return best if white[best] > 300 else None


def menu_open(game, tab, f=None):
    return open_tab(game, f) == tab


def _click_tab(game, tab):
    game.wait_for_game("open a menu")
    game.io.click(MENU_X[tab], game.yoff + 120)
    game.io.move(350, game.yoff + 100)
    CTRL.sleep(0.5)


def close_menus(game):
    for _ in range(6):
        tab = open_tab(game)
        if tab is None:
            return True
        _click_tab(game, tab)
    return open_tab(game) is None


def open_menu(game, tab):
    """Open one menu tab (closing any other first). Returns True when the tab shows as open."""
    for _ in range(6):
        cur = open_tab(game)
        if cur == tab:
            return True
        if cur is not None:
            _click_tab(game, cur)        # close the other one first
        _click_tab(game, tab)
        CTRL.sleep(0.3)
    CTRL.log(f"couldn't open the {tab}")
    return False

# ------------------------------------------------------------------ OCR
def have_ocr():
    return shutil.which("tesseract") is not None


def ocr(img, psm=6, digits=False, scale=2.5):
    """Read text from a BGR image with tesseract. Returns '' if tesseract isn't installed."""
    if not have_ocr() or img.size == 0:
        return ""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    # BSS menus are dark text on light panels; make sure text ends up dark on white
    if g.mean() < 128:
        g = 255 - g
    _, g = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    ok, png = cv2.imencode(".png", g)
    args = ["tesseract", "stdin", "stdout", "--psm", str(psm)]
    if digits:
        args += ["-c", "tessedit_char_whitelist=0123456789.,x"]
    try:
        r = subprocess.run(args, input=png.tobytes(), capture_output=True, timeout=15)
        return r.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return ""


def parse_number(text):
    """'1.23B' / '45,678' / '28.5' -> float, or None."""
    m = re.search(r"(\d[\d,]*\.?\d*)\s*([kKmMbBtTqQ]?)", text or "")
    if not m:
        return None
    try:
        n = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    return n * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9, "t": 1e12, "q": 1e15}[m.group(2).lower()]

# ------------------------------------------------------------------ buffs
SPEED_BUFFS = {"pBMOil": ("oil", 4), "pBMSmoothie": ("smoothie", 4), "pBMHastePlus": ("haste+", 2)}
BEAR_BUFFS = ["Brown", "Black", "Panda", "Polar", "Gummy", "Science", "Mother"]


def _buff_strip(game, f=None):
    f = game.frame() if f is None else f
    return V.crop(f, 0, game.yoff + 48, game.W, 30)[0]


def speed_buffs(game, f=None):
    """Natro's DetectMovespeed, simplified: which buffs that change walking speed are showing now."""
    area = _buff_strip(game, f)
    found = []
    x = 0
    for _ in range(3):                        # melody, haste and coconut haste all use the same white bar
        hits = [(hx, hy) for hx, hy in V.search(area[14:], "pBMHaste", 6, limit=6) if hx >= x]
        if not hits:
            break
        hx, hy = min(hits)
        hy += 14
        melody = V.search(area[:hy, hx + 2:hx + max(16, 2 * hy - 24)], "pBMMelody", 12)
        if not melody:
            found.append("haste" if "haste" not in found else "coconut haste")
        x = hx + max(4, 2 * hy - 14)
    low = area[25:28]
    for name, (label, tol) in SPEED_BUFFS.items():
        if V.search(low, name, tol):
            found.append(label)
    for b in BEAR_BUFFS:
        if V.search(low, f"pBMBear{b}", 8):
            found.append("bear morph"); break
    return found


def wait_no_haste(game, timeout=60):
    """Wait until haste / coconut haste wear off. Returns the long buffs still showing (oil, smoothie...)."""
    start = time.monotonic()
    while True:
        buffs = speed_buffs(game)
        short = [b for b in buffs if "haste" in b and b != "haste+"]
        if not short:
            return buffs
        if time.monotonic() - start > timeout:
            CTRL.log("haste is still on after waiting; reading speed anyway")
            return buffs
        CTRL.set_status(f"Waiting for {', '.join(short)} to wear off")
        CTRL.sleep(2)

# ------------------------------------------------------------------ move speed from the settings menu
SPEED_RE = re.compile(r"(?:move(?:ment)?|walk)\s*-?\s*speed\W{0,4}\s*(\d{1,3}(?:[.,]\d+)?)", re.I)


def read_movespeed(game, max_scrolls=25):
    """Open the settings menu, scroll down until 'Movement Speed' shows, and read the number."""
    if not have_ocr():
        CTRL.log("tesseract isn't installed, can't read the settings menu")
        return None
    if not open_menu(game, "settingsmenu"):
        return None
    panel_x, panel_w = 0, 306                       # just the menu panel, not the game behind it
    y0 = game.yoff + 100
    try:
        game.io.scroll(40, 150, y0 + 200, gap=0.02)         # to the top
        CTRL.sleep(0.4)
        for i in range(max_scrolls):
            f = game.frame()
            panel = V.crop(f, panel_x, y0, panel_w, game.H - y0 - 40)[0]
            m = SPEED_RE.search(ocr(panel).replace("\n", " "))
            if m:
                v = float(m.group(1).replace(",", "."))
                if 10 <= v <= 200:
                    return v
            game.io.scroll(-3, 150, y0 + 200)
            CTRL.sleep(0.35)
        CTRL.log("didn't find Movement Speed in the settings menu")
        return None
    finally:
        close_menus(game)


def update_movespeed(game):
    """Wait for haste to wear off, then read move speed from the settings menu and save it.
    Long buffs (oil, smoothie, haste+, bear morph) are divided out instead of waited on."""
    CTRL.set_status("Checking move speed")
    game.reset()                       # at the hive: no haste tokens there, so haste runs out fast
    close_menus(game)
    long_buffs = wait_no_haste(game)
    v = read_movespeed(game)
    if v is None:
        return None
    if "bear morph" in long_buffs:
        v -= 4
    for label, mult in (("oil", 1.2), ("smoothie", 1.25), ("haste+", 2.0)):
        if label in long_buffs:
            v /= mult
    v = round(v, 2)
    SETTINGS["general"]["movespeed"] = v
    SETTINGS.save()
    CTRL.log(f"move speed from the settings menu: {v}" + (f" (corrected for {', '.join(long_buffs)})" if long_buffs else ""))
    return v

# ------------------------------------------------------------------ inventory (Natro's nm_InventorySearch)
def inventory_search(game, item, direction="down", max_scrolls=70, tol=10):
    """Open the item menu and scroll until `item` (an image name, e.g. 'PlasticPlanter') shows.
    Returns the (x, y) to drag the item from, or None."""
    if not open_menu(game, "itemmenu"):
        return None
    top = game.yoff + 150
    height = game.H - top
    game.io.scroll(100 if direction == "down" else -100, 30, game.yoff + 200, gap=0.01)
    CTRL.sleep(0.5)
    for _ in range(max_scrolls):
        area = V.crop(game.frame(), 0, top, 306, height)[0]
        hit = V.find(area, item, tol)
        if hit:
            return 30, top + hit[1] + 40
        game.io.scroll(-1 if direction == "down" else 1, 30, game.yoff + 200)
        CTRL.sleep(0.5)
    return None


def inventory_count(game, item, tol=10):
    """Find an item in the inventory and read the 'x123' count printed next to its icon (OCR)."""
    pos = inventory_search(game, item, tol=tol)
    if pos is None:
        return None
    x, y = pos
    strip = V.crop(game.frame(), 80, y - 40, 226, 80)[0]
    text = ocr(strip, psm=7)
    m = re.search(r"x\s*([\d,]+)", text)
    n = parse_number(m.group(1)) if m else parse_number(text)
    return int(n) if n is not None else None


def read_honey(game):
    """Honey total shown at the top centre of the screen."""
    f = game.frame()
    area = V.crop(f, game.W // 2 - 260, game.yoff, 240, 40)[0]
    return parse_number(ocr(area, psm=7))
