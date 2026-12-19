"""Screen capture on GNOME/KDE Wayland through the xdg-desktop-portal ScreenCast API + PipeWire.

The first time, the desktop shows a "share your screen" dialog. Nova asks the portal to remember
the choice (restore token) so later runs start without the dialog."""
import random
import threading

import numpy as np
import gi
gi.require_version("Gst", "1.0")
from gi.repository import Gio, GLib, Gst

from ..settings import CONFIG_DIR

TOKEN_FILE = CONFIG_DIR / "screencast_token"
REMOTE_TOKEN_FILE = CONFIG_DIR / "remotedesktop_token"
# Ask GNOME for at most this many frames a second. Uncapped it sends up to 100, and copying them
# tripled gnome-shell's CPU use and made the game lag.
MAX_FPS = 15
RD = "org.freedesktop.portal.RemoteDesktop"
BTN_LEFT, BTN_RIGHT = 0x110, 0x111


class ScreenError(RuntimeError):
    pass


class Screen:
    BUS = "org.freedesktop.portal.Desktop"
    OBJ = "/org/freedesktop/portal/desktop"
    IFACE = "org.freedesktop.portal.ScreenCast"

    def __init__(self, remote=True):
        """remote=True: a Remote Desktop session (screen + mouse control, one dialog).
        Falls back to screen capture only if the desktop doesn't offer Remote Desktop."""
        Gst.init(None)
        self.lock = threading.Lock()
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.sender = self.bus.get_unique_name()[1:].replace(".", "_")
        self.remote = False
        res = None
        if remote:
            try:
                res = self._start_remote()
                self.remote = True
            except (ScreenError, GLib.Error) as ex:
                self.remote_error = str(ex)
                print("No mouse control, using screen capture only:", ex)
        if res is None:
            res = self._start_screencast()
        node = res["streams"][0][0]
        self.stream = node
        ret, fds = self.bus.call_with_unix_fd_list_sync(
            self.BUS, self.OBJ, self.IFACE, "OpenPipeWireRemote",
            GLib.Variant("(oa{sv})", (self.session, {})), GLib.VariantType("(h)"),
            Gio.DBusCallFlags.NONE, -1, None, None)
        fd = fds.get(ret.unpack()[0])
        self.pipe = Gst.parse_launch(
            f"pipewiresrc fd={fd} path={node} always-copy=true ! video/x-raw,max-framerate={MAX_FPS}/1 ! videoconvert ! "
            "video/x-raw,format=BGRx ! appsink name=sink max-buffers=1 drop=true sync=false")
        self.sink = self.pipe.get_by_name("sink")
        self.pipe.set_state(Gst.State.PLAYING)
        self.last = self.grab()

    def _start_screencast(self):
        res = self._request("CreateSession", "(a{sv})", lambda o: (o,),
                            {"session_handle_token": GLib.Variant("s", self._tok())})
        self.session = res["session_handle"]
        opts = {"types": GLib.Variant("u", 1), "multiple": GLib.Variant("b", False),
                "cursor_mode": GLib.Variant("u", 1), "persist_mode": GLib.Variant("u", 2)}
        if TOKEN_FILE.exists():
            opts["restore_token"] = GLib.Variant("s", TOKEN_FILE.read_text().strip())
        self._request("SelectSources", "(oa{sv})", lambda o: (self.session, o), opts)
        res = self._request("Start", "(osa{sv})", lambda o: (self.session, "", o), {})
        if "restore_token" in res:
            TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            TOKEN_FILE.write_text(res["restore_token"])
        return res

    def _start_remote(self):
        res = self._request("CreateSession", "(a{sv})", lambda o: (o,),
                            {"session_handle_token": GLib.Variant("s", self._tok())}, iface=RD)
        self.session = res["session_handle"]
        dev = {"types": GLib.Variant("u", 2), "persist_mode": GLib.Variant("u", 2)}     # 2 = pointer
        if REMOTE_TOKEN_FILE.exists():
            dev["restore_token"] = GLib.Variant("s", REMOTE_TOKEN_FILE.read_text().strip())
        self._request("SelectDevices", "(oa{sv})", lambda o: (self.session, o), dev, iface=RD)
        self._request("SelectSources", "(oa{sv})", lambda o: (self.session, o),
                      {"types": GLib.Variant("u", 1), "multiple": GLib.Variant("b", False),
                       "cursor_mode": GLib.Variant("u", 1)})
        res = self._request("Start", "(osa{sv})", lambda o: (self.session, "", o), {}, iface=RD,
                            token_file=REMOTE_TOKEN_FILE)
        if not int(res.get("devices", 0)) & 2:
            REMOTE_TOKEN_FILE.unlink(missing_ok=True)
            raise ScreenError('mouse control wasn\'t allowed - turn on "Allow Remote Interaction" in the sharing dialog')
        if "restore_token" in res:
            REMOTE_TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            REMOTE_TOKEN_FILE.write_text(res["restore_token"])
        return res

    # --- pointer control (Remote Desktop session only). x, y are screen pixels of the shared monitor.
    def _rd(self, method, sig, *args):
        self.bus.call_sync(self.BUS, self.OBJ, RD, method, GLib.Variant(sig, (self.session, {}) + args),
                           None, Gio.DBusCallFlags.NONE, -1, None)

    def pointer_move(self, x, y):
        self._rd("NotifyPointerMotionAbsolute", "(oa{sv}udd)", self.stream, float(x), float(y))

    def pointer_button(self, button, pressed):
        self._rd("NotifyPointerButton", "(oa{sv}iu)", button, 1 if pressed else 0)

    def pointer_scroll(self, steps):
        """steps > 0 scrolls up (like a wheel turned away from you)."""
        self._rd("NotifyPointerAxisDiscrete", "(oa{sv}ui)", 0, -int(steps))

    @property
    def size(self):
        h, w = self.last.shape[:2]
        return w, h

    def _tok(self):
        return f"nova{random.randrange(1 << 30)}"

    def _request(self, method, sig, build, opts, iface=None, token_file=TOKEN_FILE):
        token = self._tok()
        path = f"/org/freedesktop/portal/desktop/request/{self.sender}/{token}"
        ctx = GLib.MainContext.new()
        ctx.push_thread_default()
        try:
            loop, out = GLib.MainLoop.new(ctx, False), {}

            def on_response(_c, _s, _o, _i, _sig, params):
                out["code"], out["res"] = params.unpack(); loop.quit()

            sub = self.bus.signal_subscribe(self.BUS, "org.freedesktop.portal.Request", "Response",
                                            path, None, Gio.DBusSignalFlags.NONE, on_response)
            opts = dict(opts, handle_token=GLib.Variant("s", token))
            self.bus.call_sync(self.BUS, self.OBJ, iface or self.IFACE, method, GLib.Variant(sig, build(opts)),
                               None, Gio.DBusCallFlags.NONE, -1, None)
            loop.run()
            self.bus.signal_unsubscribe(sub)
        finally:
            ctx.pop_thread_default()
        if out["code"] != 0:
            if method == "Start" and token_file.exists():
                token_file.unlink()
            raise ScreenError(f"Screen sharing was cancelled or refused ({method}).")
        return out["res"]

    def grab(self):
        """Latest frame as a BGR numpy array of the whole monitor."""
        with self.lock:
            # GNOME only sends a frame when something on screen changes: a still screen is not an error.
            sample = self.sink.emit("try-pull-sample", 500 * Gst.MSECOND)
            if not sample:
                err = self.pipe.get_bus().pop_filtered(Gst.MessageType.ERROR)
                if err is not None or getattr(self, "last", None) is None:
                    raise ScreenError("No frames from the screen share (was it stopped?)")
                return self.last
            s = sample.get_caps().get_structure(0)
            w, h = s.get_value("width"), s.get_value("height")
            buf = sample.get_buffer()
            ok, m = buf.map(Gst.MapFlags.READ)
            try:
                stride = m.size // h
                arr = np.frombuffer(m.data, np.uint8).reshape(h, stride)[:, : w * 4].reshape(h, w, 4)
                self.last = arr[:, :, :3].copy()
                return self.last
            finally:
                buf.unmap(m)

    def close(self):
        try:
            self.pipe.set_state(Gst.State.NULL)
        except Exception:
            pass
