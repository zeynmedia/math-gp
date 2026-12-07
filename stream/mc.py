"""Minimal RCON client for the local Minecraft servers.
mc.cmd(...)       -> the Paper 26.3 farm/bridge server (minecraft/, port 25575, password in minecraft/rcon.txt)
mc.FUZE.cmd(...)  -> the NeoForge 1.21.1 missile server (minecraft-fuze/, port 25576, password in minecraft-fuze/rcon.txt)"""
import socket, struct, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PW_FILE = ROOT / "minecraft" / "rcon.txt"


def _pkt(s, rid, kind, body):
    data = struct.pack("<ii", rid, kind) + body.encode("utf-8") + b"\x00\x00"
    s.sendall(struct.pack("<i", len(data)) + data)


def _read(s):
    def exact(n):
        b = b""
        while len(b) < n:
            c = s.recv(n - len(b))
            if not c:
                raise ConnectionError("rcon closed")
            b += c
        return b
    n = struct.unpack("<i", exact(4))[0]
    d = exact(n)
    rid, kind = struct.unpack("<ii", d[:8])
    return rid, d[8:-2].decode("utf-8", "replace")


class Rcon:
    def __init__(self, port, pw_file):
        self.port, self.pw_file = port, Path(pw_file)
        self.lock, self.sock = threading.Lock(), None

    def _connect(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        _pkt(s, 1, 3, self.pw_file.read_text(encoding="utf-8").strip())
        rid, _ = _read(s)
        if rid == -1:
            raise PermissionError("rcon password rejected")
        return s

    def cmd(self, c):
        """Run one server command, return its output. Reconnects once if the server restarted."""
        with self.lock:
            for attempt in range(2):
                try:
                    if self.sock is None:
                        self.sock = self._connect()
                    _pkt(self.sock, 2, 2, c)
                    return _read(self.sock)[1]
                except Exception:
                    try:
                        if self.sock:
                            self.sock.close()
                    except Exception:
                        pass
                    self.sock = None
                    if attempt:
                        raise
        return ""


MAIN = Rcon(25575, PW_FILE)
FUZE = Rcon(25576, ROOT / "minecraft-fuze" / "rcon.txt")
cmd = MAIN.cmd


if __name__ == "__main__":  # python stream/mc.py [--fuze] command...
    import sys
    a = sys.argv[1:]
    srv = FUZE if a[:1] == ["--fuze"] else MAIN
    a = a[1:] if a[:1] == ["--fuze"] else a
    print(srv.cmd(" ".join(a) or "list"))
