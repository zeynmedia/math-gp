"""Minimal RCON client for the local Minecraft server (minecraft/server.properties, password in minecraft/rcon.txt)."""
import socket, struct, threading
from pathlib import Path

PW_FILE = Path(__file__).resolve().parent.parent / "minecraft" / "rcon.txt"
_lock = threading.Lock()
_sock = [None]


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


def _connect():
    s = socket.create_connection(("127.0.0.1", 25575), timeout=10)
    _pkt(s, 1, 3, PW_FILE.read_text(encoding="utf-8").strip())
    rid, _ = _read(s)
    if rid == -1:
        raise PermissionError("rcon password rejected")
    return s


def cmd(c):
    """Run one server command, return its output. Reconnects once if the server restarted."""
    with _lock:
        for attempt in range(2):
            try:
                if _sock[0] is None:
                    _sock[0] = _connect()
                _pkt(_sock[0], 2, 2, c)
                return _read(_sock[0])[1]
            except Exception:
                try:
                    if _sock[0]:
                        _sock[0].close()
                except Exception:
                    pass
                _sock[0] = None
                if attempt:
                    raise
    return ""


if __name__ == "__main__":
    import sys
    print(cmd(" ".join(sys.argv[1:]) or "list"))
