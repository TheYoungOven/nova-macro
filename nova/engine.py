"""The Nova main loop: decides what to do next, Natro-style priorities."""
import threading
import time
import traceback

from .core.control import CTRL, Stopped
from .core.platform import Screen, ScreenError
from .settings import SETTINGS, STATE, last, mark
from . import crafting
from .game import Game, Lost
from .tasks.gather import Gatherer
from .tasks import others, extras, menus, routes
from .tasks.quests import QuestRunner
from .tasks.sprouts import SproutWatch


class Engine:
    def __init__(self, inputs):
        self.io = inputs
        self.thread = None
        self.screen = None
        self.game = None
        self.on_state = []        # callables(running: bool, paused: bool)

    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def _notify(self):
        for fn in self.on_state:
            try:
                fn(self.running, not CTRL.unpaused.is_set())
            except Exception:
                pass

    # --- controls (safe to call from GUI / hotkeys)
    def start(self, mode="main", arg=None):
        if self.running:
            return
        CTRL.stop_flag.clear(); CTRL.unpaused.set()
        self.thread = threading.Thread(target=self._run, args=(mode, arg), daemon=True)
        self.thread.start()
        self._notify()

    def stop(self):
        CTRL.stop_flag.set(); CTRL.unpaused.set()
        self._notify()

    def toggle_pause(self):
        if not self.running:
            return
        if CTRL.unpaused.is_set():
            CTRL.unpaused.clear(); CTRL.set_status("Paused")
        else:
            CTRL.unpaused.set(); CTRL.set_status("Resumed")
        self._notify()

    # --- worker
    def _run(self, mode, arg=None):
        try:
            if self.screen is None:
                CTRL.set_status("Starting screen capture")
                self.screen = Screen()
            self.game = Game(self.io, self.screen)
            {"main": self.main_loop, "vicious_hop": lambda: others.vicious_hop_loop(self.game),
             "measure_speed": self.measure_speed, "test_night": lambda: self.game.confirm_night(),
             "teach_route": lambda: routes.record(self.game, arg),
             "check_inventory": self.check_inventory,
             "snap_hive": self.snap_hive,
             "test_feed": self.test_feed,
             }[mode]()
        except Stopped:
            CTRL.set_status("Stopped")
        except ScreenError as ex:
            CTRL.set_status(f"Screen capture problem: {ex}")
            self.screen = None
        except Exception as ex:
            CTRL.log("error:", ex)
            CTRL.log(traceback.format_exc())
            CTRL.set_status(f"Stopped after an error: {ex}")
        finally:
            self.io.release_all()
            self._notify()

    def check_movespeed(self, force=False):
        gen = SETTINGS["general"]
        if not gen["auto_movespeed"] or gen["movespeed_method"] != "settings":
            return
        if not force and time.time() - last("movespeed_check") < 60 * gen["movespeed_recheck_minutes"]:
            return
        mark("movespeed_check")
        if menus.update_movespeed(self.game) is None:
            CTRL.log("couldn't read move speed from the settings menu; keeping "
                     f"{gen['movespeed']} (hive timing still runs when Nova claims a hive)")

    def run_task(self, name, arg=None):
        g = self.game
        if name == "bug":
            others.do_bug(g, arg)
        elif name == "collect":
            others.do_collect(g, arg)
        elif name == "memory_match":
            extras.do_memory_match(g, arg or "normal")
        elif name == "commando":
            extras.do_commando(g)
        elif name == "ant":
            extras.do_ant_challenge(g)
        elif name == "mondo":
            extras.do_mondo(g)
        elif name == "booster":
            extras.do_booster(g, arg or "mountain")
        elif name == "vicious":
            if g.night_quick():
                others.hunt_vicious(g)
            else:
                CTRL.log("Vicious Bee only shows up at night - waiting for night")
                self.gatherer.gather_once()

    def main_loop(self):
        g = self.game
        if SETTINGS["vicious"]["enabled"] and SETTINGS["vicious"]["server_hop"]:
            return others.vicious_hop_loop(g)
        was_running = g.roblox_running()
        g.bring_to_front()                         # open Sober / join / bring it in front, fullscreen
        if not was_running:
            if g.claim_or_confirm_hive() and SETTINGS["general"].get("hive_auto", True) \
                    and "cannon_extra" not in STATE.data.get("calib", {}):
                g.calibrate_cannon()
        elif SETTINGS["general"].get("hive_auto", True):   # you may have switched servers: check the slot
            g.wait_for_game("start")
            g.detect_hive_slot()
        self.gatherer = gatherer = Gatherer(g, self.interrupt_reason)
        self.sprouts = SproutWatch(g)
        self.quests = QuestRunner(g, gatherer, self.run_task)
        self.last_night_check = 0.0
        g.wait_for_game("start")
        g.reset()                                  # always start from a reset, at the hive
        from . import honey
        honey.update(g, start=True)
        self.check_movespeed(force=True)
        trips = 0
        while True:
            CTRL.check()
            try:
                if g.ensure_in_game():
                    g.reset()                      # fresh join: reset first, then re-check speed
                    self.check_movespeed(force=True)
                    continue
                g.wait_for_game()
                self.check_movespeed()
                if self.night_pending or self.night_now():
                    self.night_pending = False
                    others.hunt_vicious(g)
                    self.vicious_done_until = time.time() + 600
                    continue
                if self.sprouts.pending or self.sprouts.check(every=0):
                    self.sprouts.handle()
                    continue
                if extras.mondo_due():
                    extras.do_mondo(g)
                for key in others.collect_due():
                    others.do_collect(g, key)
                for key in extras.boosters_due():
                    extras.do_booster(g, key)
                if extras.commando_due():
                    extras.do_commando(g)
                for key in others.bugs_due():
                    others.do_bug(g, key)
                for key in extras.memory_due():
                    extras.do_memory_match(g, key)
                for i in others.planters_due():
                    others.do_planter(g, i)
                if self.quests.due() and self.quests.step():
                    continue
                if self.quests.continue_current():
                    continue
                if self.crafting_step(trips):
                    trips += 1
                    continue
                if SETTINGS["gather"]["enabled"]:
                    gatherer.gather_once()
                    trips += 1
                else:
                    CTRL.set_status("Waiting (gathering is off)")
                    CTRL.sleep(10)
            except Lost as ex:
                CTRL.log(f"recovering: {ex}")
                g.reset()

    def crafting_step(self, trips):
        item = crafting.active_goal()
        if not item:
            return False
        stale = time.time() - STATE.data.get("materials_read_at", 0) > 600     # re-check every 10 minutes
        if stale:
            crafting.refresh_counts(self.game)          # reads your inventory; progress is saved
        act = crafting.next_action()
        if not act:
            return False
        kind, what = act
        if kind == "done":
            crafting.finished().append(item); STATE.save()
            shop = crafting.ITEMS[item].get("shop")
            CTRL.log(f"you have everything for the {item}!" + (f" Craft it at the {shop}." if shop else "")
                     + (" Moving on to the next goal." if crafting.active_goal() else " Back to the normal loop."))
            return False
        if kind == "blender":
            mat, n = what
            extras.do_blender(self.game, mat, n); return True
        if kind == "collect":
            others.do_collect(self.game, what); return True
        if kind == "field":
            CTRL.set_status(f"Crafting {item}: gathering in {what}")
            self.gatherer.gather_once(override=what); return True
        if kind == "task" and what == "vicious":
            self.run_task("vicious"); return True
        if kind == "task" and what == "memory_match":
            if not any(SETTINGS["memory_match"].get(k) for k in extras.MM_GAMES):
                SETTINGS["memory_match"]["normal"] = True; SETTINGS.save()
                CTRL.log(f"{item} needs Memory Match prizes - turned on the normal Memory Match")
            due = extras.memory_due()
            if due:
                extras.do_memory_match(self.game, due[0]); return True
            return False          # nothing ready: normal gathering (makes honey) meanwhile
        if kind == "quest":
            q = SETTINGS["quests"]
            if what and not q["givers"].get(what):
                from .tasks.quests import GIVERS
                q["givers"][what] = True; q["enabled"] = True; SETTINGS.save()
                CTRL.log(f"{item} needs something only {GIVERS[what][0]}'s quests give - turned those quests on")
            return False          # the quest runner in the normal loop does them
        return False

    def night_now(self):
        """Cheap night check every 20 s while Vicious Bee hunting is on."""
        if not SETTINGS["vicious"]["enabled"] or time.time() < self.vicious_done_until:
            return False
        if time.time() - self.last_night_check < 20:
            return False
        self.last_night_check = time.time()
        return self.game.night_quick()

    def interrupt_reason(self):
        if self.night_now():
            self.night_pending = True
            return "night (Vicious Bee time)"
        sprouts = getattr(self, "sprouts", None)
        if sprouts:
            reason = sprouts.check()
            if reason:
                return reason
        if extras.mondo_due():
            return "Mondo Chick"
        return None

    def snap_hive(self):
        from .tasks import bees
        g = self.game
        g.bring_to_front()
        g.wait_for_game("hive picture")
        bees.snap_hive(g)
        CTRL.set_status("Click your bee in Nova")

    def test_feed(self):
        from .tasks import bees
        g = self.game
        g.bring_to_front()
        g.wait_for_game("test feed")
        ok = bees.feed(g, "Treat", 1)
        CTRL.set_status("Test feed worked - check it went to the right bee" if ok else "Test feed didn't work - see the log")

    def check_inventory(self):
        g = self.game
        g.bring_to_front()
        g.wait_for_game("inventory")
        crafting.refresh_counts(g, all_goals=True)
        CTRL.set_status("Inventory checked")

    def measure_speed(self):
        """Read move speed from the settings menu; if that fails (or you chose hive timing),
        join a fresh public server and time a walk between two free hives."""
        g = self.game
        if SETTINGS["general"]["movespeed_method"] == "settings":
            v = menus.update_movespeed(g)
            if v is not None:
                CTRL.set_status(f"Move speed: {v}")
                return
        g.close_roblox()
        g.join(private=False)
        old = SETTINGS["general"]["movespeed"]
        auto = SETTINGS["general"]["auto_movespeed"]
        SETTINGS["general"]["auto_movespeed"] = True
        try:
            g.claim_hive()
        finally:
            SETTINGS["general"]["auto_movespeed"] = auto
            SETTINGS.save()
        new = SETTINGS["general"]["movespeed"]
        CTRL.set_status(f"Move speed: {new}" + ("" if new != old else " (unchanged - needed two free hives side by side)"))
