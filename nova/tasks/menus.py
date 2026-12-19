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
from ..settings import stat, SETTINGS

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


def ocr_words(img, scale=2.0):
    """Words tesseract finds, with where they are: [(text, x, y)] in img pixels (y = middle of the word)."""
    if not have_ocr() or img.size == 0:
        return []
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    if g.mean() < 128:
        g = 255 - g
    _, g = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    ok, png = cv2.imencode(".png", g)
    try:
        r = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "11", "tsv"], input=png.tobytes(),
                           capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = []
    for line in r.stdout.decode("utf-8", "replace").splitlines()[1:]:
        f = line.split("\t")
        if len(f) == 12 and f[11].strip() and f[10] not in ("-1",):
            x, y, w, h = (int(v) for v in f[6:10])
            out.append((f[11].strip(), (x + w / 2) / scale, (y + h / 2) / scale))
    return out


def read_inventory_page(game, names):
    """Item counts visible in the open inventory right now: {name: count}. Each item shows its name and
    'x123'; names are matched to `names` (OCR is forgiving), and the icon is used when the name is unclear."""
    import difflib
    from .. import items as catalog
    from ..ai import tokens
    top = game.yoff + 150
    f = game.frame()
    panel = V.crop(f, 0, top, 306, game.H - top)[0]
    found = {}
    # 1) by picture, like Natro (and the treat test): find the item's icon, read the "x123" beside it
    for name in names:
        img = _item_image(name)
        if not img:
            continue
        hit = V.find(panel, img, 10)
        if not hit:
            continue
        strip = V.crop(f, 80, top + hit[1], 226, 80)[0]
        m = re.search(r"x\s*([\d,\.]+[KkMmBb]?)", ocr(strip, psm=7))
        n = parse_number(m.group(1)) if m else None
        if n is not None:
            found[name] = int(n)
    if set(names) <= set(found):
        return found
    # 2) by reading names (items Nova has no picture of)
    words = ocr_words(panel)
    lower = {n.lower(): n for n in names}
    for text, x, y in words:
        m = re.fullmatch(r"[xX×]\s*([\d,\.]+[KkMmBb]?)", text)
        if not m:
            continue
        n = parse_number(m.group(1))
        if n is None:
            continue
        # the item's name is the text just above / left of its count, on the same item tile
        near = " ".join(t for t, tx, ty in words if -45 < ty - y < 8 and not re.fullmatch(r"[xX×].*\d.*", t))
        best = difflib.get_close_matches(near.lower(), list(lower), n=1, cutoff=0.6)
        name = lower[best[0]] if best else None
        if not name:                              # no readable name: compare the icon at the left of the row
            icon = panel[max(0, int(y) - 35):int(y) + 35, 0:75]
            key, _ = tokens.classify(icon, among=catalog.LOOT, threshold=0.45, margin=0.02)
            name = catalog.name(key) if key else None
            if name not in names:
                name = None
        if name:
            found[name] = int(n)
    return found


def _item_image(name):
    """The Natro inventory picture for an item name (e.g. 'Moon Charm' -> 'MoonCharm'), if Nova has it."""
    key = name.replace(" ", "").replace("-", "")
    return key if (V.NATRO / "bitmaps" / f"{key}.png").exists() else None


def scan_inventory(game, names, max_pages=40):
    """Scroll through the whole inventory once and read the counts of the items in `names`."""
    names = set(names)
    if not names or not open_menu(game, "itemmenu"):
        return {}
    CTRL.set_status("Checking your inventory")
    game.io.scroll(100, 30, game.yoff + 200, gap=0.01)          # back to the top
    CTRL.sleep(0.5)
    counts, last_page = {}, None
    for _ in range(max_pages):
        CTRL.check()
        counts.update(read_inventory_page(game, names))
        if names <= set(counts):
            break
        page = V.crop(game.frame(), 0, game.yoff + 150, 306, 200)[0]
        if last_page is not None and page.shape == last_page.shape and \
                float(np.mean(np.abs(page.astype(int) - last_page.astype(int)))) < 2:
            break                                                 # the list stopped moving: bottom
        last_page = page
        game.io.scroll(-4, 30, game.yoff + 200, gap=0.03)
        CTRL.sleep(0.4)
    if not counts:                        # nothing read at all: keep a picture so it can be fixed
        game.save_debug("inventory_unreadable")
    CTRL.log("inventory: " + (", ".join(f"{k} {v:,}" for k, v in sorted(counts.items())) or "none of the materials"))
    return counts


def read_honey(game):
    """Honey total shown at the top centre of the screen."""
    f = game.frame()
    area = V.crop(f, game.W // 2 - 260, game.yoff, 240, 40)[0]
    return parse_number(ocr(area, psm=7))


def claim_badge(game, words):
    """Open the badge menu, scroll to the badge whose name has `words` (e.g. ["clover"]), click it and press
    Claim. Returns True if a Claim button was pressed."""
    words = [w.lower() for w in words if w]
    if not words or not open_menu(game, "badgelist"):
        return False
    CTRL.set_status("Claiming a badge")
    top = game.yoff + 150
    game.io.scroll(100, 30, game.yoff + 200, gap=0.01)          # top of the list
    CTRL.sleep(0.5)
    last_page = None
    try:
        for _ in range(40):
            CTRL.check()
            f = game.frame()
            panel = V.crop(f, 0, top, 306, game.H - top)[0]
            seen = ocr_words(panel)
            for text, x, y in seen:
                line = " ".join(t.lower() for t, tx, ty in seen if abs(ty - y) < 10)
                if all(w in line for w in words):
                    game.io.click(int(x), int(top + y)); CTRL.sleep(0.8)
                    return _press_claim(game)
            page = panel[:200]
            if last_page is not None and float(np.mean(np.abs(page.astype(int) - last_page.astype(int)))) < 2:
                break                                                 # bottom of the list
            last_page = page
            game.io.scroll(-4, 30, game.yoff + 200, gap=0.03)
            CTRL.sleep(0.4)
        CTRL.log(f"couldn't find the {' '.join(words)} badge in the badge menu")
        return False
    finally:
        close_menus(game)


def _press_claim(game):
    """Click the Claim button the badge shows (found by reading the screen)."""
    for _ in range(3):
        for text, x, y in ocr_words(game.frame()):
            if text.lower().strip(".!:") in ("claim", "claim!"):
                game.io.click(int(x), int(y)); CTRL.sleep(0.8)
                CTRL.log("claimed a badge"); stat("badges")
                return True
        CTRL.sleep(0.5)
    CTRL.log("no Claim button on that badge (not earned yet?)")
    return False
