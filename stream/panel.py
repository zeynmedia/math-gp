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
_k = HERE / "sign_key.txt"  # free Euler Stream sign key (gitignored): lifts the daily connection limit
if _k.exists() and _k.read_text(encoding="utf-8").strip():
    os.environ["SIGN_API_KEY"] = _k.read_text(encoding="utf-8").strip()
NAME_OK = re.compile(r"^[A-Za-z0-9._]{1,40}$")

people = {}  # id -> {id, name, avatar, coins, comments, last, said, follow, seen}
viewers = [0]
auto = {"on": True, "secs": 3, "current": "", "note": "", "card": None, "phone": True}
lock = threading.Lock()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


last_event = [time.time()]
SAVE = HERE / "panel-people.json"  # today's followers/gifters survive a panel restart (gitignored)
try:
    _d = json.loads(SAVE.read_text(encoding="utf-8"))
    if _d.get("day") == time.strftime("%Y-%m-%d"):
        people.update(_d.get("people", {}))
except Exception:
    pass


def saver():
    while True:
        time.sleep(10)
        try:
            with lock:
                body = json.dumps({"day": time.strftime("%Y-%m-%d"), "people": people}, ensure_ascii=False)
            SAVE.write_text(body, encoding="utf-8")
        except Exception:
            pass


def touch(u, **kw):
    last_event[0] = time.time()
    uid = getattr(u, "display_id", "") or getattr(u, "unique_id", "") or getattr(u, "nickname", "") or str(getattr(u, "id", "") or "")
    try:  # stream/panel.log: what arrives (gitignored)
        with open(HERE / "panel.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {uid!r} {getattr(u, 'nickname', '')!r} {kw}\n")
    except OSError:
        pass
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
        bio = (getattr(u, "bio_description", "") or "").strip()
        if bio:
            p["bio"] = bio[:160]
        fi = getattr(u, "follow_info", None)
        if fi is not None:
            for k_src, k_dst in (("follower_count", "followers"), ("following_count", "following")):
                v = int(getattr(fi, k_src, 0) or 0)
                if v:
                    p[k_dst] = v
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
                p = touch(ev.user, follow=True)
                if p is not None and "followed" not in p:
                    p["followed"] = time.time()

            @c.on(GiftEvent)
            async def _g(ev):
                g = getattr(ev, "gift", None)
                if g is not None and getattr(g, "combo", False) and not getattr(ev, "repeat_end", True):
                    return
                touch(ev.user, coins=int(getattr(g, "diamond_count", 1) or 1) * int(getattr(ev, "repeat_count", 1) or 1))

            @c.on(RoomUserSeqEvent)
            async def _v(ev):
                last_event[0] = time.time()
                viewers[0] = int(getattr(ev, "total", 0) or 0) or viewers[0]

            log("TikTok'a bağlanılıyor:", USER)
            last_event[0] = time.time()
            async def run():
                task = await c.start(fetch_live_check=False)
                while not task.done():  # a connection from before the LIVE started stays silent: reconnect
                    await asyncio.sleep(10)
                    if time.time() - last_event[0] > 120:
                        log("TikTok 2 dakikadır sessiz, yeniden bağlanıyorum")
                        try:
                            await c.disconnect()
                        except Exception:
                            pass
                        break
            asyncio.get_event_loop().run_until_complete(run())
        except Exception as e:
            log("TikTok bekleniyor:", type(e).__name__, str(e)[:80])
            if "RateLimit" in type(e).__name__:
                log("günlük bağlantı sınırı: stream/sign_key.txt'ye anahtar koy; 5 dakika sonra tekrar")
                time.sleep(300)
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
    steps = [(0.4 * secs, None), (0, (0.75, 0.35)), (0.6 * secs, None)]  # one scroll down to the videos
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


def refresh_list():
    """On the "Yeni takipçiler" screen: pull down to refresh, so viewers see the list update and find themselves."""
    try:
        if not on_list(screen()):
            return False
    except Exception:
        return False
    adb("input", "swipe", "540", "520", "540", "1500", "350")
    time.sleep(1.1)
    return True


def phone_loop():
    """The phone stays on "Yeni takipçiler" and refreshes it every few seconds, so viewers see the list update."""
    while True:
        time.sleep(8)
        if auto["on"] and (not auto["phone"] or not auto["card"] or auto["card"].get("waiting", 0) == 0):
            refresh_list()


GIFT_MIN = 100  # coins: a gift this big goes on screen at once (a rose is 1)


def new_gifter():
    with lock:
        return any(not p["seen"] and p["coins"] >= GIFT_MIN for p in people.values())


def auto_loop():
    """Card mode: every follower (and gifter over the limit) gets a profile card on screen for N seconds,
    first come first served. With auto["phone"] the profile also opens on the phone (old mode)."""
    while True:
        time.sleep(0.3)
        if not auto["on"]:
            auto["card"] = None
            continue
        try:
            with lock:
                un = [p for p in people.values() if not p["seen"]]
                rich = sorted([p for p in un if p["coins"] >= GIFT_MIN], key=lambda p: -p["coins"])
                fol = sorted([p for p in un if p["follow"]], key=lambda p: p.get("followed", p["last"]))
                pick = (rich or fol or [None])[0]
                if pick:
                    pick["seen"] = True
            if not pick:  # the last card stays on screen until someone new arrives
                if auto["card"]:
                    auto["card"]["waiting"] = 0
                continue
            auto["current"] = pick["id"]
            auto["card"] = dict(pick, waiting=max(0, len(rich) + len(fol) - 1))
            log("kart:", pick["id"])
            if auto["phone"]:
                open_profile(pick["id"])
                time.sleep(0.8)
                review(auto["secs"])
                for _ in range(4):  # back until the "Yeni takipçiler" list (a stray tap may have opened a video)
                    adb("input", "keyevent", "4")
                    time.sleep(0.9)
                    if on_list(screen()):
                        break
                time.sleep(1.0)  # the list stays on screen for a moment
            else:
                end = time.time() + auto["secs"]
                while time.time() < end and auto["on"] and (pick["coins"] >= GIFT_MIN or not new_gifter()):
                    time.sleep(0.1)  # a 100+ coin gift cuts in at once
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
        if u.path == "/kart":
            return self.send(200, (HERE.parent / "web" / "kart.html").read_text(encoding="utf-8"), "text/html; charset=utf-8")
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
    threading.Thread(target=phone_loop, daemon=True).start()
    threading.Thread(target=saver, daemon=True).start()
    log(f"panel: http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
