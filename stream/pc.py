"""Math GP on a normal Windows PC, no OBS: an invisible (headless) Chrome draws the game on the GPU, its frames are
captured over the DevTools protocol and pushed to YouTube with ffmpeg, and YouTube live chat is fed in with
chat-downloader. Nothing opens on screen, so the PC stays usable; it only must not go to sleep.

    python stream/pc.py              # asks for the stream key once, stores it in stream/key.txt (git-ignored)

Live Turkish commentary (stream/commentary.py) is mixed in when an ElevenLabs key is set, and the same picture goes
to TikTok LIVE too when stream/tiktok.txt holds its RTMP address; both are entered with stream/ses-anahtari.ps1.
TikTok comments join the game when MGP_TIKTOK (or stream/tiktok_user.txt) names the TikTok account (@user).

Options (env): MGP_CHANNEL (default https://www.youtube.com/@nukieer/live), MGP_OUT=720 or 1080 (stream height
1280 or 1920), MGP_FPS (30), MGP_QUERY (extra game params, e.g. latency=4).
"""
import base64
import functools
import http.server
import json
import urllib.parse
import os
import queue
import random
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import websocket  # websocket-client

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commentary import RATE as VOICE_RATE, Commentator  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
BOARD = ROOT / "data" / "leaderboard.json"
KEYFILE = Path(__file__).with_name("key.txt")
TIKTOK_FILE = Path(__file__).with_name("tiktok.txt")
TIKTOK_USER_FILE = Path(__file__).with_name("tiktok_user.txt")
RADIO_FILE = Path(__file__).with_name("radio.txt")
PORT, DEBUG_PORT, VOICE_PORT, SPEAKER_PORT = 8765, 9333, 8766, 8767
# MGP_SPEAKERS=1: the stream's own sound (music + commentary) also plays on this PC's speakers, so an app that captures
# the screen and system audio (TikTok LIVE Studio) carries it. Uses ffplay, which ships with ffmpeg.
# MGP_MODE=window: the game in a normal Chrome window on this PC for TikTok LIVE Studio to capture; no YouTube output,
# ffmpeg only mixes music + commentary for the speakers.
WINDOW = os.environ.get("MGP_MODE") == "window"
GAME = os.environ.get("MGP_GAME") or "mathgp"
SPEAKERS = os.environ.get("MGP_SPEAKERS") == "1" or WINDOW
FPS = int(os.environ.get("MGP_FPS") or 30)
OUT_H = 1920 if os.environ.get("MGP_OUT") == "1080" else 1280
OUT_W = OUT_H * 9 // 16
CHANNEL = os.environ.get("MGP_CHANNEL") or "https://www.youtube.com/@nukieer/live"
# MGP_MODE=gpu: a dedicated machine with a modern NVIDIA card (e.g. RTX 3060) and a portrait 1080x1920 display
# (real monitor turned to portrait or a virtual display). Chrome runs full screen on it and ffmpeg grabs that
# display on the GPU (ddagrab) and encodes with NVENC: full quality at 60 fps instead of the ~19 fps screencast.
GPU = os.environ.get("MGP_MODE") == "gpu"
if GPU:
    FPS, OUT_W, OUT_H = int(os.environ.get("MGP_FPS") or 60), 1080, 1920
DISPLAY_IDX = int(os.environ.get("MGP_DISPLAY") or 0)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def find_chrome():
    for p in [
        os.environ.get("MGP_CHROME"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]:
        if p and Path(p).exists():
            return p
    sys.exit("Chrome bulunamadı (MGP_CHROME ile yolunu verebilirsin)")


def serve_web():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def end_headers(self):  # the Chrome profile is reused, so never serve it yesterday's game files
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

    handler = functools.partial(Quiet, directory=str(WEB))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()


class Page:
    """Minimal DevTools client: evaluate JS and receive screencast frames."""

    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, max_size=None, suppress_origin=True)
        self.lock = threading.Lock()
        self.next_id = 0
        self.results = {}
        self.frame = None
        self.frames = 0
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("method") == "Page.screencastFrame":
                p = msg["params"]
                self.frame = base64.b64decode(p["data"])
                self.frames += 1
                self.send("Page.screencastFrameAck", {"sessionId": p["sessionId"]}, wait=False)
            elif "id" in msg:
                self.results[msg["id"]] = msg

    def send(self, method, params=None, wait=True):
        with self.lock:
            self.next_id += 1
            i = self.next_id
            self.ws.send(json.dumps({"id": i, "method": method, "params": params or {}}))
        if not wait:
            return None
        for _ in range(300):
            if i in self.results:
                return self.results.pop(i).get("result")
            time.sleep(0.02)
        return None

    def eval(self, js):
        r = self.send("Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True})
        return (r or {}).get("result", {}).get("value")


def display_origin():
    """Top-left of the display ffmpeg will grab, so the Chrome window can be opened on it."""
    try:
        import ctypes
        from ctypes import wintypes

        rects = []
        cb = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
        ctypes.windll.user32.EnumDisplayMonitors(0, 0, cb(lambda h, d, r, l: rects.append((r.contents.left, r.contents.top)) or 1), 0)
        return rects[DISPLAY_IDX] if DISPLAY_IDX < len(rects) else (0, 0)
    except Exception:
        return 0, 0


def shape_window(pid, w=576, h=1040):
    """Chrome keeps the profile's last window size and ignores --window-size, so set the 9:16 frame by hand."""
    try:
        import ctypes
        from ctypes import wintypes

        user32, found = ctypes.windll.user32, []
        cb = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def each(hwnd, _):
            p = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
            if p.value == pid and user32.IsWindowVisible(hwnd):
                found.append(hwnd)
            return True

        user32.EnumWindows(cb(each), 0)
        for hwnd in found:
            user32.ShowWindow(hwnd, 9)
            user32.MoveWindow(hwnd, 0, 0, w, h, True)
    except Exception as e:
        log("pencere boyutlanamadı:", e)


def start_chrome():
    chrome = find_chrome()
    profile = ROOT / ".chrome-profile"
    if GPU:
        x, y = display_origin()
        mode = ["--kiosk", f"--window-position={x},{y}", "--window-size=1080,1920", "--start-fullscreen", "--disable-session-crashed-bubble", "--noerrdialogs"]
    elif WINDOW:  # 9:16 window on the left of a 1080p screen, no browser bars; LIVE Studio captures it
        mode = ["--app=about:blank", "--window-position=0,0", "--window-size=576,1024", "--disable-session-crashed-bubble", "--noerrdialogs"]
    else:
        mode = ["--headless=new", "--window-size=720,1280", "--mute-audio"]
    args = [chrome, *mode, f"--remote-debugging-port={DEBUG_PORT}", f"--user-data-dir={profile}",
            "--autoplay-policy=no-user-gesture-required", "--disable-background-timer-throttling",
            "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows", "--ignore-gpu-blocklist", "--enable-gpu-rasterization",
            *([] if WINDOW else ["about:blank"])]
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{DEBUG_PORT}/json"))
            page = next(t for t in targets if t["type"] == "page")
            return proc, Page(page["webSocketDebuggerUrl"])
        except Exception:
            time.sleep(0.2)
    sys.exit("Chrome açılamadı")


def chat_reader(out: queue.Queue):
    from chat_downloader import ChatDownloader

    while True:
        try:
            kinds = ["text_message", "paid_message", "paid_sticker", "membership_item"] if GAME == "yutarim" else ["text_message"]
            chat = ChatDownloader().get_chat(CHANNEL, message_types=kinds, inactivity_timeout=600)
            log("sohbete bağlandı:", getattr(chat, "title", CHANNEL))
            for m in chat:
                ts = m.get("timestamp")
                author = m.get("author") or {}
                name = author.get("name") or "someone"
                if GAME == "yutarim":  # YUTARIM takes rich events: photo, Super Chat = gift, new member = follow
                    imgs = sorted(author.get("images") or [], key=lambda i: i.get("width") or 0)
                    av = (imgs[-1].get("url") or "") if imgs else ""
                    if "=s" in av:  # ask YouTube for a sharp 256px photo
                        av = av.split("=s")[0] + "=s256-c-k-c0x00ffffff-no-rj"
                    e = {"type": "comment", "name": name, "id": name, "avatar": av, "text": m.get("message") or ""}
                    mt = m.get("message_type")
                    if mt in ("paid_message", "paid_sticker"):
                        amount = float((m.get("money") or {}).get("amount") or 1)
                        e.update(type="gift", gift="Super Chat", diamonds=max(5, int(amount)), count=1)
                    elif mt == "membership_item":
                        e.update(type="follow")
                    try:  # stream/youtube.log: proof that chat arrives (gitignored)
                        with open(Path(__file__).with_name("youtube.log"), "a", encoding="utf-8") as f:
                            f.write(f"{time.strftime('%H:%M:%S')} {e['type']} {name} {e.get('text', '')[:40]}\n")
                    except OSError:
                        pass
                    out.put(("__tt__", e, None))
                    continue
                out.put((name, m.get("message") or "", ts / 1000 if ts else None))
        except Exception as e:  # not live yet, or a network blip
            log("sohbet bekleniyor:", type(e).__name__)
        time.sleep(20)


_SIGN = Path(__file__).with_name("sign_key.txt")  # free Euler Stream sign key (gitignored)
if _SIGN.exists() and _SIGN.read_text(encoding="utf-8").strip():
    os.environ["SIGN_API_KEY"] = _SIGN.read_text(encoding="utf-8").strip()


def tiktok_reader(out: queue.Queue):
    """TikTok LIVE through the unofficial TikTokLive library: comments, likes, follows, shares and gifts, each with the
    viewer's name and profile photo. They reach the page as window.ttEvent(...) (Plaka Savaşı) or chat (Math GP)."""
    user = os.environ.get("MGP_TIKTOK") or (TIKTOK_USER_FILE.read_text(encoding="utf-8").strip() if TIKTOK_USER_FILE.exists() else "")
    if not user or user.lower() == "off":
        return
    try:
        from TikTokLive import TikTokLiveClient
        from TikTokLive.events import CommentEvent, FollowEvent, GiftEvent, JoinEvent, LikeEvent, ShareEvent
    except ImportError:
        log("TikTok yorumları kapalı: pip install TikTokLive")
        return
    import asyncio

    last_event = [time.time()]
    while True:
        try:
            asyncio.set_event_loop(asyncio.new_event_loop())
            client = TikTokLiveClient(unique_id=user if user.startswith("@") else "@" + user)

            def who(u):
                name = getattr(u, "nickname", None) or getattr(u, "display_id", None) or "tiktok"
                avatar = ""
                for field in ("avatar_large", "avatar_medium", "avatar_thumb"):  # biggest photo first (thumb is 100px)
                    try:
                        urls = [x for x in (getattr(u, field).url_list or []) if x]
                    except Exception:
                        urls = []
                    if urls:
                        avatar = next((x for x in urls if ".jpeg" in x or ".jpg" in x or ".webp" in x), urls[0])
                        break
                return {"name": name, "id": getattr(u, "display_id", "") or "", "avatar": avatar}

            def put(kind, ev, **extra):
                last_event[0] = time.time()
                e = {"type": kind, **who(ev.user), **extra}
                out.put(("__tt__", e, None))
                try:  # stream/tiktok.log: proof that TikTok events arrive (gitignored)
                    with open(Path(__file__).with_name("tiktok.log"), "a", encoding="utf-8") as f:
                        f.write(f"{time.strftime('%H:%M:%S')} {kind} {e['name']} {str(extra)[:60]}\n")
                except OSError:
                    pass

            from TikTokLive.events import ConnectEvent

            @client.on(ConnectEvent)
            async def on_connect(ev):
                log("TikTok bağlandı:", user)
                try:  # the streamer's own photo for their cell
                    owner = (client.room_info or {}).get("owner") or {}
                    av = ((owner.get("avatar_thumb") or {}).get("url_list") or [""])[0]
                    if av:
                        out.put(("__tt__", {"type": "host", "name": user.lstrip("@"), "id": user.lstrip("@"), "avatar": av}, None))
                except Exception:
                    pass
                with open(Path(__file__).with_name("tiktok.log"), "a", encoding="utf-8") as f:
                    f.write(f"{time.strftime('%H:%M:%S')} BAGLANDI {user}\n")

            @client.on(CommentEvent)
            async def on_comment(ev):
                put("comment", ev, text=getattr(ev, "comment", None) or getattr(ev, "content", "") or "")

            @client.on(LikeEvent)
            async def on_like(ev):
                put("like", ev, count=int(getattr(ev, "count", 1) or 1))

            @client.on(FollowEvent)
            async def on_follow(ev):
                put("follow", ev)

            @client.on(JoinEvent)
            async def on_join(ev):  # a viewer entering the LIVE joins the game at once
                if getattr(ev, "user", None) is not None:
                    put("join", ev)

            from TikTokLive.events import RoomUserSeqEvent

            @client.on(RoomUserSeqEvent)
            async def on_viewers(ev):  # current viewer count: the profile overlay scales its minimum gift with it
                n = int(getattr(ev, "total", 0) or 0)
                if n > 0:
                    out.put(("__tt__", {"type": "viewers", "count": n}, None))

            @client.on(ShareEvent)
            async def on_share(ev):
                put("share", ev)

            @client.on(GiftEvent)
            async def on_gift(ev):
                gift = getattr(ev, "gift", None)
                if gift is not None and getattr(gift, "combo", False) and not getattr(ev, "repeat_end", True):
                    return  # streaked gifts count once, when the streak ends
                put("gift", ev, gift=getattr(gift, "name", ""), diamonds=int(getattr(gift, "diamond_count", 1) or 1) * int(getattr(ev, "repeat_count", 1) or 1))

            log("TikTok yorumlarına bağlanılıyor:", user)

            async def watched():
                # a connection made before the stream started stays on the old room and goes silent:
                # after 3 quiet minutes, drop it and reconnect (the new room is picked up then)
                task = await client.start(fetch_live_check=False)  # its live check reports live rooms as offline
                while not task.done():
                    await asyncio.sleep(10)
                    if time.time() - last_event[0] > 180:
                        log("TikTok 3 dakikadır sessiz, yeniden bağlanıyorum")
                        try:
                            await client.disconnect()
                        except Exception:
                            pass
                        break

            last_event[0] = time.time()
            asyncio.get_event_loop().run_until_complete(watched())
        except Exception as e:  # not live yet, sign server busy, network
            log("TikTok sohbet bekleniyor:", type(e).__name__, str(e)[:80])
        time.sleep(8)


def tiktok_url():
    u = TIKTOK_FILE.read_text(encoding="utf-8").strip() if TIKTOK_FILE.exists() else ""
    return u if u.startswith("rtmp") else ""


def encoder_args():
    """Prefer the graphics card's encoder; old cards or drivers fall back to the CPU."""
    test = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"], capture_output=True)
    if test.returncode == 0:
        log("kodlayıcı: NVIDIA NVENC")
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "cbr", "-b:v", "9000k" if GPU else "4500k", "-maxrate", "9000k" if GPU else "4500k", "-bufsize", "18000k"]
    log("kodlayıcı: işlemci (libx264)")
    return ["-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency", "-b:v", "3500k", "-maxrate", "3500k", "-bufsize", "7000k"]


MIC_FILE = Path(__file__).with_name("mic.txt")


def find_mic():
    """The microphone whose voice ducks the music: MGP_MIC or stream/mic.txt (a DirectShow device name), only if
    it is plugged in right now. "off" turns it off."""
    want = (os.environ.get("MGP_MIC") or (MIC_FILE.read_text(encoding="utf-8").strip() if MIC_FILE.exists() else "")).strip()
    if not want or want.lower() == "off":
        return ""
    try:
        listing = subprocess.run(["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                                 capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15).stderr
    except Exception:
        return ""
    return want if f'"{want}"' in listing else ""


def start_ffmpeg(key, enc, voice=False):
    tracks = sorted((WEB / "assets" / "music").glob("*.mp3"))
    random.shuffle(tracks)
    lst = ROOT / "music.txt"
    lst.write_text("".join(f"file '{t.as_posix()}'\n" for _ in range(200) for t in tracks), encoding="utf-8")
    # MGP_MUSIC_URL (or stream/radio.txt): an internet radio stream instead of the CC0 tracks. Copyrighted hits on a
    # live stream get it muted or taken down (YouTube Content ID, TikTok), so pick a station that allows it.
    radio = os.environ.get("MGP_MUSIC_URL") or (RADIO_FILE.read_text(encoding="utf-8").strip() if RADIO_FILE.exists() and WINDOW else "")
    music_in = (["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5", "-i", radio] if radio
                else ["-f", "concat", "-safe", "0", "-i", str(lst)])
    if GPU:  # grab the portrait display on the GPU; frames stay in video memory until NVENC
        video_in = ["-f", "lavfi", "-i", f"ddagrab=output_idx={DISPLAY_IDX}:framerate={FPS}:draw_mouse=0"]
        vf = ["-vf", f"scale_d3d11={OUT_W}:{OUT_H}"] if os.environ.get("MGP_SCALE") else []
    else:
        # stamp frames with the wall clock and let the fps filter repeat/drop to exactly FPS: if Python hands frames
        # over late, the stream still runs in real time instead of falling behind (YouTube: "not receiving enough video")
        video_in = ["-use_wallclock_as_timestamps", "1", "-f", "image2pipe", "-c:v", "mjpeg", "-i", "-"]
        vf = ["-vf", f"fps={FPS},scale={OUT_W}:{OUT_H},format=yuv420p"]
    if WINDOW:  # sound only: music (+ commentary) to the speakers
        voice_in = ["-f", "s16le", "-ar", str(VOICE_RATE), "-ac", "1", "-i", f"tcp://127.0.0.1:{VOICE_PORT}?listen=1"] if voice else []
        mic = "" if voice else find_mic()
        if mic:  # the streamer's mic only steers the music (ducks it while they talk); it is not played out
            log("mikrofon dinleniyor (konuşunca müzik kısılır):", mic)
            mic_in = ["-f", "dshow", "-audio_buffer_size", "50", "-i", f"audio={mic}"]
            mix = ("[0:a]volume=0.35,aresample=44100,aformat=channel_layouts=stereo[m];"
                   "[1:a]aresample=44100,aformat=channel_layouts=stereo,volume=3[k];"
                   "[m][k]sidechaincompress=threshold=0.02:ratio=5:attack=20:release=700[a]")
            cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", *([] if radio else ["-re"]), *music_in, *mic_in,
                   "-filter_complex", mix, "-map", "[a]", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
                   "-f", "mpegts", f"udp://127.0.0.1:{SPEAKER_PORT}?pkt_size=1316"]
            return subprocess.Popen(cmd, stdin=subprocess.DEVNULL)
        mix = ("[0:a]volume=0.35,aresample=44100,aformat=channel_layouts=stereo[m];"
               "[1:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.6,asplit[v1][v2];"
               "[m][v1]sidechaincompress=threshold=0.015:ratio=10:attack=15:release=450[md];"
               "[md][v2]amix=inputs=2:normalize=0,alimiter=limit=0.95[a]") if voice else "[0:a]volume=0.35[a]"
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", *([] if radio else ["-re"]), *music_in, *voice_in,
               "-filter_complex", mix, "-map", "[a]", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
               "-f", "mpegts", f"udp://127.0.0.1:{SPEAKER_PORT}?pkt_size=1316"]
        return subprocess.Popen(cmd, stdin=subprocess.DEVNULL)
    if voice:  # commentary arrives as raw PCM on a local port; the music ducks under it
        audio_in = ["-f", "s16le", "-ar", str(VOICE_RATE), "-ac", "1", "-i", f"tcp://127.0.0.1:{VOICE_PORT}?listen=1"]
        audio = ["-filter_complex",
                 "[1:a]volume=0.35,aresample=44100,aformat=channel_layouts=stereo[m];"
                 "[2:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.6,asplit[v1][v2];"
                 "[m][v1]sidechaincompress=threshold=0.015:ratio=10:attack=15:release=450[md];"
                 "[md][v2]amix=inputs=2:normalize=0,alimiter=limit=0.95[a]", "-map", "0:v", "-map", "[a]"]
    else:
        audio_in, audio = [], ["-map", "0:v", "-map", "1:a", "-af", "volume=0.35"]
    targets = [f"[f=flv:onfail=ignore]rtmp://a.rtmp.youtube.com/live2/{key}"] + ([f"[f=flv:onfail=ignore]{tiktok_url()}"] if tiktok_url() else [])
    if os.environ.get("MGP_DRY"):
        targets = [f"[f=mp4:onfail=ignore]{Path(os.environ['MGP_DRY']).as_posix()}"]
    if SPEAKERS:  # audio only, over local UDP to ffplay
        targets.append(f"[f=mpegts:select=a:onfail=ignore]udp://127.0.0.1:{SPEAKER_PORT}?pkt_size=1316")
    # one encode for every destination; if one drops (TikTok, speakers), the others keep going
    out = (["-t", "25"] if os.environ.get("MGP_DRY") else []) + ["-flags", "+global_header", "-f", "tee", "|".join(targets)]
    # stream/ffmpeg-progress.txt: live fps and speed (speed must stay ~1.0x), so a slow stream can be checked
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-stats_period", "5", "-progress", str(Path(__file__).with_name("ffmpeg-progress.txt")), *video_in,
           *music_in, *audio_in, *audio,
           *vf, *enc, "-g", str(FPS * 2),
           "-c:a", "aac", "-b:a", "128k", "-ar", "44100", *out]
    return subprocess.Popen(cmd, stdin=None if GPU else subprocess.PIPE)


def start_speakers():
    """ffplay without a window, listening for the stream's audio; Windows plays it on the default output device."""
    if not SPEAKERS:
        return None
    if not shutil.which("ffplay"):
        log("hoparlör modu kapalı: ffplay bulunamadı (ffmpeg'in tam paketiyle gelir)")
        return None
    return subprocess.Popen(["ffplay", "-hide_banner", "-loglevel", "error", "-nodisp", "-fflags", "nobuffer", "-flags", "low_delay",
                             "-probesize", "32768", "-analyzeduration", "0", "-i", f"udp://127.0.0.1:{SPEAKER_PORT}?fifo_size=100000&overrun_nonfatal=1"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def save_board(page):
    snap = page.eval("window.exportBoard ? window.exportBoard() : null")
    if snap:
        BOARD.parent.mkdir(exist_ok=True)
        BOARD.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg bulunamadı")
    key = os.environ.get("MGP_KEY") or (KEYFILE.read_text().strip() if KEYFILE.exists() else "")
    if not key and not WINDOW:
        key = input("YouTube stream key: ").strip()
        KEYFILE.write_text(key)
    serve_web()
    chrome, page = start_chrome()
    if WINDOW:
        time.sleep(1.5)
        shape_window(chrome.pid)
    if not GPU and not WINDOW:
        page.send("Emulation.setDeviceMetricsOverride", {"width": OUT_W, "height": OUT_H, "deviceScaleFactor": 1, "mobile": False})  # the page scales itself to fit
    query = os.environ.get("MGP_QUERY") or ("quality=high&latency=4&bots=0&layout=tiktok" if WINDOW else "quality=high&latency=4" if GPU else "latency=4")
    pages = {"plaka": "plaka.html?x=1", "bilye": "bilye.html?x=1", "profil": "profil.html?x=1", "yutarim": "yutarim.html?host=" + urllib.parse.quote(os.environ.get("MGP_HOST") or (TIKTOK_USER_FILE.read_text(encoding="utf-8").strip() if TIKTOK_USER_FILE.exists() else "evora.gp").lstrip("@")) + ("" if WINDOW else "&yt=1")}
    pages["oyun"] = pages["yutarim"]
    game = pages.get(GAME) or f"index.html?music=0&{query}"  # MGP_GAME=plaka|bilye|yutarim|profil
    # stream/mod.txt (written by OYUNA-GEC.bat / PROFILE-GEC.bat): switch page mid-stream, same window, same LIVE
    mode_file = Path(__file__).with_name("mod.txt")
    mode_now = [GAME]
    if mode_file.exists():
        mode_file.unlink()
    page.send("Page.navigate", {"url": f"http://127.0.0.1:{PORT}/{game}"})
    for _ in range(300):
        if page.eval("window.gameReady === true"):
            break
        time.sleep(0.2)
    if BOARD.exists():
        page.eval(f"window.loadBoard({BOARD.read_text(encoding='utf-8')})")
    # capture at the stream size: encoding full-size JPEGs is what limits the frame rate
    if not GPU and not WINDOW:
        page.send("Page.startScreencast", {"format": "jpeg", "quality": 72, "maxWidth": OUT_W, "maxHeight": OUT_H, "everyNthFrame": 1})

    msgs: queue.Queue = queue.Queue()
    last_viewers = [0]
    if not WINDOW or os.environ.get("MGP_CHANNEL"):  # the TikTok window plays with TikTok comments only
        threading.Thread(target=chat_reader, args=(msgs,), daemon=True).start()
    threading.Thread(target=tiktok_reader, args=(msgs,), daemon=True).start()
    spiker = Commentator(log)
    if os.environ.get("MGP_VOICE", "0" if GAME == "yutarim" else "1") == "0":  # MGP_VOICE=0: no spoken commentary (off by default in YUTARIM)
        spiker.enabled = False
        log("sesli anlatım kapalı")
    enc = encoder_args()
    feed_stop = threading.Event()
    speaker = None

    def launch():
        nonlocal feed_stop, speaker
        feed_stop.set()
        feed_stop = threading.Event()
        if speaker:  # a fresh player per ffmpeg run: a restarted stream starts its clock again
            speaker.kill()
        speaker = start_speakers()
        proc = start_ffmpeg(key, enc, spiker.enabled)
        if spiker.enabled:
            threading.Thread(target=spiker.feed, args=(VOICE_PORT, feed_stop), daemon=True).start()
        return proc

    ff = launch()
    log("oyun penceresi açık → TikTok LIVE Studio'da bu pencereyi yakala; ses hoparlörden" if WINDOW else f"yayın başladı → YouTube{' + TikTok' if tiktok_url() else ''}{' + hoparlör' if SPEAKERS else ''} ({OUT_W}x{OUT_H} @ {FPS}fps). Kapatmak için Ctrl+C")
    next_events = time.time()

    next_frame, next_report, next_save, fed, sent = time.time(), time.time() + 10, time.time() + 600, 0, 0
    try:
        while True:
            now = time.time()
            if ff.poll() is not None:
                if os.environ.get("MGP_DRY"):
                    break
                log("ffmpeg durdu, yeniden bağlanıyor")
                time.sleep(3)
                ff = launch()
            if not GPU and not WINDOW and now >= next_frame and page.frame:
                try:
                    ff.stdin.write(page.frame)
                    sent += 1
                except (BrokenPipeError, OSError):
                    pass
                next_frame += 1 / FPS
                if next_frame < now - 1:
                    next_frame = now
            while not msgs.empty():
                u, t, ts = msgs.get()
                if u == "__tt__":  # rich TikTok event; a game without ttEvent still gets the comments as chat
                    if t.get("type") == "viewers":
                        last_viewers[0] = t["count"]
                    e = json.dumps(t, ensure_ascii=False)
                    page.eval(f"(window.ttEvent ? window.ttEvent({e}) : ({e}.type === 'comment' && window.chatMessage({e}.name + ' ·tt', {e}.text, false, null)))")
                else:
                    page.eval(f"window.chatMessage({json.dumps(u)}, {json.dumps(t)}, false, {json.dumps(ts)})")
                fed += 1
            if now >= next_events:
                next_events = now + 0.25
                try:
                    want = mode_file.read_text(encoding="utf-8").strip().lower() if mode_file.exists() else mode_now[0]
                except OSError:
                    want = mode_now[0]
                if want != mode_now[0] and want in pages:
                    mode_now[0] = want
                    log("mod değişti:", want)
                    page.send("Page.navigate", {"url": f"http://127.0.0.1:{PORT}/{pages[want]}"})
                    time.sleep(1.5)
                    if want == "profil" and last_viewers[0]:
                        page.eval(f"window.ttEvent && window.ttEvent({json.dumps({'type': 'viewers', 'count': last_viewers[0]})})")
                for e in page.eval("window.drainEvents ? window.drainEvents() : []") or []:
                    spiker.event(e)
            if now >= next_report:
                next_report = now + (10 if os.environ.get("MGP_DRY") else 60)
                log(f"oyun {page.eval('window.fps')} fps | yakalanan kare {page.frames} | gönderilen {sent} | yorum {fed}")
            if now >= next_save:
                next_save = now + 600
                save_board(page)
            time.sleep(0.004)
    except KeyboardInterrupt:
        log("kapatılıyor")
    finally:
        save_board(page)
        feed_stop.set()
        ff.terminate()
        if speaker:
            speaker.kill()
        chrome.terminate()


if __name__ == "__main__":
    main()
