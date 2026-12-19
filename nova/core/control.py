"""Run control shared by every part of Nova: stop / pause flags, interruptible sleep, logging."""
import threading
import time


class Stopped(Exception):
    """Raised inside macro code when the user presses Stop (F3) so everything unwinds cleanly."""


class Control:
    def __init__(self):
        self.stop_flag = threading.Event()
        self.unpaused = threading.Event()
        self.unpaused.set()
        self.listeners = []          # callables(str) that receive log lines (GUI, terminal)
        self.status = "Idle"
        self.status_listeners = []   # callables(str) for status changes (GUI, Discord)

    # --- flow control
    def check(self):
        if self.stop_flag.is_set():
            raise Stopped()
        if not self.unpaused.is_set():
            self.on_pause()
            while not self.unpaused.wait(0.1):
                if self.stop_flag.is_set():
                    raise Stopped()
            self.on_resume()

    def sleep(self, secs):
        end = time.monotonic() + max(0.0, secs)
        while True:
            self.check()
            left = end - time.monotonic()
            if left <= 0:
                return
            self.stop_flag.wait(min(left, 0.05))

    def on_pause(self):   # replaced by the input layer so held keys are released while paused
        pass

    def on_resume(self):
        pass

    # --- reporting
    def log(self, *parts):
        line = time.strftime("[%H:%M:%S] ") + " ".join(str(p) for p in parts)
        print(line, flush=True)
        for fn in list(self.listeners):
            try:
                fn(line)
            except Exception:
                pass

    def set_status(self, status):
        self.status = status
        self.log(status)
        for fn in list(self.status_listeners):
            try:
                fn(status)
            except Exception:
                pass


CTRL = Control()
