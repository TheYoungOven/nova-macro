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


def _socket_paths():
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    for sub in ("", "app/com.discordapp.Discord", "app/dev.vencord.Vesktop", "snap.discord", ".flatpak/com.discordapp.Discord/xdg-run"):
        for i in range(10):
            yield os.path.join(base, sub, f"discord-ipc-{i}")
    for i in range(10):
        yield f"/tmp/discord-ipc-{i}"


# Nova Macro's own Discord application (public ID, not a secret): its name shows as "Playing Nova Macro".
APP_ID = "1583718215526387734"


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
            if os.path.exists(path):
                try:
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
        s = STATE["stats"]
        bits = []
        if SETTINGS["discord"]["show_honey_stats"]:
            from . import honey
            if honey.summary(): bits.append(honey.summary())
            elif s.get("honey_trips"): bits.append(f"{s['honey_trips']} honey trips")
            if s.get("vicious"): bits.append(f"{s['vicious']} Vicious Bees")
            if s.get("bugs"): bits.append(f"{s['bugs']} bugs")
        return {
            "details": status[:120],
            "state": (" · ".join(bits) or "Bee Swarm Simulator on Linux")[:120],
            "timestamps": {"start": self.started},
            "assets": {"large_image": "nova", "large_text": "Nova Macro · Bee Swarm Simulator"},
        }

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
