"""Discord Rich Presence over Discord's local IPC socket (no extra libraries).

Shows what Nova is doing on your Discord profile, e.g. "Gathering in Pine Tree · 12 honey trips".
Needs the Application ID of a Discord application (create one free at
https://discord.com/developers/applications; its name is what Discord shows as "Playing ...")."""
import json
import os
import socket
import struct
import threading
import time
import uuid

from .core.control import CTRL
from .settings import SETTINGS, STATE


class _Pipe:
    """Windows: Discord listens on a named pipe; give it the socket methods Presence uses."""

    def __init__(self, path):
        self.f = open(path, "r+b", buffering=0)

    def settimeout(self, _t):
        pass

    def sendall(self, data):
        self.f.write(data)

    def recv(self, n):
        return self.f.read(n)

    def close(self):
        self.f.close()


def _socket_paths():
    if os.name == "nt":
        for i in range(10):
            yield rf"\\?\pipe\discord-ipc-{i}"
        return
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    for sub in ("", "app/com.discordapp.Discord", "app/dev.vencord.Vesktop", "snap.discord", ".flatpak/com.discordapp.Discord/xdg-run"):
        for i in range(10):
            yield os.path.join(base, sub, f"discord-ipc-{i}")
    for i in range(10):
        yield f"/tmp/discord-ipc-{i}"


# Nova Macro's own Discord application (public ID, not a secret): its name shows as "Playing Nova Macro".
APP_ID = "1583718215526387734"


STAT_LABELS = {  # setting key: (label in the app, icon)
    "honey_session": ("Honey made this session", "honey"),
    "honey_total": ("Your total honey", "honey_token"),
    "honey_trips": ("Honey trips", "honey_mark"),
    "bugs": ("Bugs killed", "ladybug"),
    "vicious": ("Vicious Bees killed", "vicious_bee"),
    "quests": ("Quests handed in", "ticket"),
    "ant_challenges": ("Ant Challenges", "ant_pass"),
    "runtime": ("How long Nova has been running", "haste"),
}


def stat_bits():
    """The stats you picked, as short pieces of text: '+1.2B honey', '4.0B total', '3 Vicious'..."""
    from . import honey
    pick = SETTINGS["discord"].get("stats", {})
    s = STATE["stats"]
    bits = []
    if honey.SESSION["now"] is not None:
        if pick.get("honey_session"):
            bits.append(f"+{honey.short(honey.made())} honey")
        if pick.get("honey_total"):
            bits.append(f"{honey.short(honey.SESSION['now'])} total")
    for key, word in (("honey_trips", "trips"), ("bugs", "bugs"), ("vicious", "Vicious"), ("quests", "quests"),
                      ("ant_challenges", "Ant Challenges")):
        if pick.get(key) and s.get(key):
            bits.append(f"{s[key]} {word}")
    return bits


class Presence:
    def __init__(self):
        self.sock = None
        self.client_id = None
        self.started = int(time.time())
        self.lock = threading.Lock()
        self.last_status = None
        self.wanted = None
        threading.Thread(target=self._loop, daemon=True).start()
        CTRL.status_listeners.append(self.update)

    # --- protocol
    def _send(self, op, payload):
        data = json.dumps(payload).encode()
        self.sock.sendall(struct.pack("<II", op, len(data)) + data)
        header = self._recv_exact(8)
        op_r, length = struct.unpack("<II", header)
        return json.loads(self._recv_exact(length) or b"{}")

    def _recv_exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("discord closed the connection")
            buf += chunk
        return buf

    def _connect(self, client_id):
        for path in _socket_paths():
            if os.name == "nt" or os.path.exists(path):
                try:
                    if os.name == "nt":
                        s = _Pipe(path)
                    else:
                        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                        s.settimeout(5)
                        s.connect(path)
                    self.sock = s
                    reply = self._send(0, {"v": 1, "client_id": client_id})
                    if reply.get("evt") == "READY":
                        self.client_id = client_id
                        CTRL.log("Discord presence connected")
                        return True
                    s.close()
                except OSError:
                    pass
        self.sock = None
        return False

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None

    # --- activity
    def update(self, status):
        self.wanted = status

    def _activity(self, status):
        d = SETTINGS["discord"]
        bits = stat_bits() if d.get("show_honey_stats") else []
        act = {
            "details": status[:120],
            "state": (" · ".join(bits) or "Bee Swarm Simulator on Linux")[:120],
            "assets": {"large_image": "nova", "large_text": "Nova Macro by TheYoungOven"},
        }
        if d.get("stats", {}).get("runtime", True):
            act["timestamps"] = {"start": self.started}      # Discord shows "12:34 elapsed"
        return act

    def _loop(self):
        while True:
            time.sleep(2)
            cfg = SETTINGS["discord"]
            cid = str(cfg.get("client_id", "")).strip() or APP_ID
            if not cfg.get("enabled") or not cid:
                if self.sock:
                    self.clear(); self.close()
                continue
            with self.lock:
                try:
                    if not self.sock or self.client_id != cid:
                        self.close()
                        if not self._connect(cid):
                            time.sleep(15)
                            continue
                        self.last_status = None
                    status = self.wanted or CTRL.status
                    if status != self.last_status:
                        self._send(1, {"cmd": "SET_ACTIVITY", "nonce": str(uuid.uuid4()),
                                       "args": {"pid": os.getpid(), "activity": self._activity(status)}})
                        self.last_status = status
                except (OSError, ConnectionError, ValueError):
                    self.close()

    def clear(self):
        try:
            self._send(1, {"cmd": "SET_ACTIVITY", "nonce": str(uuid.uuid4()), "args": {"pid": os.getpid()}})
        except Exception:
            pass
