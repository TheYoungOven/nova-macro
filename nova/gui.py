"""Nova Macro window (GTK4 + libadwaita)."""
import sys

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk

from . import __version__
from .core.control import CTRL
from .settings import SETTINGS, STATE, FIELDS, PATTERNS, COLLECTIBLES, BEESMAS, BUGS, FIELD_DEFAULTS

CSS = b"""
.nova-hero { padding: 18px 22px; border-radius: 16px;
             background: linear-gradient(135deg, alpha(#f5b324, 0.28), alpha(#f5b324, 0.06)); }
.nova-hero-icon { font-size: 40px; }
.nova-status { font-size: 1.3em; font-weight: 800; }
.nova-hint { opacity: 0.72; }
.nova-honey-card { padding: 14px 18px; border-radius: 14px; }
.nova-honey { font-size: 2em; font-weight: 800; color: #c98a00; }
.nova-honey-total { opacity: 0.75; font-weight: 600; }
.nova-chip { padding: 6px 12px; border-radius: 999px; background: alpha(currentColor, 0.07); font-weight: 600; }
.nova-big { padding: 10px 22px; font-weight: bold; }
.nova-nav { background: none; }
.nova-nav row { padding: 9px 12px; margin: 1px 6px; border-radius: 10px; }
.nova-nav-emoji { font-size: 1.15em; }
.nova-section { font-weight: 700; opacity: 0.6; font-size: 0.85em; }
.nova-log { font-family: monospace; font-size: 0.9em; padding: 8px; }
"""


# ---------------------------------------------------------------- icons
TOKEN_ICONS = {"bubble": "🫧", "red": "🔴", "blue": "🔵", "yellow": "🟡", "white": "⚪", "green": "🟢",
               "purple": "🟣", "pink": "🩷"}
TOKEN_HINTS = {"bubble": "Pop for pollen", "red": "Rage, Red Boost, strawberries...", "blue": "Blue Boost, blueberries...",
               "yellow": "Honey, Haste, sunflower seeds...", "white": "White Boost, Melody, Focus...",
               "green": "Inspire, Baby Love, treats...", "purple": "Purple potions, Token Link...",
               "pink": "Pink balloons and event tokens"}
COLLECT_ICONS = {"clock": "⏰", "honeydis": "🍯", "treatdis": "🍪", "blueberrydis": "🫐", "strawberrydis": "🍓",
                 "coconutdis": "🥥", "gluedis": "🧴", "royaljellydis": "👑", "antpass": "🐜", "robopass": "🤖",
                 "honeystorm": "⛈️", "stickerprinter": "🖨️", "WindShrine": "🌬️", "stockings": "🧦", "wreath": "🎄",
                 "feast": "🍗", "gingerbread": "🏠", "snowmachine": "❄️", "candles": "🕯️", "samovar": "🫖",
                 "lidart": "🎨", "gummybeacon": "🍬"}
GIVER_ICONS = {"black": "🐻", "brown": "🐻", "polar": "🐻‍❄️", "panda": "🐼", "science": "🔬", "mother": "💐",
               "spirit": "👻", "dapper": "🎩", "gummy": "🍬", "bucko": "💙", "riley": "❤️", "honey": "🍯",
               "onett": "⭐", "stickbug": "🦗", "beebear": "🐝"}
BUG_ICONS = {"ladybugs": "🐞", "rhinobeetles": "🪲", "spider": "🕷️", "mantis": "🦗", "scorpions": "🦂", "werewolf": "🐺"}


def emoji_prefix(row, emoji):
    lab = Gtk.Label(label=emoji)
    lab.add_css_class("nova-nav-emoji")
    row.add_prefix(lab)
    return row


# ---------------------------------------------------------------- settings-bound rows
def _save():
    SETTINGS.save()


def switch_row(title, d, key, subtitle=None):
    row = Adw.SwitchRow(title=title, subtitle=subtitle or "")
    row.set_active(bool(d.get(key)))
    row.connect("notify::active", lambda r, _p: (d.__setitem__(key, r.get_active()), _save()))
    return row


def spin_row(title, d, key, lo, hi, step=1, digits=0, subtitle=None, cast=float):
    adj = Gtk.Adjustment(lower=lo, upper=hi, step_increment=step, page_increment=step * 10, value=float(d.get(key, lo)))
    row = Adw.SpinRow(title=title, subtitle=subtitle or "", adjustment=adj, digits=digits)
    row.connect("notify::value", lambda r, _p: (d.__setitem__(key, cast(r.get_value()) if digits == 0 and cast is int else round(r.get_value(), digits)), _save()))
    return row


def combo_row(title, d, key, options, subtitle=None, labels=None):
    model = Gtk.StringList.new(labels or options)
    row = Adw.ComboRow(title=title, subtitle=subtitle or "", model=model)
    try:
        row.set_selected(options.index(d.get(key)))
    except ValueError:
        row.set_selected(0)
    row.connect("notify::selected", lambda r, _p: (d.__setitem__(key, options[r.get_selected()]), _save()))
    return row


def entry_row(title, d, key):
    row = Adw.EntryRow(title=title)
    row.set_text(str(d.get(key, "")))
    row.connect("changed", lambda r: (d.__setitem__(key, r.get_text()), _save()))
    return row


def _every(seconds):
    """Human cooldown text: 45 min, 1 h, 1 h 30 min, 22 h."""
    m = int(round(seconds / 60))
    h, m = divmod(m, 60)
    return " ".join(x for x in (f"{h} h" if h else "", f"{m} min" if m else "") if x) or "1 min"


def order_rows(items, labels=None, ignore=None, icons=None, hints=None):
    """Rows for a priority list (first = most wanted) with up/down buttons and an optional on/off switch.
    Edits `items` (and `ignore`) in place."""
    rows = []
    labels = labels or {}

    def rebuild():
        for i, (row, key) in enumerate(zip(rows, list(items))):
            row.set_title(f"{i + 1}. {labels.get(key, key)}")
            row.set_subtitle((hints or {}).get(key, ""))
            if getattr(row, "_icon", None) and icons:
                row._icon.set_label(icons.get(key, ""))
            row._key = key
    for key in list(items):
        row = Adw.ActionRow()
        if icons and key in icons:
            row._icon = Gtk.Label(label=icons[key]); row._icon.add_css_class("nova-nav-emoji")
            row.add_prefix(row._icon)
        up = Gtk.Button(icon_name="go-up-symbolic", valign=Gtk.Align.CENTER)
        down = Gtk.Button(icon_name="go-down-symbolic", valign=Gtk.Align.CENTER)
        for b in (up, down):
            b.add_css_class("flat")

        def move(_b, row=row, d=-1):
            i = items.index(row._key); j = i + d
            if 0 <= j < len(items):
                items[i], items[j] = items[j], items[i]
                if switches:
                    a, b = switches[i].get_active(), switches[j].get_active()
                    switches[i]._lock = switches[j]._lock = True
                    switches[i].set_active(b); switches[j].set_active(a)
                    switches[i]._lock = switches[j]._lock = False
                rebuild(); _save()
        up.connect("clicked", lambda b, r=row: move(b, r, -1))
        down.connect("clicked", lambda b, r=row: move(b, r, 1))
        row.add_suffix(up); row.add_suffix(down)
        rows.append(row)
    switches = []
    if ignore is not None:
        for row, key in zip(rows, items):
            sw = Gtk.Switch(valign=Gtk.Align.CENTER, active=key not in ignore, tooltip_text="Chase these")
            sw._lock = False
            sw._row = row

            def flip(w, _p):
                if w._lock:
                    return
                k = w._row._key
                if w.get_active() and k in ignore:
                    ignore.remove(k)
                elif not w.get_active() and k not in ignore:
                    ignore.append(k)
                _save()
            sw.connect("notify::active", flip)
            row.add_prefix(sw); switches.append(sw)
    rebuild()
    return rows


def group(title, description=None, *rows):
    g = Adw.PreferencesGroup(title=title, description=description or "")
    for r in rows:
        g.add(r)
    return g


def page(*groups):
    p = Adw.PreferencesPage()
    for g in groups:
        p.add(g)
    return p


# ---------------------------------------------------------------- window
class NovaWindow(Adw.ApplicationWindow):
    PAGES = [("home", "Home", "🏠"), ("gather", "Gather", "🌻"), ("ai", "AI tokens", "✨"), ("collect", "Collect", "🎁"),
             ("boost", "Boost and bosses", "🚀"), ("bugs", "Bugs", "🐞"), ("quests", "Quests", "📜"),
             ("sprouts", "Sprouts", "🌱"), ("planters", "Planters", "🪴"), ("crafting", "Crafting", "🔨"),
             ("vicious", "Vicious Bee", "🐝"), ("settings", "Settings", "⚙️")]

    def __init__(self, app, engine):
        super().__init__(application=app, title="Nova Macro", default_width=1000, default_height=760)
        self.engine = engine
        header = Adw.HeaderBar()
        header.pack_start(self.preset_controls())
        menu = Gio.Menu()
        menu.append("Save config to a file…", "win.export")
        menu.append("Load config from a file…", "win.import")
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, tooltip_text="Config files"))
        for name, fn in (("export", self.export_config), ("import", self.import_config)):
            act = Gio.SimpleAction.new(name, None); act.connect("activate", lambda *_a, fn=fn: fn()); self.add_action(act)
        self.body = Gtk.Box(vexpand=True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(header); box.append(self.body)
        self.set_content(box)
        self.status = Gtk.Label(label="Ready when you are", xalign=0, wrap=True)
        self.status.add_css_class("nova-status")
        self.log_buf = Gtk.TextBuffer()
        self.build()

        CTRL.listeners.append(lambda line: GLib.idle_add(self.add_log, line))
        CTRL.status_listeners.append(lambda st: GLib.idle_add(self.status.set_label, st))
        engine.on_state.append(lambda running, paused: GLib.idle_add(self.update_buttons, running, paused))
        GLib.timeout_add_seconds(3, self.refresh_stats)

    def build(self, show=None):
        """(Re)build every page from the current settings (after loading a preset or a file)."""
        child = self.body.get_first_child()
        while child:
            nxt = child.get_next_sibling(); self.body.remove(child); child = nxt
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, hexpand=True)
        nav = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        nav.add_css_class("navigation-sidebar"); nav.add_css_class("nova-nav")
        self._nav_rows = {}
        for key, title, emoji in self.PAGES:
            self.stack.add_titled(getattr(self, f"{key}_page")(), key, title)
            box = Gtk.Box(spacing=12)
            icon = Gtk.Label(label=emoji); icon.add_css_class("nova-nav-emoji")
            box.append(icon); box.append(Gtk.Label(label=title, xalign=0))
            row = Gtk.ListBoxRow(child=box); row._key = key
            nav.append(row); self._nav_rows[key] = row
        nav.connect("row-selected", lambda _l, r: r and self.stack.set_visible_child_name(r._key))
        self.stack.connect("notify::visible-child-name",
                           lambda st, _p: nav.select_row(self._nav_rows.get(st.get_visible_child_name())))
        side = Gtk.ScrolledWindow(child=nav, width_request=210, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.body.append(side); self.body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self.body.append(self.stack)
        nav.select_row(self._nav_rows[show or "home"])
        if show:
            self.stack.set_visible_child_name(show)
        if self.engine:
            self.update_buttons(self.engine.running, False)

    # --- presets / config files
    def preset_controls(self):
        from . import profiles
        box = Gtk.Box(spacing=6)
        self.preset_model = Gtk.StringList.new(["(no preset)"] + profiles.names())
        self.preset_dd = Gtk.DropDown(model=self.preset_model, tooltip_text="Switch preset")
        active = SETTINGS.data.get("active_preset")
        names = profiles.names()
        if active in names:
            self.preset_dd.set_selected(names.index(active) + 1)
        self.preset_dd.connect("notify::selected", self.on_preset)
        save = Gtk.Button(icon_name="document-save-symbolic", tooltip_text="Save current settings as a preset")
        save.connect("clicked", lambda *_: self.save_preset_dialog())
        delete = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="Delete the selected preset")
        delete.connect("clicked", lambda *_: self.delete_preset())
        for w in (Gtk.Label(label="Preset"), self.preset_dd, save, delete):
            box.append(w)
        return box

    def refresh_presets(self, select=None):
        from . import profiles
        names = profiles.names()
        self._preset_busy = True
        self.preset_model.splice(0, self.preset_model.get_n_items(), ["(no preset)"] + names)
        self.preset_dd.set_selected(names.index(select) + 1 if select in names else 0)
        self._preset_busy = False

    def on_preset(self, dd, _p):
        from . import profiles
        if getattr(self, "_preset_busy", False) or dd.get_selected() == 0:
            return
        if self.engine.running:
            self.toast("Stop the macro before switching presets"); return
        name = self.preset_model.get_string(dd.get_selected())
        profiles.load_preset(name)
        self.build(show=self.stack.get_visible_child_name())
        CTRL.log(f"switched to preset '{name}'")

    def save_preset_dialog(self):
        from . import profiles
        dlg = Adw.AlertDialog(heading="Save preset", body="Saves everything except move speed, hive slot and Discord ID.")
        entry = Gtk.Entry(placeholder_text="Preset name, e.g. Blue Flower quests",
                          text=SETTINGS.data.get("active_preset") or "")
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel"); dlg.add_response("save", "Save")
        dlg.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)

        def done(d, resp):
            if resp == "save":
                try:
                    name = profiles.save_preset(entry.get_text())
                    self.refresh_presets(name); CTRL.log(f"saved preset '{name}'")
                except ValueError as ex:
                    self.toast(str(ex))
        dlg.connect("response", done)
        dlg.present(self)

    def delete_preset(self):
        from . import profiles
        i = self.preset_dd.get_selected()
        if i == 0:
            return
        name = self.preset_model.get_string(i)
        profiles.delete_preset(name)
        self.refresh_presets(); CTRL.log(f"deleted preset '{name}'")

    def export_config(self):
        from . import profiles
        fd = Gtk.FileDialog(title="Save Nova config", initial_name="nova-config.json")

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            profiles.export_file(f.get_path()); CTRL.log(f"saved config to {f.get_path()}")
        fd.save(self, None, done)

    def import_config(self):
        from . import profiles
        if self.engine.running:
            self.toast("Stop the macro before loading a config"); return
        fd = Gtk.FileDialog(title="Load Nova config")

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            try:
                profiles.import_file(f.get_path())
            except (ValueError, OSError) as ex:
                self.toast(str(ex)); return
            self.build(show=self.stack.get_visible_child_name())
            CTRL.log(f"loaded config from {f.get_path()}")
        fd.open(self, None, done)

    def toast(self, text):
        dlg = Adw.AlertDialog(heading=text)
        dlg.add_response("ok", "OK"); dlg.present(self)

    # --- home
    def home_page(self):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=18, margin_bottom=18,
                        margin_start=18, margin_end=18)
        # status card
        hero = Gtk.Box(spacing=16); hero.add_css_class("nova-hero")
        logo = Gtk.Image(icon_name="io.github.novamacro.Nova", pixel_size=56)
        if not Gtk.IconTheme.get_for_display(self.get_display()).has_icon("io.github.novamacro.Nova"):
            logo = Gtk.Label(label="🐝"); logo.add_css_class("nova-hero-icon")
        hero.append(logo)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER, hexpand=True)
        if self.status.get_parent():
            self.status.unparent()
        text.append(self.status)
        hint = Gtk.Label(label="F1 start · F2 pause · F3 stop - Nova opens Sober or switches to it by itself.",
                         xalign=0, wrap=True)
        hint.add_css_class("nova-hint")
        text.append(hint)
        hero.append(text)
        outer.append(hero)

        buttons = Gtk.Box(spacing=10)

        def big(label, icon, css, fn, sensitive=True):
            b = Gtk.Button(child=Adw.ButtonContent(label=label, icon_name=icon), sensitive=sensitive)
            b.add_css_class("nova-big"); css and b.add_css_class(css)
            b.connect("clicked", lambda *_: fn())
            buttons.append(b)
            return b
        self.start_btn = big("Start (F1)", "media-playback-start-symbolic", "suggested-action", lambda: self.engine.start())
        self.pause_btn = big("Pause (F2)", "media-playback-pause-symbolic", None, lambda: self.engine.toggle_pause(), False)
        self.stop_btn = big("Stop (F3)", "media-playback-stop-symbolic", "destructive-action", lambda: self.engine.stop(), False)
        outer.append(buttons)

        # honey card
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2); card.add_css_class("card")
        card.add_css_class("nova-honey-card")
        title = Gtk.Label(label="🍯  Honey this session", xalign=0); title.add_css_class("nova-section")
        self.honey_label = Gtk.Label(label="-", xalign=0); self.honey_label.add_css_class("nova-honey")
        self.honey_total = Gtk.Label(label="Nova reads your honey when it starts and after every trip to the hive.",
                                     xalign=0, wrap=True)
        self.honey_total.add_css_class("nova-honey-total")
        for w in (title, self.honey_label, self.honey_total):
            card.append(w)
        outer.append(card)

        # stat chips
        self.chips = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=8,
                                 column_spacing=8, row_spacing=8, homogeneous=False)
        outer.append(self.chips)
        self.refresh_stats()

        act = Gtk.Label(label="Activity", xalign=0); act.add_css_class("nova-section")
        outer.append(act)
        view = Gtk.TextView(buffer=self.log_buf, editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        view.add_css_class("nova-log")
        self.log_view = view
        scroll = Gtk.ScrolledWindow(vexpand=True, child=view)
        scroll.add_css_class("card")
        outer.append(scroll)
        return outer

    def add_log(self, line):
        end = self.log_buf.get_end_iter()
        self.log_buf.insert(end, line + "\n")
        if self.log_buf.get_line_count() > 800:
            start = self.log_buf.get_start_iter()
            cut = self.log_buf.get_iter_at_line(200)[1] if isinstance(self.log_buf.get_iter_at_line(200), tuple) else self.log_buf.get_iter_at_line(200)
            self.log_buf.delete(start, cut)
        self.log_view.scroll_to_mark(self.log_buf.get_insert(), 0, False, 0, 0)
        return False

    def refresh_stats(self):
        from . import honey
        if not getattr(self, "chips", None):
            return True
        s = STATE["stats"]
        if honey.SESSION["now"] is not None:
            self.honey_label.set_label("+" + honey.short(honey.made()))
            self.honey_total.set_label(f"{honey.short(honey.SESSION['now'])} total honey "
                                       f"({honey.SESSION['now']:,})")
        speed = SETTINGS["general"]["movespeed"]
        chips = [("🍯", "Honey trips", s.get("honey_trips", 0)), ("🐞", "Bugs", s.get("bugs", 0)),
                 ("🐝", "Vicious Bees", s.get("vicious", 0)), ("👑", "Bosses", s.get("bosses", 0)),
                 ("🐜", "Ant Challenges", s.get("ant_challenges", 0)), ("📜", "Quests", s.get("quests", 0)),
                 ("🌱", "Sprouts", s.get("sprouts", 0)), ("🌐", "Servers", s.get("servers", 0)),
                 ("👟", "Move speed", f"{speed:g}")]
        child = self.chips.get_first_child()
        while child:
            nxt = child.get_next_sibling(); self.chips.remove(child); child = nxt
        for emoji, name, value in chips:
            lab = Gtk.Label(label=f"{emoji}  {name}  {value}")
            lab.add_css_class("nova-chip")
            self.chips.append(lab)
        return True

    def update_buttons(self, running, paused):
        self.start_btn.set_sensitive(not running)
        self.pause_btn.set_sensitive(running)
        self.stop_btn.set_sensitive(running)
        self.pause_btn.set_label("Resume (F2)" if paused else "Pause (F2)")
        return False

    # --- gather
    def gather_page(self):
        gs = SETTINGS["gather"]
        groups = [group("Gathering", "Nova rotates through the enabled fields, converting honey between trips.",
                        switch_row("Gather honey", gs, "enabled"),
                        combo_row("Your sprinkler", gs, "sprinkler", ["None", "Basic", "Silver", "Golden", "Diamond", "Supreme"],
                                  subtitle="Put it in hotbar slot 1. Basic/Supreme: 1 placed · Silver: 2 · Golden: 3 · Diamond: 4 (spread out like Natro)"))]
        for i, f in enumerate(gs["fields"]):
            exp = Adw.ExpanderRow(title=f"Field {i + 1}", subtitle=f["name"], show_enable_switch=True)
            exp.set_enable_expansion(bool(f.get("enabled")))
            exp.connect("notify::enable-expansion", lambda r, _p, f=f: (f.__setitem__("enabled", r.get_enable_expansion()), _save()))
            name_row = combo_row("Field", f, "name", FIELDS)

            def on_field(r, _p, f=f, exp=exp):
                defaults = FIELD_DEFAULTS[f["name"]]
                f.update({k: v for k, v in defaults.items()})
                exp.set_subtitle(f["name"]); _save()
            name_row.connect("notify::selected", on_field)
            for row in (name_row,
                        combo_row("Pattern", f, "pattern", PATTERNS),
                        combo_row("Pattern size", f, "size", ["XS", "S", "M", "L", "XL"]),
                        spin_row("Pattern width", f, "width", 1, 9, cast=int),
                        spin_row("Go back at backpack %", f, "percent", 10, 100, step=5, cast=int),
                        spin_row("Max minutes per trip", f, "gathertime", 1, 120, cast=int),
                        combo_row("Return to hive by", f, "convert", ["Walk", "Reset"]),
                        combo_row("Sprinkler spot", f, "sprinkler", ["Center", "Upper Left", "Upper", "Upper Right", "Right", "Lower Right", "Lower", "Lower Left", "Left"]),
                        spin_row("Sprinkler distance", f, "distance", 1, 10, cast=int),
                        combo_row("Turn camera", f, "camera", ["None", "Left", "Right"]),
                        spin_row("Camera turns (45° each)", f, "turns", 0, 4, cast=int),
                        switch_row("Invert forward/back", f, "invertFB"),
                        switch_row("Invert left/right", f, "invertLR"),
                        switch_row("Drift correction (needs a saturator sprinkler)", f, "drift")):
                exp.add_row(row)
            groups.append(group("", None, exp))
        return page(*groups)

    # --- collect
    def collect_page(self):
        c = SETTINGS["collect"]

        def rows(keys):
            return [emoji_prefix(switch_row(COLLECTIBLES[k][2].replace(" (Beesmas)", ""), c, k,
                                            subtitle="every " + _every(COLLECTIBLES[k][1])), COLLECT_ICONS.get(k, "📦"))
                    for k in keys]
        groups = [group("Collectibles and dispensers", "Nova walks to each one when its cooldown is up and presses E.",
                        *rows([k for k in COLLECTIBLES if k not in BEESMAS])),
                  group("Ant Challenge", "Ant quests (\"defeat ants\") always play it; this is for doing it on its own.",
                        switch_row("Play the Ant Challenge with each Ant Pass", c, "ant_challenge",
                                   subtitle="Needs the Ant Pass Dispenser on. Puts down your sprinkler (slot 1), "
                                            "attacks until it ends, keeps your old amulet"))]
        if SETTINGS["general"].get("beesmas"):
            groups.append(group("Beesmas", "Event items. Turn Beesmas off in Settings when the event ends.",
                                *rows([k for k in COLLECTIBLES if k in BEESMAS])))
        return page(*groups)

    # --- bugs
    def bugs_page(self):
        b = SETTINGS["bugs"]
        chosen = b.setdefault("fields", {})
        rows = [switch_row("Bug runs", b, "enabled"),
                switch_row("Collect loot after kills", b, "loot"),
                spin_row("Gather in each field after the kill (seconds)", b, "gather_seconds", 0, 600, step=15, cast=int,
                         subtitle="0 = leave right away")]
        mob_rows = []
        for key, (fields, resp, mb, label) in BUGS.items():
            every = _every(resp * (0.85 if SETTINGS["general"].get("gifted_vicious") else 1))
            exp = Adw.ExpanderRow(title=label, subtitle=f"every {every}" + (f" · needs {mb}+ bees" if mb else ""),
                                  show_enable_switch=True, enable_expansion=bool(b.get(key)))
            emoji_prefix(exp, BUG_ICONS.get(key, "🐛"))
            exp.connect("notify::enable-expansion", lambda r, _p, k=key: (b.__setitem__(k, r.get_enable_expansion()), _save()))
            picked = chosen.setdefault(key, list(fields))
            for field in fields:
                fr = Adw.SwitchRow(title=field)
                fr.set_active(field in picked)

                def toggled(r, _p, k=key, fld=field):
                    lst = chosen.setdefault(k, [])
                    if r.get_active() and fld not in lst:
                        lst.append(fld)
                    elif not r.get_active() and fld in lst:
                        lst.remove(fld)
                    _save()
                fr.connect("notify::active", toggled)
                exp.add_row(fr)
            mob_rows.append(exp)
        return page(group("Bug runs", "Finds monsters by their health bars and lets your bees fight them.", *rows),
                    group("Monsters", "Switch on the ones to hunt; open one to pick its fields.", *mob_rows))

    # --- planters
    def planters_page(self):
        from . import planner
        p = SETTINGS["planters"]
        groups = [group("Planters", "Nova harvests and replants on a timer. With a planter picked, it takes it from your "
                        "inventory (like Natro); otherwise it uses the hotbar slot.",
                        switch_row("Manage planters", p, "enabled"))]
        # generator
        owned_rows = []
        for name in planner.PLANTERS:
            row = Adw.SwitchRow(title=planner.pretty(name))
            row.set_active(name in p["owned"])

            def toggled(r, _p, name=name):
                if r.get_active() and name not in p["owned"]:
                    p["owned"].append(name)
                elif not r.get_active() and name in p["owned"]:
                    p["owned"].remove(name)
                _save()
            row.connect("notify::active", toggled)
            owned_rows.append(row)
        result_label = Gtk.Label(xalign=0, wrap=True, selectable=True, margin_top=6, margin_bottom=6,
                                 margin_start=12, margin_end=12, label="Pick your planters and nectars, then Generate.")
        result_label.add_css_class("nova-log")
        state = {}
        gen_btn = Gtk.Button(label="Generate schedule", valign=Gtk.Align.CENTER)
        use_btn = Gtk.Button(label="Use it", valign=Gtk.Align.CENTER, sensitive=False)
        use_btn.add_css_class("suggested-action")
        p.setdefault("slot_count", 3)

        def generate(*_):
            state["r"] = planner.generate(p["owned"], p["nectar_priority"], p["slot_count"], p["harvest_every"] or None)
            result_label.set_label(planner.describe(state["r"]) or "Nothing to plant.")
            use_btn.set_sensitive(bool(state["r"]["timeline"]))

        def use(*_):
            slots = planner.to_settings(state["r"])
            p["slots"] = slots + [dict(enabled=False, hotbar=3 + i, planter="", field="Sunflower", hours=4.0)
                                  for i in range(len(slots), 3)]
            p["enabled"] = True
            _save()
            CTRL.log("planter schedule applied")
            self.build(show="planters")
        gen_btn.connect("clicked", generate); use_btn.connect("clicked", use)
        gen_row = Adw.ActionRow(title="Schedule generator", subtitle="Best owned planter per field, rotating fields each cycle")
        gen_row.add_suffix(gen_btn); gen_row.add_suffix(use_btn)
        groups.append(group("Schedule generator", None,
                            spin_row("Planter slots", p, "slot_count", 1, 3, cast=int),
                            spin_row("Harvest at most every (hours, 0 = full growth)", p, "harvest_every", 0, 24, step=0.5, digits=1),
                            gen_row))
        groups.append(group("Nectar priority", "Top = most wanted.", *order_rows(p["nectar_priority"])))
        groups.append(group("Planters you own", None, *owned_rows))
        groups.append(group("Generated schedule", None, result_label))
        for i, slot in enumerate(p["slots"]):
            label = (planner.pretty(slot["planter"]) + " · " if slot.get("planter") else "") + slot["field"]
            exp = Adw.ExpanderRow(title=f"Planter slot {i + 1}", subtitle=label, show_enable_switch=True)
            exp.set_enable_expansion(bool(slot["enabled"]))
            exp.connect("notify::enable-expansion", lambda r, _p, s=slot: (s.__setitem__("enabled", r.get_enable_expansion()), _save()))
            fr = combo_row("Field", slot, "field", FIELDS)
            fr.connect("notify::selected", lambda r, _p, e=exp, s=slot: e.set_subtitle(s["field"]))
            slot.setdefault("planter", "")
            for row in (fr, combo_row("Planter", slot, "planter", [""] + planner.PLANTERS,
                                      labels=["(use hotbar slot)"] + [planner.pretty(x) for x in planner.PLANTERS]),
                        spin_row("Hotbar slot (if no planter picked)", slot, "hotbar", 0, 7, cast=int),
                        spin_row("Harvest after (hours)", slot, "hours", 0.5, 24, step=0.5, digits=1)):
                exp.add_row(row)
            if slot.get("rotation"):
                exp.add_row(Adw.ActionRow(title="Rotation", subtitle=" → ".join(e["field"] for e in slot["rotation"])))
            groups.append(group("", None, exp))
        return page(*groups)

    # --- vicious
    def vicious_page(self):
        v = SETTINGS["vicious"]
        hop = Gtk.Button(label="Start Vicious Bee server hop", valign=Gtk.Align.CENTER)
        hop.connect("clicked", lambda *_: self.engine.start("vicious_hop"))
        hop_row = Adw.ActionRow(title="Hop right now", subtitle="Joins random servers until one is at night, hunts, repeats")
        hop_row.add_suffix(hop)
        field_rows = []
        for field in ["Pepper", "Mountain Top", "Rose", "Cactus", "Spider", "Clover"]:
            row = Adw.SwitchRow(title=field)
            row.set_active(field in v["fields"])

            def toggled(r, _p, field=field):
                if r.get_active() and field not in v["fields"]:
                    v["fields"].append(field)
                elif not r.get_active() and field in v["fields"]:
                    v["fields"].remove(field)
                _save()
            row.connect("notify::active", toggled)
            field_rows.append(row)
        return page(
            group("Vicious Bee", "Watches chat for the Vicious Bee messages, like Natro.",
                  switch_row("Hunt the Vicious Bee at night", v, "enabled"),
                  switch_row("Server hop for night", v, "server_hop", subtitle="Instead of gathering, keep hopping public servers"),
                  spin_row("Wait after the kill (seconds)", v, "after_kill_wait", 0, 60, cast=int),
                  hop_row),
            group("Fields to search", "Fields that need more bees than you have are skipped.", *field_rows))

    # --- AI
    def ai_page(self):
        from .ai.tokenwalk import PATTERN_NAME
        a = SETTINGS["ai"]
        labels = {"bubble": "Bubbles", "red": "Red tokens", "blue": "Blue tokens", "yellow": "Yellow / honey tokens",
                  "white": "White tokens", "green": "Green tokens", "purple": "Purple tokens", "pink": "Pink tokens"}
        return page(
            group("Nova AI", "Nova's own vision features.",
                  switch_row("Smart token pickup", a, "token_pickup",
                             subtitle="With normal patterns: grabs tokens and bubbles near you between pattern loops"),
                  switch_row("Smart navigation", a, "smart_nav",
                             subtitle="Notices when a path went wrong (wrong view, or no pollen coming in) and re-walks it")),
            group("Token priority", f"Used by the \"{PATTERN_NAME}\" pattern (pick it as a field's pattern in Gather). "
                  "Instead of a fixed path it keeps chasing the best token it can see, without leaving the field. "
                  "Top of the list = most wanted. Nova tells tokens apart by colour for now.",
                  *order_rows(a["token_priority"], labels, ignore=a["token_ignore"], icons=TOKEN_ICONS, hints=TOKEN_HINTS)))

    # --- boosters, Commando, Mondo, Memory Match
    def boost_page(self):
        from .tasks.extras import BOOSTERS, MM_GAMES
        b, c, m, mm = SETTINGS["boost"], SETTINGS["commando"], SETTINGS["mondo"], SETTINGS["memory_match"]
        return page(
            group("Field boosters", "Uses each booster whenever its 45-minute cooldown is up.",
                  *[switch_row(label, b, key) for key, label in BOOSTERS.items()]),
            group("Boosted field", "After using a booster, Nova reads which field got boosted from your buff bar.",
                  switch_row("Gather in the boosted field", b, "chase",
                             subtitle="For the 15 minutes the boost lasts, instead of your normal fields"),
                  self._chase_fields_row(b)),
            group("Commando Chick", "Walks into the Commando tunnel and fights the chick (Natro's route).",
                  switch_row("Commando check", c, "enabled"),
                  spin_row("Check every (minutes)", c, "minutes", 10, 120, step=5, cast=int),
                  spin_row("Give up after (minutes)", c, "max_fight_minutes", 1, 30, cast=int)),
            group("Mondo Chick", "Mondo spawns on Mountain Top in the first 15 minutes of every hour.",
                  switch_row("Mondo check", m, "enabled"),
                  combo_row("What to do", m, "action", ["Kill", "Buff"], labels=["Kill it", "Just stand there for the buff"]),
                  spin_row("Buff time (seconds)", m, "buff_seconds", 30, 600, step=10, cast=int),
                  switch_row("Collect loot after the kill", m, "loot")),
            group("Memory Match", "Plays Memory Match when it's off cooldown: remembers every tile it flips and matches known pairs first.",
                  *[switch_row(label, mm, key, subtitle=f"every {cd // 3600} h") for key, (label, cd) in MM_GAMES.items()]))

    def _beesmas_row(self, g):
        row = switch_row("Beesmas event", g, "beesmas",
                         subtitle="Shows the Beesmas collectibles (stockings, feast, wreath...) in Collect")
        row.connect("notify::active", lambda *_a: GLib.idle_add(lambda: self.build(show=self.stack.get_visible_child_name())))
        return row

    def _chase_fields_row(self, b):
        from .tasks.extras import BOOSTER_FIELDS
        exp = Adw.ExpanderRow(title="Only these fields", subtitle="None picked = any field a booster boosts")
        picked = b.setdefault("chase_fields", [])
        for booster, fields in BOOSTER_FIELDS.items():
            for field in fields:
                r = Adw.SwitchRow(title=field, subtitle=f"{booster.title()} booster")
                r.set_active(field in picked)

                def toggled(row, _p, fld=field):
                    if row.get_active() and fld not in picked:
                        picked.append(fld)
                    elif not row.get_active() and fld in picked:
                        picked.remove(fld)
                    _save()
                r.connect("notify::active", toggled)
                exp.add_row(r)
        return exp

    # --- quests
    def quests_page(self):
        from .tasks.quests import GIVERS, load_rules
        from .tasks import routes
        q = SETTINGS["quests"]
        giver_rows = []
        for key in q["order"]:
            if key not in GIVERS:
                continue
            name, path = GIVERS[key]
            row = Adw.SwitchRow(title=name)
            emoji_prefix(row, GIVER_ICONS.get(key, "🗣️"))
            row.set_active(bool(q["givers"].get(key)))
            row.connect("notify::active", lambda r, _p, k=key: (q["givers"].__setitem__(k, r.get_active()), _save()))
            if path:
                row.set_subtitle("Route from Natro")
            else:
                row.set_subtitle("Taught route ✓" if routes.exists(f"giver_{key}") else "Needs a route: press Teach, then in Roblox F4 to start and F5 at the E prompt")
                teach = Gtk.Button(label="Teach", valign=Gtk.Align.CENTER)
                teach.connect("clicked", lambda *_a, k=key: self.engine.start("teach_route", f"giver_{k}"))
                row.add_prefix(teach)
            giver_rows.append(row)
        unlock_rows = []
        unlocks = STATE.data.setdefault("unlocks", {})
        for r in load_rules():
            for req in r.get("requires", []):
                name = req["have"]
                row = Adw.SwitchRow(title=f"I have: {name}", subtitle=r.get("note", ""))
                row.set_active(bool(unlocks.get(name)))
                from .tasks.quests import set_unlock
                row.connect("notify::active", lambda w, _p, n=name: set_unlock(n, w.get_active()))
                unlock_rows.append(row)
        log = STATE.data.get("quest_log") or {}
        log_text = "\n".join(f"{GIVERS.get(k, (k,))[0]}:\n  " + "\n  ".join(v) for k, v in log.items()) or "Nova hasn't read your quest log yet."
        log_label = Gtk.Label(label=log_text, xalign=0, wrap=True, selectable=True, margin_top=6, margin_bottom=6,
                              margin_start=12, margin_end=12)
        log_label.add_css_class("nova-log")
        can = Adw.ExpanderRow(title="What Nova can do on its own", subtitle="Open to see the list")
        for line in ("🌻 Collect pollen, goo and tokens in a field or of a colour",
                     "🐞 Defeat ladybugs, rhino beetles, spiders, mantises, scorpions, werewolves",
                     "🐜 Defeat ants (plays the Ant Challenge)",
                     "🐝 Vicious Bee, Commando Chick and Mondo Chick",
                     "🚀 Use field boosters", "🧠 Memory Match", "🎁 Use dispensers and the Wealth Clock",
                     "🌬️ Donate to the Wind Shrine", "🗣️ Talk to quest givers and hand quests in",
                     "🔓 Do another giver's quests first when one needs an unlock (like the Translator)"):
            can.add_row(Adw.ActionRow(title=line))
        cant = Adw.ExpanderRow(title="What still needs you",
                               subtitle="Nova skips these quests and tells you in the Activity log")
        for line in ("👑 Boss fights: King Beetle, Tunnel Bear, Stump Snail, Coconut Crab",
                     "🌬️ Windy Bee objectives", "🤖 Robo Bear Challenge", "🌀 Using the red or blue portal",
                     "🏅 Badges and stickers", "🍪 Feeding, levelling or hatching bees"):
            cant.add_row(Adw.ActionRow(title=line))
        rules_btn = Gtk.Button(label="Open", valign=Gtk.Align.CENTER)
        rules_btn.add_css_class("flat")
        rules_btn.connect("clicked", lambda *_: self.open_rules_file())
        rules_row = Adw.ActionRow(title="Advanced: custom quest rules",
                                  subtitle="Only if you want to teach Nova a new kind of objective yourself. "
                                           "You don't need this.")
        rules_row.add_suffix(rules_btn)
        return page(
            group("Quests", "Nova reads your quest log, works on each objective (gathering, bug runs, Memory Match, Wind "
                  "Shrine donations, talking to NPCs...) and hands quests in. If an objective needs something you don't "
                  "have yet, it works on that first - like doing another giver's quests for an unlock.",
                  switch_row("Do quests", q, "enabled"),
                  spin_row("Re-read the quest log every (minutes)", q, "check_minutes", 1, 60, cast=int),
                  can, cant, rules_row),
            group("Quest givers", "Bears and everyone else. Turn on the ones you want.", *giver_rows),
            group("Fields for colour quests", "Where to gather for \"collect white/blue/red pollen\" objectives.",
                  *[combo_row(f"{c.title()} pollen", q["color_fields"], c, FIELDS) for c in ("white", "blue", "red")]),
            group("Unlocks", "Things some quests need. Nova ticks them when it gets them; you can tick ones you already have.",
                  *unlock_rows),
            group("Last quest log read", None, log_label))

    def open_rules_file(self):
        from .settings import CONFIG_DIR
        f = CONFIG_DIR / "quest_rules.json"
        if not f.exists():
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            f.write_text('[\n  {"match": "example: (?:defeat|kill)\\\\b.*\\\\bstump snail", "action": {"do": "gather", "field": "Stump"}}\n]\n')
        Gio.AppInfo.launch_default_for_uri(f.as_uri(), None)

    # --- sprouts
    def sprouts_page(self):
        from .tasks.sprouts import SPROUT_TYPES
        sp = SETTINGS["sprouts"]
        return page(
            group("Sprouts", "When the game announces a sprout, Nova goes to that field and breaks it. "
                  "It reads the announcement with OCR (needs tesseract).",
                  switch_row("Break sprouts", sp, "enabled"),
                  spin_row("Give up after (minutes)", sp, "max_minutes", 1, 30, cast=int)),
            group("Sprout types", None, *[switch_row(f"{t} Sprout", sp["types"], t) for t in SPROUT_TYPES]))

    # --- crafting
    def crafting_page(self):
        from . import crafting
        c = SETTINGS["crafting"]
        items = list(crafting.ITEMS)
        summary = Gtk.Label(xalign=0, wrap=True, margin_top=6, margin_bottom=6, margin_start=12, margin_end=12)
        summary.add_css_class("nova-log")
        mats_group = Adw.PreferencesGroup(title="What you have", description="Type your counts; Nova updates honey and "
                                          "the items it can read from your inventory.")
        rows = []

        def refresh(*_):
            for r in rows:
                mats_group.remove(r)
            rows.clear()
            item = c["goal"] if c["goal"] in crafting.ITEMS else items[0]
            have = crafting.have()
            for mat, need in crafting.needs(item).items():
                adj = Gtk.Adjustment(lower=0, upper=max(need * 10, 1e15), step_increment=1, page_increment=10, value=have.get(mat, 0))
                src = crafting.source(mat)
                how = (f"gathers in {src['field']}" if src.get("field") else "") + \
                      (f", {src['collect']}" if src.get("collect") else "") + \
                      ("Vicious Bee" if src.get("task") == "vicious" else "") + \
                      ("Memory Match / quests / blender (by hand)" if src.get("task") == "memory_match" else "")
                row = Adw.SpinRow(title=f"{mat} (need {need:,})", subtitle=how or "gathering honey", adjustment=adj, digits=0)
                row.connect("notify::value", lambda r, _p, m=mat: (crafting.set_have(m, r.get_value()), upd()))
                mats_group.add(row); rows.append(row)
            upd()

        def upd():
            item = c["goal"] if c["goal"] in crafting.ITEMS else items[0]
            r = crafting.ITEMS[item]
            summary.set_label(f"{item}" + (f" · {r['shop']}" if r["shop"] else "") + "\n" + crafting.summary(item))
        goal_row = combo_row("Craft", c, "goal", items)
        goal_row.connect("notify::selected", refresh)
        refresh()
        return page(
            group("Crafting goal", "Pick what you want to craft. Nova works on the missing materials, then goes back to "
                  "your normal loop. Gear recipes from op.gg's Bee Swarm equipment list.",
                  switch_row("Work on this goal", c, "enabled"), goal_row),
            group("Progress", None, summary),
            mats_group)

    # --- settings
    def settings_page(self):
        g, d = SETTINGS["general"], SETTINGS["discord"]
        measure = Gtk.Button(label="Measure now", valign=Gtk.Align.CENTER)
        measure.connect("clicked", lambda *_: self.engine.start("measure_speed"))
        speed_row = spin_row("Move speed", g, "movespeed", 10, 120, step=0.5, digits=1,
                             subtitle="Read automatically - you don't need to type this")
        speed_row.add_suffix(measure)
        night = Gtk.Button(label="Test", valign=Gtk.Align.CENTER)
        night.connect("clicked", lambda *_: self.engine.start("test_night"))
        night_row = Adw.ActionRow(title="Night detection", subtitle="Checks whether it's night in your server right now")
        night_row.add_suffix(night)
        return page(
            group("Game",
                  None,
                  combo_row("Movement", g, "move_method", ["walk", "cannon"], labels=["Walk", "Cannon"]),
                  speed_row,
                  switch_row("Check move speed automatically", g, "auto_movespeed"),
                  combo_row("How", g, "movespeed_method", ["settings", "hive"],
                            labels=["Read it from the in-game settings menu (waits for haste to wear off)",
                                    "Time a walk between two free hives"]),
                  spin_row("Re-check every (minutes)", g, "movespeed_recheck_minutes", 10, 480, step=10, cast=int),
                  spin_row("Bees in your hive", g, "hive_bees", 0, 50, cast=int),
                  switch_row("I have a Gifted Vicious Bee", g, "gifted_vicious",
                             subtitle="Its hive bonus makes monsters respawn 15% faster, so bug runs come sooner"),
                  self._beesmas_row(g),
                  spin_row("Hive slot", g, "hive_slot", 1, 6, cast=int, subtitle="Set automatically when Nova claims a hive"),
                  night_row),
            group("Joining", None,
                  entry_row("Private server link (optional)", g, "private_server"),
                  switch_row("Reconnect if Roblox closes or disconnects", g, "reconnect"),
                  spin_row("Seconds to wait for the game to load", g, "load_wait_seconds", 10, 180, cast=int)),
            group("Discord", "Shows \"Playing Nova Macro\" and what Nova is doing on your Discord profile. "
                             "Discord has to be running on this computer.",
                  switch_row("Discord Rich Presence", d, "enabled"),
                  switch_row("Show honey stats", d, "show_honey_stats")),
            group("About", f"Nova Macro {__version__} by TheYoungOven · github.com/TheYoungOven/nova-macro\n"
                           "GPL-3.0 · paths, patterns and much of the game logic come from Natro Macro "
                           "(github.com/NatroTeam/NatroMacro). Hotkeys: F1 start, F2 pause, F3 stop."))


class NovaApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="io.github.novamacro.Nova", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.engine = None
        self.inputs = None

    def do_activate(self):
        win = self.props.active_window
        if win:
            win.present(); return
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        from gi.repository import Gdk
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        from .core.inputs import Inputs, Hotkeys
        from .engine import Engine
        from .discord import Presence
        try:
            self.inputs = Inputs()
        except OSError as ex:
            dlg = Adw.AlertDialog(heading="Nova can't create its virtual keyboard",
                                  body=f"{ex}\n\nYour user needs access to /dev/uinput. Run:\n"
                                       "sudo usermod -aG input $USER\nthen log out and back in.")
            dlg.add_response("ok", "OK")
            w = Adw.ApplicationWindow(application=self); w.present(); dlg.present(w)
            return
        self.engine = Engine(self.inputs)
        hk = SETTINGS["hotkeys"]
        self.hotkeys = Hotkeys({hk["start"]: lambda: GLib.idle_add(self.engine.start),
                                hk["pause"]: lambda: GLib.idle_add(self.engine.toggle_pause),
                                hk["stop"]: lambda: GLib.idle_add(self.engine.stop)})
        self.presence = Presence()
        NovaWindow(self, self.engine).present()

    def do_shutdown(self):
        if self.engine:
            self.engine.stop()
        if self.inputs:
            self.inputs.release_all()
        Adw.Application.do_shutdown(self)


def main():
    sys.exit(NovaApp().run(sys.argv))
