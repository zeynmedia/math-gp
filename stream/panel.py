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
auto = {"on": False, "secs": 10, "current": "", "note": ""}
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


def adb(*args):
    if ADB:
        subprocess.run([str(ADB), "shell", *args], capture_output=True, timeout=10)


def review(secs):
    """Look at the profile like a person: top for a moment, scroll down through the videos, back up."""
    W, H = 1080, 2316
    try:
        out = subprocess.run([str(ADB), "shell", "wm", "size"], capture_output=True, text=True, timeout=5).stdout
        W, H = map(int, out.strip().split()[-1].split("x"))
    except Exception:
        pass
    x = W // 2
    steps = [(0.35 * secs, None), (0, (0.75, 0.35)), (0.3 * secs, None), (0, (0.75, 0.40)), (0.2 * secs, None), (0, (0.30, 0.85)), (0.15 * secs, None)]
    for wait, swipe in steps:
        if not auto["on"]:
            return
        if swipe:
            adb("input", "swipe", str(x), str(int(H * swipe[0])), str(x), str(int(H * swipe[1])), "450")
        end = time.time() + wait
        while time.time() < end and auto["on"]:
            time.sleep(0.1)


def screen():
    """Phone screenshot as a grayscale PIL image."""
    from io import BytesIO
    from PIL import Image
    png = subprocess.run([str(ADB), "exec-out", "screencap", "-p"], capture_output=True, timeout=10).stdout
    return Image.open(BytesIO(png)).convert("L")


def ahash(im):
    small = im.resize((16, 8))
    px = list(small.getdata())
    avg = sum(px) / len(px)
    return sum(1 << i for i, v in enumerate(px) if v > avg)


def similar(a, b, tol=10):
    return bin(a ^ b).count("1") <= tol


REF = HERE / "takipci-ekrani.png"  # the "Yeni takipçiler" header, cropped at (230,110)-(850,200) on 1080x2316
ROW0, STEP, ROWS, ROW_X = 430, 220, 8, 330


def on_list(im):
    from PIL import Image
    ref = Image.open(REF).convert("L")
    return similar(ahash(im.crop((230, 110, 850, 200))), ahash(ref), 8)


def auto_loop():
    """Auto mode on the phone's "Yeni takipçiler" screen: tap the first follower not looked at yet, look at the
    profile (scroll down and up), back to the list, next. When every row on screen is done: pull to refresh, wait."""
    seen_rows = []  # ahash of avatar+name crops already reviewed
    while True:
        time.sleep(0.5)
        if not auto["on"]:
            continue
        try:
            im = screen()
            if not on_list(im):
                adb("input", "keyevent", "4")  # maybe still on a profile: one back
                time.sleep(1.2)
                im = screen()
                if not on_list(im):
                    auto["on"] = False
                    auto["note"] = "Telefon 'Yeni takipçiler' ekranında değil: o ekranı aç, sonra Otomatik'e bas"
                    log(auto["note"])
                    continue
            auto["note"] = ""
            pick = None
            for i in range(ROWS):
                y = ROW0 + i * STEP
                h = ahash(im.crop((0, y - 100, 680, y + 100)))
                if not any(similar(h, s) for s in seen_rows):
                    pick = (i, y, h)
                    break
            if pick is None:  # all done: refresh the list and wait for new followers
                adb("input", "swipe", "540", "500", "540", "1500", "400")
                end = time.time() + 6
                while time.time() < end and auto["on"]:
                    time.sleep(0.2)
                continue
            i, y, h = pick
            seen_rows.append(h)
            del seen_rows[:-400]
            auto["current"] = f"liste #{i + 1}"
            log("inceleniyor: satır", i + 1)
            adb("input", "tap", str(ROW_X), str(y))
            time.sleep(1.5)
            review(auto["secs"])
            adb("input", "keyevent", "4")  # back to the list
            time.sleep(1.2)
        except Exception as e:
            log("otomatik hata:", type(e).__name__, str(e)[:80])
            time.sleep(2)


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
                return self.send(200, json.dumps({"viewers": viewers[0], "people": list(people.values()), "auto": auto}, ensure_ascii=False), "application/json")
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
        if u.path == "/auto":
            auto["on"] = (q.get("on") or ["0"])[0] == "1"
            secs = (q.get("secs") or [""])[0]
            if secs.isdigit():
                auto["secs"] = max(3, min(60, int(secs)))
            log("otomatik:", auto["on"], auto["secs"], "sn")
            return self.send(200, "ok", "text/plain")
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
    threading.Thread(target=auto_loop, daemon=True).start()
    log(f"panel: http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
