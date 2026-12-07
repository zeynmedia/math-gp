import re
"""Profile review panel: http://127.0.0.1:8770
Lists the LIVE's commenters, gifters and followers; one click opens that viewer's TikTok profile on the phone over adb.
Reads the TikTok username from stream/tiktok_user.txt (or MGP_TIKTOK)."""
import asyncio, json, os, re, shutil, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pets  # viewer pets on the Minecraft farm (stream/pets.py)
import kopru  # bridge battle in the amplified world (stream/kopru.py)
import fuze  # missile war on the NeoForge + Ballistix server (stream/fuze.py)


def game_event(*a, **k):
    pets.event(*a, **k)
    kopru.event(*a, **k)
    fuze.event(*a, **k)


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
auto = {"on": True, "secs": 6, "current": "", "note": "", "card": None, "phone": True, "followers": True, "refresh": True, "scroll": True, "words": False, "queue": 0, "wheel": None, "round_start": 0, "round_end": 0}
lock = threading.Lock()


def log(*a):
    line = " ".join([time.strftime("%H:%M:%S")] + [str(x) for x in a])
    print(line, flush=True)
    try:  # actions go to panel.log too, next to the events
        with open(HERE / "panel.log", "a", encoding="utf-8") as f:
            f.write("# " + line + "\n")
    except OSError:
        pass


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
            p["fstat"] = max(p.get("fstat", 0), int(getattr(fi, "follow_status", 0) or 0))  # >=1: follows the host (not always sent)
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
    from TikTokLive.events import CommentEvent, ConnectEvent, FollowEvent, GiftEvent, LikeEvent, RoomUserSeqEvent, ShareEvent
    while True:
        try:
            asyncio.set_event_loop(asyncio.new_event_loop())
            c = TikTokLiveClient(unique_id="@" + USER.lstrip("@"))

            @c.on(ConnectEvent)
            async def _c(ev):
                log("TikTok bağlandı:", USER)

            @c.on(CommentEvent)
            async def _m(ev):
                text = (getattr(ev, "comment", "") or "")
                common = getattr(ev, "common", None)
                mid = getattr(common, "msg_id", 0) or 0
                if mid and mid in seen_msgs:  # TikTok sometimes delivers the same comment twice
                    return
                if mid:
                    seen_msgs.add(mid)
                    if len(seen_msgs) > 5000:
                        seen_msgs.clear()
                ts = int(getattr(common, "create_time", 0) or 0)  # when it was written (ms), not when it reached us
                p = touch(ev.user, comments=1, said=text[:60], said_at=time.time())
                if p is not None:
                    with lock:
                        p["said_times"] = (p.get("said_times", []) + [time.time()])[-60:]
                        if ASK_RE.search(tr_low(text)) and not p.get("asked"):  # "ben / bana bak / takip ettim" -> in line
                            p["asked"] = time.time()
                if p is not None:
                    guess(p, text, ts)
                    game_event("comment", p, text=text)

            @c.on(LikeEvent)
            async def _l(ev):
                lp = touch(ev.user, liked_at=time.time())
                game_event("like", lp, count=int(getattr(ev, "count", 1) or 1))

            @c.on(FollowEvent)
            async def _f(ev):
                p = touch(ev.user, follow=True)
                if p is not None and "followed" not in p:
                    p["followed"] = time.time()
                game_event("follow", p)

            @c.on(GiftEvent)
            async def _g(ev):
                g = getattr(ev, "gift", None)
                if g is not None and getattr(g, "combo", False) and not getattr(ev, "repeat_end", True):
                    return
                gp = touch(ev.user, coins=int(getattr(g, "diamond_count", 1) or 1) * int(getattr(ev, "repeat_count", 1) or 1))
                if gp is not None:  # any gift: looked at right away (again, if already seen)
                    with lock:
                        gp["seen"] = False
                    game_event("gift", gp, coins=int(getattr(g, "diamond_count", 1) or 1) * int(getattr(ev, "repeat_count", 1) or 1))

            @c.on(ShareEvent)
            async def _sh(ev):
                game_event("share", touch(ev.user, shared_at=time.time()))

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
    pkg = ["-p", APP] if APP else []  # which TikTok opens it (TikTok Lite: com.zhiliaoapp.musically.go)
    r = subprocess.run([str(ADB), "shell", "am", "start", "-a", "android.intent.action.VIEW", *pkg, "-d", f"https://www.tiktok.com/@{uid}"], capture_output=True, text=True, timeout=10)
    log("profil açıldı:", uid, (r.stderr or "").strip()[:80])
    return r.returncode == 0


# which Android device: stream/device.txt (e.g. emulator-5554 for LDPlayer, or the phone's serial)
_dev = HERE / "device.txt"
if _dev.exists() and _dev.read_text(encoding="utf-8").strip():
    os.environ["ANDROID_SERIAL"] = _dev.read_text(encoding="utf-8").strip()
_size = {}
_app = HERE / "tiktok-app.txt"  # package of the TikTok app to open profiles in; empty = the system default
APP = _app.read_text(encoding="utf-8").strip() if _app.exists() else ""


def wh():
    """Screen size of the device (cached a minute), so taps and crops work on any resolution."""
    if time.time() - _size.get("at", 0) > 60:
        try:
            out = subprocess.run([str(ADB), "shell", "wm", "size"], capture_output=True, text=True, timeout=5).stdout
            line = [l for l in out.splitlines() if "size" in l][-1]
            _size.update(W=int(line.split()[-1].split("x")[0]), H=int(line.split()[-1].split("x")[1]), at=time.time())
        except Exception:
            _size.setdefault("W", 1080); _size.setdefault("H", 2316)
    return _size["W"], _size["H"]


def head_box(im):  # the "Yeni takipçiler" header area, as a share of the screen
    w, h = im.size
    return (int(w * 230 / 1080), int(h * 110 / 2316), int(w * 850 / 1080), int(h * 200 / 2316))


def adb(*args):
    if ADB:
        subprocess.run([str(ADB), "shell", *args], capture_output=True, timeout=10)


def focus():
    """The activity in front, e.g. ...TikTokHostActivity (the follower list) or ...SplashActivity (feed/inbox)."""
    if not ADB:
        return ""
    try:
        out = subprocess.run([str(ADB), "shell", "dumpsys", "window"], capture_output=True, timeout=10,
                             text=True, encoding="utf-8", errors="ignore").stdout
        m = re.search(r"mCurrentFocus=Window\{\S+ \S+ (\S+)\}", out)
        return m.group(1) if m else ""
    except Exception:
        return ""


def tap_text(label):
    """Tap the on-screen element whose text starts with label (via uiautomator). True if found."""
    try:
        subprocess.run([str(ADB), "shell", "uiautomator", "dump", "/sdcard/ui.xml"], capture_output=True, timeout=15)
        xml = subprocess.run([str(ADB), "exec-out", "cat", "/sdcard/ui.xml"], capture_output=True, timeout=10).stdout.decode("utf-8", "ignore")
        m = re.search(r'text="' + re.escape(label) + r'[^"]*"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml)
        if not m:
            return False
        x1, y1, x2, y2 = map(int, m.groups())
        adb("input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))
        time.sleep(1.5)
        return True
    except Exception:
        return False


def go_list():
    """If TikTok fell back to the feed or inbox, walk back to Inbox > Activity > "Yeni takipçiler"."""
    try:
        if on_list(screen()):
            return
        if "SplashActivity" not in focus():
            return
        log("liste kayboldu, geri dönülüyor")
        tap_text("Gelen kutusu")
        tap_text("Aktivite ve yeni takipçiler")
        tap_text("Yeni takipçiler")
        log("liste geri geldi" if on_list(screen()) else "liste bulunamadı")
    except Exception as e:
        log("go_list hata:", e)


def review(secs):
    """Look at the profile like a person: top for a moment, scroll down through the videos, back up."""
    W, H = wh()
    x = W // 2
    steps = [(0.4 * secs, None), (0, (0.75, 0.35)), (0.6 * secs, None)]  # one scroll down to the videos
    for wait, swipe in steps:
        if not auto["on"]:
            return
        if swipe and auto.get("scroll"):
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
    return similar(ahash(im.crop(head_box(im))), ahash(ref), 8)


def refresh_list():
    """On the "Yeni takipçiler" screen: pull down to refresh, so viewers see the list update and find themselves."""
    try:
        if not on_list(screen()):
            return False
    except Exception:
        return False
    W, H = wh()
    adb("input", "swipe", str(W // 2), str(int(H * 0.225)), str(W // 2), str(int(H * 0.65)), "350")
    time.sleep(1.1)
    return True


def phone_loop():
    """The phone stays on "Yeni takipçiler" and refreshes it every few seconds, so viewers see the list update."""
    while True:
        time.sleep(10)
        if auto["on"] and auto["phone"] and not auto.get("current"):
            go_list()  # idle check: if TikTok wandered to the feed, bring the list back
        if auto["on"] and auto.get("refresh") and not auto.get("current"):  # idle: keep refreshing too
            refresh_list()


# ---------------------------------------------------------------- word game: first to type the word gets looked at
import random
WORDS = [("kalem", "okul"), ("bulut", "gökyüzü"), ("kedi", "hayvan"), ("elma", "meyve"), ("kitap", "okul"), ("deniz", "tatil"),
         ("çorba", "yemek"), ("araba", "trafik"), ("telefon", "cep"), ("güneş", "gökyüzü"), ("şemsiye", "yağmur"), ("simit", "kahvaltı"),
         ("futbol", "spor"), ("gitar", "müzik"), ("ayna", "ev"), ("kaplan", "hayvan"), ("karpuz", "yaz"), ("yastık", "yatak"),
         ("bilgisayar", "teknoloji"), ("pasta", "doğum günü"), ("kamera", "fotoğraf"), ("uçak", "havalimanı"), ("balık", "deniz"),
         ("çiçek", "bahçe"), ("kahve", "sabah"), ("ayakkabı", "giyim"), ("köprü", "istanbul"), ("dondurma", "yaz"), ("tren", "yolculuk"),
         ("kurabiye", "tatlı"), ("penguen", "hayvan"), ("bisiklet", "pedal"), ("anahtar", "kapı"), ("saat", "zaman"), ("yıldız", "gece"),
         ("ekmek", "fırın"), ("muz", "meyve"), ("tavşan", "hayvan"), ("piyano", "müzik"), ("çanta", "okul"), ("lamba", "ışık"),
         ("kar", "kış"), ("orman", "ağaç"), ("mantı", "yemek"), ("baklava", "tatlı"), ("aslan", "hayvan"), ("gözlük", "göz"),
         ("televizyon", "ev"), ("kumsal", "deniz"), ("yumurta", "kahvaltı"), ("portakal", "meyve"), ("kelebek", "böcek"), ("roket", "uzay")]
try:  # stream/kelimeler.txt: "kelime;ipucu" per line, overrides the built-in list
    _w = [tuple(x.strip().split(";", 1)) for x in (HERE / "kelimeler.txt").read_text(encoding="utf-8").splitlines() if ";" in x and not x.startswith("#")]
    if len(_w) > 20:
        WORDS = [(w.strip().lower(), h.strip()) for w, h in _w]
except OSError:
    pass
seen_msgs = set()
game = {"cands": {}, "decide_at": 0, "word": "", "hint": "", "letters": "", "open": [], "since": 0, "winners": [], "last": None, "solved_at": 0}


def tr_low(t):
    return t.replace("I", "ı").replace("İ", "i").lower().strip(" .!?,'\"")


def fold(t):  # simit = Simit = SİMİT = SIMIT; "çorba" = "corba"
    t = tr_low(t).replace("ı", "i")
    return t.translate(str.maketrans("ğşçöü", "gscou")).replace(" ", "")


def tr_up(t):
    return t.replace("i", "İ").replace("ı", "I").upper()


def new_word():
    used = game.setdefault("used", [])
    fresh = [x for x in WORDS if x[0] not in used] or [x for x in WORDS if x[0] != game["word"]]
    if len(fresh) == len(WORDS):
        used.clear()
    w, h = random.choice(fresh)
    used.append(w)
    letters = list(w.replace(" ", ""))
    while "".join(letters) == w.replace(" ", "") and len(set(w)) > 1:
        random.shuffle(letters)
    game.update(word=w, hint=h, letters=tr_up("".join(letters)), open=[], since=time.time())
    log("yeni kelime:", w)


def game_loop():
    """Every 15 s one more letter of the answer opens; a solved word is replaced after 6 s."""
    new_word()
    while True:
        time.sleep(1)
        with lock:
            if game["decide_at"] and time.time() >= game["decide_at"] and game["cands"]:
                decide()
            if game["solved_at"] and time.time() - game["solved_at"] > 6:
                game["solved_at"] = 0
                new_word()
            elif not game["solved_at"] and len(game["open"]) < len(game["word"]) - 1 and time.time() - game["since"] > 15 * (len(game["open"]) + 1):
                closed = [i for i in range(len(game["word"])) if i not in game["open"] and game["word"][i] != " "]
                game["open"].append(random.choice(closed))


def guess(p, text, ts=0):
    with lock:
        if not auto.get("words") or game["solved_at"] or not game["word"]:
            return
        if fold(text) != fold(game["word"]):
            return
        if p["id"] in game["winners"] or p.get("won"):  # one win per person
            game["warn"] = {"name": p["name"], "at": time.time(), "kind": "used"}
            return
        if not (p.get("follow") or p.get("fstat", 0) >= 1):  # must follow the host; the chance is not used up
            game["warn"] = {"name": p["name"], "at": time.time(), "kind": "follow"}
            log("bildi ama takip etmiyor:", p["id"])
            return
        # TikTok delivers comments in batches, out of order: collect the correct ones for 2 s, then the earliest written wins
        if p["id"] not in game["cands"]:
            game["cands"][p["id"]] = (ts or int(time.time() * 1000), len(game["cands"]), p)
        if not game["decide_at"]:
            game["decide_at"] = time.time() + 2.0
        log("doğru:", p["id"], ts)


def decide():
    """Called from game_loop with the lock held."""
    ts, _, p = min(game["cands"].values(), key=lambda x: (x[0], x[1]))
    game["cands"] = {}
    game["decide_at"] = 0
    if True:
        game["winners"].append(p["id"])
        game["solved_at"] = time.time()
        game["last"] = {"id": p["id"], "name": p["name"], "avatar": p.get("avatar", ""), "word": game["word"]}
        p["won"] = game["word"]
        p["seen"] = False  # goes to the front of the queue
        p["winner_at"] = time.time()
    log("bildi:", p["id"], game["word"])


ACTIVE_N, ACTIVE_S = 1, 60
WHEEL_N = 5  # this many followers waiting: spin a wheel instead of first-come-first-served
GIFT_MIN = 1  # coins: any gift goes on screen at once


def new_gifter():
    with lock:
        return any(not p["seen"] and (p["coins"] >= GIFT_MIN or p.get("winner_at")) for p in people.values())


STARTED = time.time()
SPAM_S = 120  # queue order: most comments in this many seconds first, then who came first
LIST_HOLD = 3.0  # seconds on the refreshed "Yeni takipçiler" list after every profile
POOL_S = 60  # a follower waits at most a minute for their turn, then drops out: the line never piles up


ASK_RE = re.compile(r"(^|[^a-z])(ben+|bana|bak|benim|banada|bende|takipettim|tkp|takip)")


def pool_now():  # followers and people who asked ("ben", "bana bak"), in the order they came; asks before start don't count
    def t(p):
        return min(x for x in (p.get("followed") if p["follow"] else None, p.get("asked")) if x)
    since = time.time() - SPAM_S

    def recent(p):  # comments in the last 2 minutes: the most active one goes first
        return sum(1 for x in p.get("said_times", []) if x >= since)
    return sorted([p for p in people.values() if not p["seen"] and (p["follow"] or p.get("asked", 0) >= STARTED)],
                  key=lambda p: (-recent(p), t(p)))


def viewers_now():
    try:
        return int(viewers[0] or 0)
    except Exception:
        return 0


LITE = APP.endswith(".go")
ROW_Y0, ROW_DY, ROW_N = 208 / 1600, 144 / 1600, 9  # rows of "Yeni takipçiler" as a share of the screen height


def tap_row(pick):
    """Lite: on the list, newest follower is the top row; tap this person's row. Only followers are on the list."""
    if not pick["follow"] or not pick.get("followed"):
        log("lite: listede yok, atlandı:", pick["id"])
        return False
    if not refresh_list():  # fresh list, so the newest follows are at the top
        return False
    time.sleep(0.8)
    with lock:
        row = sum(1 for p in people.values() if p["follow"] and p.get("followed", 0) > pick["followed"])
    if row >= ROW_N:
        log("lite: listede çok aşağıda, atlandı:", pick["id"], row)
        return False
    W, H = wh()
    adb("input", "tap", str(int(W * 0.4)), str(int(H * (ROW_Y0 + row * ROW_DY))))
    time.sleep(1.5)
    if on_list(screen()):
        log("lite: satır açılmadı:", pick["id"], row)
        return False
    log("lite: satır", row, "açıldı:", pick["id"])
    return True


def show(pick, waiting):
    v = viewers_now()  # more viewers -> faster, so the line keeps moving
    base = auto["secs"] if v < 20 else 4 if v < 50 else 3 if v < 100 else 2
    secs = base + (3 if pick.get("coins", 0) >= GIFT_MIN else 0)  # gifters get 3 s more
    auto["secs_now"] = secs
    auto["current"] = pick["id"]
    auto["card"] = dict(pick, waiting=waiting)
    log("kart:", pick["id"])
    if auto["phone"]:
        if LITE:
            if not tap_row(pick):  # TikTok Lite ignores profile links: tap the follower's row on the list instead
                auto["current"] = ""
                return
        else:
            open_profile(pick["id"])
            time.sleep(1.5)
            try:
                if on_list(screen()):  # still on the list: the link didn't take, try once more
                    log("profil açılmadı, tekrar:", pick["id"])
                    open_profile(pick["id"])
                    time.sleep(1.5)
            except Exception:
                pass
        time.sleep(0.3)
        review(secs)
        for _ in range(4):  # back until the "Yeni takipçiler" list (a stray tap may have opened a video)
            if "TikTokHostActivity" in focus() or "SplashActivity" in focus():
                break  # never press back on the list itself: that drops to the For You feed
            adb("input", "keyevent", "4")
            time.sleep(0.9)
            if on_list(screen()):
                break
        go_list()
        auto["current"] = ""
        refresh_list()  # back on "Yeni takipçiler": pull it down so newcomers see their own name appear
        time.sleep(LIST_HOLD)  # the list is the main screen: it stays a few seconds between profiles
    else:
        time.sleep(secs)


def auto_loop():
    """No waiting: a new follower is looked at right away; if several piled up while one was being looked at,
    the wheel picks one of them at once. Big gifts (and word-game winners) go first."""
    while True:
        time.sleep(0.25)
        if not auto["on"]:
            continue
        try:
            with lock:
                un = [p for p in people.values() if not p["seen"]]
                rich = [p for p in un if p.get("winner_at")] + sorted([p for p in un if p["coins"] >= GIFT_MIN and not p.get("winner_at")], key=lambda p: -p["coins"])
                pool = pool_now() if auto.get("followers") else []
                auto["queue"] = len(pool)
                spin = None
                if rich:
                    pick = rich[0]
                elif pool and not auto.get("wheel_on"):
                    pick = pool[0]  # first come, first served
                    if LITE:  # only list rows can be opened: newest follower first, others too far down get dropped
                        fl = [p for p in pool if p["follow"] and p.get("followed")]
                        pick = max(fl, key=lambda p: p["followed"]) if fl else None
                        for p in pool:
                            if p is not pick and (not p["follow"] or time.time() - p.get("followed", 0) > 120):
                                p["seen"] = True
                elif len(pool) == 1:
                    pick = pool[0]
                elif pool:
                    pick = random.choice(pool)
                    others = [p for p in pool if p is not pick]
                    random.shuffle(others)
                    spin = {"at": time.time(), "winner": pick["id"], "names": [{"id": p["id"], "name": p["name"], "avatar": p.get("avatar", ""), "coins": p.get("coins", 0)} for p in others[:11] + [pick]]}
                else:
                    pick = None
                if pick:
                    pick["seen"] = True
                    pick.pop("winner_at", None)
            if not pick:
                continue
            if spin:
                auto["wheel"] = spin
                time.sleep(2.0)  # the wheel spins on screen first
            show(pick, max(0, len(pool) - 1))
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
        if u.path == "/kelime":
            return self.send(200, (HERE.parent / "web" / "kelime.html").read_text(encoding="utf-8"), "text/html; charset=utf-8")
        if u.path == "/kart":
            return self.send(200, (HERE.parent / "web" / "kart.html").read_text(encoding="utf-8"), "text/html; charset=utf-8")
        if u.path == "/":
            return self.send(200, (HERE.parent / "web" / "panel.html").read_text(encoding="utf-8"), "text/html; charset=utf-8")
        if u.path == "/data":
            with lock:
                g = {k: game[k] for k in ("hint", "letters", "last", "solved_at")}
                w = game.get("warn")
                g["warn"] = w["name"] if w and time.time() - w["at"] < 6 and not game["solved_at"] else ""
                g["warnkind"] = (w or {}).get("kind", "")
                g["mask"] = " ".join(" " if c == " " else tr_up(c) if i in game["open"] or game["solved_at"] else "_" for i, c in enumerate(game["word"]))
                g["winners"] = len(game["winners"])
                return self.send(200, json.dumps({"viewers": viewers[0], "people": list(people.values()), "auto": auto, "game": g}, ensure_ascii=False), "application/json")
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
        if u.path == "/ref":  # the device is on "Yeni takipçiler" now: remember its header as the list screen
            im = screen()
            im.crop(head_box(im)).save(REF)
            log("liste ekranı kaydedildi", im.size)
            return self.send(200, "ok", "text/plain")
        if u.path == "/reset":  # empty the line: everyone so far counts as looked at
            with lock:
                for p in people.values():
                    p["seen"] = True
                    p.pop("winner_at", None)
                auto["card"] = None
                auto["current"] = ""
                auto["queue"] = 0
            log("sıra sıfırlandı")
            return self.send(200, "ok", "text/plain")
        if u.path == "/unseen":
            with lock:
                if uid in people:
                    people[uid]["seen"] = False
            return self.send(200, "ok", "text/plain")
        if u.path == "/oyun_test":  # fake viewer event for the Minecraft games only (no pets, no queue): ?kind=gift&name=Test&coins=5&text=füze
            name = (q.get("name") or ["TEST"])[0]
            kw = {k: (q.get(k) or [""])[0] for k in ("text", "coins", "count") if q.get(k)}
            fake = {"id": "test_" + name, "name": name, "avatar": "", "follow": False}
            kind = (q.get("kind") or ["comment"])[0]
            kopru.event(kind, fake, **kw)
            fuze.event(kind, fake, **kw)
            log("oyun testi:", kind, name, kw)
            return self.send(200, "ok", "text/plain")
        self.send(404, "", "text/plain")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    log("adb:", ADB or "YOK")
    threading.Thread(target=tiktok, daemon=True).start()
    threading.Thread(target=auto_loop, daemon=True).start()
    threading.Thread(target=phone_loop, daemon=True).start()
    threading.Thread(target=saver, daemon=True).start()
    threading.Thread(target=game_loop, daemon=True).start()
    if (HERE.parent / "minecraft" / "rcon.txt").exists():
        def pet_winner(uid):  # the round's biggest pet: its owner's profile is looked at next
            with lock:
                if uid in people:
                    people[uid]["winner_at"] = time.time()
                    people[uid]["seen"] = False
        pets.start(log, pet_winner)
        kopru.start(log)
        fuze.start(log, pet_winner)
        log("pet çiftliği: açık (Minecraft sunucusu: MINECRAFT.bat)")
    log(f"panel: http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
