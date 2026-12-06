"""Profile review panel: http://127.0.0.1:8770
Lists the LIVE's commenters, gifters and followers; one click opens that viewer's TikTok profile on the phone over adb.
Reads the TikTok username from stream/tiktok_user.txt (or MGP_TIKTOK)."""
import asyncio, json, os, re, shutil, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).parent
PORT = 8770
# scrcpy's own adb first: a different adb version restarts the adb server and drops the phone mirror
ADB = next(iter(Path(os.environ.get("LOCALAPPDATA", "")).glob("Microsoft/WinGet/Packages/Genymobile.scrcpy*/*/adb.exe")), None) or shutil.which("adb")
USER = os.environ.get("MGP_TIKTOK") or ((HERE / "tiktok_user.txt").read_text(encoding="utf-8").strip() if (HERE / "tiktok_user.txt").exists() else "evora.gp")
NAME_OK = re.compile(r"^[A-Za-z0-9._]{1,40}$")

people = {}  # id -> {id, name, avatar, coins, comments, last, said, follow, seen}
viewers = [0]
lock = threading.Lock()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def touch(u, **kw):
    uid = getattr(u, "display_id", "") or getattr(u, "unique_id", "") or ""
    if not uid:
        return None
    with lock:
        p = people.setdefault(uid, {"id": uid, "name": getattr(u, "nickname", "") or uid, "avatar": "", "coins": 0, "comments": 0, "follow": False, "seen": False, "said": ""})
        try:
            urls = [x for x in (u.avatar_thumb.url_list or []) if x]
            if urls:
                p["avatar"] = urls[0]
        except Exception:
            pass
        p["last"] = time.time()
        for k, v in kw.items():
            if k in ("coins", "comments"):
                p[k] += v
            else:
                p[k] = v
    return p


def tiktok():
    from TikTokLive import TikTokLiveClient
    from TikTokLive.events import CommentEvent, ConnectEvent, FollowEvent, GiftEvent, RoomUserSeqEvent
    while True:
        try:
            asyncio.set_event_loop(asyncio.new_event_loop())
            c = TikTokLiveClient(unique_id="@" + USER.lstrip("@"))

            @c.on(ConnectEvent)
            async def _c(ev):
                log("TikTok bağlandı:", USER)

            @c.on(CommentEvent)
            async def _m(ev):
                touch(ev.user, comments=1, said=(getattr(ev, "comment", "") or "")[:60])

            @c.on(FollowEvent)
            async def _f(ev):
                touch(ev.user, follow=True)

            @c.on(GiftEvent)
            async def _g(ev):
                g = getattr(ev, "gift", None)
                if g is not None and getattr(g, "combo", False) and not getattr(ev, "repeat_end", True):
                    return
                touch(ev.user, coins=int(getattr(g, "diamond_count", 1) or 1) * int(getattr(ev, "repeat_count", 1) or 1))

            @c.on(RoomUserSeqEvent)
            async def _v(ev):
                viewers[0] = int(getattr(ev, "total", 0) or 0) or viewers[0]

            log("TikTok'a bağlanılıyor:", USER)
            async def run():
                task = await c.start(fetch_live_check=False)
                await task  # returns when the connection drops; then reconnect
            asyncio.get_event_loop().run_until_complete(run())
        except Exception as e:
            log("TikTok bekleniyor:", type(e).__name__, str(e)[:80])
        time.sleep(8)


def open_profile(uid):
    if not NAME_OK.match(uid) or not ADB:
        return False
    r = subprocess.run([str(ADB), "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", f"https://www.tiktok.com/@{uid}"], capture_output=True, text=True, timeout=10)
    log("profil açıldı:", uid, (r.stderr or "").strip()[:80])
    return r.returncode == 0


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype):
        b = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            return self.send(200, (HERE.parent / "web" / "panel.html").read_text(encoding="utf-8"), "text/html; charset=utf-8")
        if u.path == "/data":
            with lock:
                return self.send(200, json.dumps({"viewers": viewers[0], "people": list(people.values())}, ensure_ascii=False), "application/json")
        self.send(404, "", "text/plain")

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        uid = (q.get("u") or [""])[0]
        if u.path == "/open":
            ok = open_profile(uid)
            with lock:
                if uid in people:
                    people[uid]["seen"] = True
            return self.send(200 if ok else 400, "ok" if ok else "hata", "text/plain")
        if u.path == "/unseen":
            with lock:
                if uid in people:
                    people[uid]["seen"] = False
            return self.send(200, "ok", "text/plain")
        self.send(404, "", "text/plain")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    log("adb:", ADB or "YOK")
    threading.Thread(target=tiktok, daemon=True).start()
    log(f"panel: http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
