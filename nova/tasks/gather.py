"""Honey gathering: Natro's main loop with Nova's AI on top.

go to field -> place sprinkler -> turn camera -> run the gather pattern until the bag hits the
target % or the time limit -> walk/reset back -> convert -> repeat (rotating through enabled fields)."""
import time

from ..core.control import CTRL
from ..settings import SETTINGS, mark
from ..ai import nav, tokens, tokenwalk
from ..game import Lost, ROT_LEFT, ROT_RIGHT

SIZES = {"XS": 0.25, "S": 0.5, "M": 1, "L": 1.5, "XL": 2}


class GatherDone(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class Gatherer:
    def __init__(self, game, interrupts):
        """interrupts(): returns a reason string when something more important should run (night, timers)."""
        self.g = game
        self.interrupts = interrupts
        self.index = 0

    def enabled_fields(self):
        return [f for f in SETTINGS["gather"]["fields"] if f.get("enabled")]

    def next_field(self):
        from .extras import chase_field
        boosted = chase_field()
        if boosted:
            from ..settings import FIELD_DEFAULTS
            mine = next((f for f in SETTINGS["gather"]["fields"] if f["name"] == boosted), None)
            CTRL.log(f"gathering in the boosted field: {boosted}")
            return mine or dict(name=boosted, **FIELD_DEFAULTS.get(boosted, {}))
        fields = self.enabled_fields()
        if not fields:
            return None
        f = fields[self.index % len(fields)]
        self.index += 1
        return f

    def gather_once(self, override=None):
        """override: a field name to gather in this once (quests, crafting goals) with that field's
        Natro defaults, instead of the next field in your rotation."""
        if override:
            from ..settings import FIELD_DEFAULTS
            mine = next((f for f in SETTINGS["gather"]["fields"] if f["name"] == override), None)
            field = mine or dict(name=override, **FIELD_DEFAULTS.get(override, {}))
        else:
            field = self.next_field()
        if not field:
            CTRL.log("no gather fields enabled")
            CTRL.sleep(5)
            return
        name = field["name"]
        ai = SETTINGS["ai"]
        for attempt in range(3):
            self.g.reset()
            CTRL.set_status(f"Traveling to {name}")
            self.g.goto_field(name)
            if ai["smart_nav"]:
                score = nav.arrival_score(name, self.g.frame())
                if score is not None and score < 0.12 and attempt < 2:
                    CTRL.log(f"doesn't look like {name} (match {score:.2f}) - walking there again")
                    continue
            try:
                reason = self.gather_in_field(field)
                break
            except Lost as ex:
                CTRL.log(f"lost: {ex} - walking there again")
        else:
            return
        CTRL.log(f"done gathering: {reason}")
        self.g.io.click_up()
        if field.get("convert", "Walk") == "Walk":
            CTRL.set_status("Walking back to hive")
            try:
                self.g.walk_from_field(name)
            except FileNotFoundError:
                self.g.reset()
            if not self.g.convert():
                self.g.reset(); self.g.convert()
        else:
            self.g.reset()
            self.g.convert()

    def gather_in_field(self, field):
        g, name = self.g, field["name"]
        CTRL.set_status(f"Gathering in {name}")
        g.place_sprinkler(name, field.get("sprinkler", "Center"), field.get("distance", 5), SETTINGS["gather"]["sprinkler"])
        cam, turns = field.get("camera", "None"), int(field.get("turns", 0))
        if cam in ("Left", "Right") and turns:
            g.rotate(ROT_LEFT if cam == "Left" else ROT_RIGHT, turns)
        pattern = None if field.get("pattern") == tokenwalk.PATTERN_NAME else g.natro_file("patterns", field.get("pattern", "Snake"))
        extra = dict(size=SIZES.get(field.get("size", "M"), 1), reps=int(field.get("width", 3)), facingcorner=0,
                     FieldName=name, FieldPattern=field.get("pattern"), FieldPatternSize=field.get("size", "M"),
                     FieldPatternReps=int(field.get("width", 3)), FieldPatternShift=0,
                     FieldPatternInvertFB=int(field.get("invertFB", 0)), FieldPatternInvertLR=int(field.get("invertLR", 0)),
                     FieldUntilMins=field.get("gathertime", 10), FieldUntilPack=field.get("percent", 95),
                     FieldDriftCheck=int(field.get("drift", 0)), spacingDelay=274)
        limit = float(field.get("gathertime", 10)) * 60
        target = float(field.get("percent", 95))
        start = time.monotonic()
        watch = nav.PollenWatch()
        last_check = [0.0]
        g.bag_history = []
        g.io.move(350, 100)
        g.io.click_down()

        def check():
            now = time.monotonic()
            if now - last_check[0] < 0.5:
                return
            last_check[0] = now
            bag = g.bag_filtered()
            if bag >= target - 2:
                raise GatherDone(f"backpack {bag:.0f}%")
            if now - start > limit:
                raise GatherDone("time limit")
            reason = self.interrupts()
            if reason:
                raise GatherDone(reason)
            if SETTINGS["ai"]["smart_nav"] and watch.update(g.bag_percent()):
                raise Lost("backpack stopped filling")
        remembered = False
        if field.get("pattern") == tokenwalk.PATTERN_NAME:
            try:
                tokenwalk.run(g, name, check)
            except GatherDone as done:
                return done.reason
            finally:
                g.io.release_all()
                mark(f"gather_{name}")
        try:
            while True:
                g.io.click_down()
                g.run_ahk(pattern, extra, check=check, invert_fb=bool(field.get("invertFB")),
                          invert_lr=bool(field.get("invertLR")))
                check()
                if not remembered and SETTINGS["ai"]["smart_nav"] and g.bag_filtered() > 5:
                    nav.remember_field(name, g.frame()); remembered = True
                if field.get("drift"):
                    g.drift_compensate()
                if SETTINGS["ai"]["token_pickup"]:
                    self.pickup_tokens(check)
        except GatherDone as done:
            return done.reason
        finally:
            g.io.release_all()
            mark(f"gather_{name}")

    def pickup_tokens(self, check, budget=3):
        """Walk to the nearest few tokens/bubbles and come back to where the pattern started."""
        from ..ai.tokenwalk import weights
        g = self.g
        w = weights()
        for _ in range(budget):
            found = [t for t in tokens.detect(g.frame()) if w.get(t[2], 0) > 0]
            if not found:
                return
            x, y, kind, score = found[0]
            moves = nav.steer_to(g, x, y)
            check()
            nav.undo(g, moves)
