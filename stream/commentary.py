"""Live Turkish race commentary: game events -> a spoken line (ElevenLabs) -> a PCM track ffmpeg mixes into the stream.

The game pushes events (lights, first answer, lead change, last lap, winner...) and pc.py hands them to
Commentator.event(). A line is picked from templates, voiced by ElevenLabs once and cached on disk, and written into
ffmpeg's voice input in real time; between lines that input carries silence, and ffmpeg ducks the music under it.

Voice: ElevenLabs when env ELEVENLABS_API_KEY or stream/elevenlabs.txt (git-ignored) is set, otherwise the free
Microsoft Edge neural voice through edge-tts (MGP_EDGE_VOICE, default tr-TR-AhmetNeural). Options: MGP_VOICE (voice id),
MGP_TTS_MODEL (eleven_flash_v2_5), MGP_TTS_DAILY (characters per day sent to ElevenLabs, default 12000).
"""
import hashlib
import json
import os
import random
import re
import socket
import threading
import time
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEYFILE = HERE / "elevenlabs.txt"
CACHE = HERE / "tts-cache"
RATE = 24000                     # pcm_24000 works on every ElevenLabs plan (44.1 kHz PCM needs Pro)
CHUNK = RATE * 2 // 50           # 20 ms of 16-bit mono
VOICE = os.environ.get("MGP_VOICE") or "JBFqnCBsd6RMkjVDRZzb"
MODEL = os.environ.get("MGP_TTS_MODEL") or "eleven_flash_v2_5"
DAILY = int(os.environ.get("MGP_TTS_DAILY") or 12000)
COOLDOWN = {"ag_join": 5, "ag_eat": 4, "ag_pop": 8, "ag_king": 15, "ag_cta": 40, "mr_join": 5, "mr_lead": 10, "mr_cta": 40, "pk_cta": 35, "lead": 25, "first": 10, "nobody": 30, "pk_lead": 20, "pk_join": 6, "pk_follow": 4}  # seconds between two lines of the same kind
PRIORITY = {"ag_win": 5, "ag_gift": 5, "ag_follow": 4, "ag_eat": 3, "ag_king": 3, "ag_round": 2, "ag_cta": 2, "ag_join": 1, "mr_win": 5, "mr_gift": 5, "mr_first": 4, "mr_follow": 4, "mr_go": 3, "mr_lead": 3, "mr_lobby": 2, "mr_cta": 2, "mr_join": 1, "pk_cta": 2, "pk_gift": 5, "pk_win": 5, "pk_final": 4, "pk_follow": 3, "pk_lead": 3, "pk_round": 2, "pk_join": 1, "finish": 5, "lastlap": 4, "lead": 3, "track": 3, "lights": 2, "go": 2, "vote": 2, "nobody": 1, "first": 1}


EDGE_VOICE = os.environ.get("MGP_EDGE_VOICE") or "tr-TR-AhmetNeural"


def _has_edge():
    try:
        import edge_tts  # noqa: F401
        return True
    except ImportError:
        return False


def _edge_pcm(text):
    """Edge neural TTS -> mp3 -> 24 kHz mono s16le via ffmpeg."""
    import asyncio
    import subprocess
    import edge_tts

    async def grab():
        mp3 = bytearray()
        async for chunk in edge_tts.Communicate(text, EDGE_VOICE, rate="+12%", pitch="+2Hz").stream():
            if chunk["type"] == "audio":
                mp3 += chunk["data"]
        return bytes(mp3)

    mp3 = asyncio.run(grab())
    return subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "mp3", "-i", "-", "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"],
                          input=mp3, capture_output=True, check=True).stdout


def api_key():
    k = os.environ.get("ELEVENLABS_API_KEY") or (KEYFILE.read_text(encoding="utf-8").strip() if KEYFILE.exists() else "")
    return k if k and k != "-" else ""


def spoken_name(user, bot=False):
    """Chat handles read aloud: no @, emoji or digits soup; long ones cut."""
    name = re.sub(r"[^0-9A-Za-zÇĞİÖŞÜçğıöşü ]+", " ", (user or "").replace("_", " ").replace("🤖", "")).strip()
    name = re.sub(r"\d{3,}", "", name).strip() or "bir izleyici"
    name = " ".join(name.split()[:3])[:22]
    return f"bot {name}" if bot else name


def team(t):
    return {"STARS": "Stars", "ZORE": "Zore", "THUNDER": "Thunder", "VENOM": "Venom", "BLAZE": "Blaze"}.get(t, t.title())


def line_for(e):
    k = e["kind"]
    if k == "pk_round":
        return random.choice(["Yeni tur başladı! Yoruma plakanı yaz, şehrini zirveye taşı!", "Plaka savaşı başlıyor! Hangi şehir kazanacak? Plakanı yaz!",
                              "Yeni tur! Beğen, takip et, şehrin kazansın!"])
    if k == "pk_join":
        return random.choice([f"{spoken_name(e['user'])} {e['city']} için geldi!", f"{e['city']} takviye aldı: {spoken_name(e['user'])}!"])
    if k == "ag_round":
        return random.choice(["Yeni arena açıldı! Yorum yaz, hücren doğsun!", "Arena sıfırlandı! Küçükleri yut, büyüklerden kaç!"])
    if k == "ag_join":
        return random.choice([f"{spoken_name(e['user'])} arenaya girdi!", f"Hoş geldin {spoken_name(e['user'])}, dikkat et yutulma!"])
    if k == "ag_eat":
        a, b = ("robot" if e.get("eaterBot") else spoken_name(e["eater"])), ("robotu" if e.get("eatenBot") else spoken_name(e["eaten"]))
        tail = f" {spoken_name(e['eaten'])}, yorum yaz geri dön!" if not e.get("eatenBot") else ""
        return random.choice([f"{a}, {b} yuttu!", f"Hapır! {a} {b} yedi!", f"{b} gitti! {a} yuttu!"]) + tail
    if k == "ag_pop":
        return random.choice([f"{spoken_name(e['user'])} dikene girdi, paramparça oldu!", f"Patladı! {spoken_name(e['user'])} dağıldı!"])
    if k == "ag_king":
        return random.choice([f"Arenanın yeni kralı {spoken_name(e['user'])}!", f"{spoken_name(e['user'])} en büyük hücre oldu!"])
    if k == "ag_win":
        return "Bu arenayı robot kazandı! Yorum yaz, sıradakini sen al!" if e.get("bot") else f"Arena kralı {spoken_name(e['user'])}! Tebrikler!"
    if k == "ag_follow":
        return f"{spoken_name(e['user'])} takip etti! Hücresi büyüdü, altın oldu!"
    if k == "ag_gift":
        return f"{spoken_name(e['user'])} {e['gift']} attı! Hücresi bölündü, saldırıya geçti!"
    if k == "ag_cta":
        return random.choice(["Yoruma sol, sağ, yukarı ya da aşağı yaz, hücreni sen yönet!", "Beğenilere bas, hücren büyüsün!", "Takip et, hücren altın olsun!", "Bir gül at, hücren bölünüp saldırsın!"])
    if k == "mr_lobby":
        return random.choice(["Yeni yarış geliyor! Yoruma bir şey yaz, bilyen piste düşsün!", "Bilyeler dizildi! Yorum yaz, sen de katıl!"])
    if k == "mr_go":
        return random.choice(["Kapılar açıldı! Yarış başladı!", "Ve başladılar! Beğenilere basın, bilyeniz hızlansın!"])
    if k == "mr_join":
        return random.choice([f"{spoken_name(e['user'])} piste katıldı!", f"Hoş geldin {spoken_name(e['user'])}, bilyen hazır!"])
    if k == "mr_lead":
        return random.choice([f"Lider {spoken_name(e['user'])}!", f"{spoken_name(e['user'])} öne geçti!", f"Bak bak bak, {spoken_name(e['user'])} uçuyor!"])
    if k == "mr_first":
        return "Bitiş çizgisini ilk geçen bilye var!" if e.get("house") else f"{spoken_name(e['user'])} bitiş çizgisinde! İlk o geçti!"
    if k == "mr_win":
        return "Bu yarışı robot bilye kazandı! Yorum yaz, sıradakini sen al!" if e.get("house") else f"Kazanan {spoken_name(e['user'])}! Tebrikler!"
    if k == "mr_follow":
        return f"{spoken_name(e['user'])} takip etti, bilyesi altın oldu!"
    if k == "mr_gift":
        return f"{spoken_name(e['user'])} {e['gift']} attı! Bilyesi dev oldu, herkesi eziyor!"
    if k == "mr_cta":
        return random.choice(["Takip et, bilyen altın olsun!", "Beğenilere bas, bilyen hızlansın!", "Bir gül at, bilyen dev olsun!", "Yorum yaz, sen de yarış!"])
    if k == "pk_cta":
        return random.choice(["Takip et, şehrine anında elli puan gelsin!", "Henüz takip etmediysen şimdi tam zamanı! Takip eden şehrine elli puan getiriyor!",
                              "Bir gül, şehrine yüz puan! Hediyeler oyunu çeviriyor!", "Yoruma plakanı yaz, ne kadar çok yazarsan o kadar puan!"])
    if k == "pk_gift":
        who = spoken_name(e["user"])
        return (f"{who} {e['gift']} attı! {e['city']} tam {e['pts']} puan kazandı!" if e.get("city") else f"{who}, hediye için teşekkürler! Plakanı yaz, puanlar şehrine gitsin!")
    if k == "pk_follow":
        who = spoken_name(e["user"])
        return (f"{who} takip etti! {e['city']} elli puan kaptı!" if e.get("city") else f"{who} takip etti, teşekkürler! Şimdi plakanı yaz!")
    if k == "pk_lead":
        return random.choice([f"Liderlik el değiştirdi! Zirvede artık {e['city']}!", f"{e['city']} öne geçti! Diğer şehirler nerede?"])
    if k == "pk_final":
        return f"Son otuz saniye! {e['city']} önde, beğenilere yüklenin!"
    if k == "pk_win":
        mvp = f" Turun yıldızı {spoken_name(e['mvp'])}!" if e.get("mvp") else ""
        return f"Turu {e['city']} kazandı!{mvp}"
    if k == "lights":
        return random.choice([
            f"Araçlar gridde! {e.get('place', '')}. Yorum yaz, takımına katıl!",
            "Motorlar ısındı, ışıklar yanıyor. Cevapları hazırlayın!",
            "Yeni yarış başlıyor! Sorulara ilk cevap veren takımına hız kazandırır.",
        ])
    if k == "go":
        return random.choice(["Işıklar söndü, yarış başladı!", "Ve start! Gaz kökle!", "Işıklar söndü, haydi bakalım!"])
    if k == "first":
        who, s = spoken_name(e["user"], e.get("bot")), e["secs"]
        speed = "inanılmaz hızlı" if s < 3 else "çok hızlı" if s < 6 else "doğru"
        extra = f" Üst üste {e['streak']}. cevap!" if e.get("streak", 0) >= 3 else ""
        hard = " Hem de zor soruyu," if e.get("hard") else ""
        return random.choice([
            f"{who}{hard} {speed}! {team(e['team'])} uçuşa geçti!{extra}",
            f"İlk cevap geldi, {who}! {team(e['team'])} turbo aldı!{extra}",
            f"{s:.1f} saniye! {who}, {team(e['team'])} için bastırıyor!{extra}",
        ])
    if k == "nobody":
        return random.choice([f"Kimse bilemedi! Cevap {e['answer']} idi.", f"Of, {e['sum']} kimseden çıkmadı. Cevap {e['answer']}!"])
    if k == "lead":
        return random.choice([
            f"Liderlik değişti! {team(e['team'])} öne geçti!",
            f"{team(e['team'])}, {team(e['from'])} takımını geçiyor! Yeni lider!",
            f"Müthiş atak! {team(e['team'])} artık önde!",
        ])
    if k == "lastlap":
        close = e.get("gap", 9) < 2.5
        return (f"Son tur! {team(e['team'])} önde ama {team(e['second'])} ensesinde!" if close
                else f"Son tur! {team(e['team'])} rahat görünüyor, ama bir doğru cevap her şeyi değiştirir!")
    if k == "finish":
        mvp = f" Yarışın yıldızı {spoken_name(e['mvp'], e.get('mvpBot'))}!" if e.get("mvp") else ""
        return random.choice([f"Damalı bayrak! Kazanan {team(e['team'])}!{mvp}", f"Ve yarışı {team(e['team'])} kazanıyor!{mvp}"])
    if k == "vote":
        return "Sıradaki pisti siz seçiyorsunuz! Yoruma A, B ya da C yazın!"
    if k == "track":
        return f"Seçim yapıldı! Sıradaki yarış {e['city']}, {e['name']}!"
    return None


class Commentator:
    def __init__(self, log):
        self.log = log
        self.key = api_key()
        # no ElevenLabs key: Microsoft Edge's free neural voice (edge-tts), no account needed
        self.engine = "elevenlabs" if self.key else "edge" if _has_edge() else None
        self.enabled = self.engine is not None
        self.queue = []          # (priority, queued at, text)
        self.last = {}           # kind -> when it was last voiced
        self.cv = threading.Condition()
        self.pcm = bytearray()   # voice audio waiting to be played
        self.pcm_lock = threading.Lock()
        self.used = self._load_usage()
        CACHE.mkdir(exist_ok=True)
        if self.enabled:
            threading.Thread(target=self._speaker, daemon=True).start()
            log(f"spiker açık: ElevenLabs {MODEL}, ses {VOICE}, günlük {DAILY} karakter (bugün {self.used['chars']})" if self.key
                else f"spiker açık: Edge ücretsiz ses ({EDGE_VOICE})")
        else:
            log("spiker kapalı: pip install edge-tts")

    # ---------- usage cap ----------
    def _load_usage(self):
        f = CACHE / "usage.json"
        try:
            u = json.loads(f.read_text(encoding="utf-8"))
            if u.get("day") == date.today().isoformat():
                return u
        except Exception:
            pass
        return {"day": date.today().isoformat(), "chars": 0}

    def _spend(self, n):
        if self.used["day"] != date.today().isoformat():
            self.used = {"day": date.today().isoformat(), "chars": 0}
        self.used["chars"] += n
        (CACHE / "usage.json").write_text(json.dumps(self.used), encoding="utf-8")

    # ---------- events in ----------
    def busy(self):
        with self.pcm_lock:
            return len(self.pcm) > CHUNK * 10

    def event(self, e):
        if not self.enabled:
            return
        p = PRIORITY.get(e.get("kind"), 0)
        if time.time() - self.last.get(e.get("kind"), 0) < COOLDOWN.get(e.get("kind"), 0):
            return
        if p <= 1 and (self.busy() or self.queue):  # small moments only when the mic is free
            return
        text = line_for(e)
        if not text:
            return
        self.last[e["kind"]] = time.time()
        with self.cv:
            self.queue.append((p, time.time(), text))
            self.queue.sort(key=lambda x: (-x[0], x[1]))
            del self.queue[2:]   # stale lines are worse than silence
            self.cv.notify()

    # ---------- text -> pcm ----------
    def _tts(self, text):
        voice_id = f"{VOICE}|{MODEL}" if self.engine == "elevenlabs" else f"edge|{EDGE_VOICE}"
        f = CACHE / (hashlib.sha1(f"{voice_id}|{text}".encode()).hexdigest()[:20] + ".pcm")
        if f.exists():
            return f.read_bytes()
        if self.engine == "edge":
            pcm = _edge_pcm(text)
            if len(text) < 90:
                f.write_bytes(pcm)
            return pcm
        if self.used["chars"] + len(text) > DAILY:
            return None
        body = json.dumps({"text": text, "model_id": MODEL, "language_code": "tr",
                           "voice_settings": {"stability": 0.32, "similarity_boost": 0.8, "style": 0.55, "speed": 1.12}}).encode()
        req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}?output_format=pcm_{RATE}", data=body,
                                     headers={"xi-api-key": self.key, "Content-Type": "application/json"})
        pcm = urllib.request.urlopen(req, timeout=20).read()
        self._spend(len(text))
        if len(text) < 90:       # names make most lines unique; the fixed ones are worth keeping
            f.write_bytes(pcm)
        return pcm

    def _speaker(self):
        warned = False
        while True:
            with self.cv:
                while not self.queue:
                    self.cv.wait()
                p, at, text = self.queue.pop(0)
            if time.time() - at > 8:
                continue
            try:
                pcm = self._tts(text)
            except Exception as ex:
                self.log("spiker hatası:", type(ex).__name__, str(ex)[:120])
                time.sleep(5)
                continue
            if pcm is None:
                if not warned:
                    self.log(f"spiker günlük sınırda ({DAILY} karakter), yarın devam")
                    warned = True
                continue
            warned = False
            with self.pcm_lock:
                self.pcm += b"\0" * (CHUNK * 5) + pcm
            self.log("🎙️", text)
            while self.busy():
                time.sleep(0.1)

    # ---------- pcm out: ffmpeg listens on a TCP port and reads 24 kHz mono s16le in real time ----------
    def feed(self, port, stop):
        """Connects to ffmpeg's voice input and writes voice or silence every 20 ms until stop is set."""
        silence = b"\0" * CHUNK
        while not stop.is_set():
            try:
                s = socket.create_connection(("127.0.0.1", port), timeout=2)
            except OSError:
                time.sleep(0.2)
                continue
            s.settimeout(5)
            t = time.perf_counter()
            try:
                s.sendall(silence * 10)  # a little lead so ffmpeg never waits on us
                while not stop.is_set():
                    with self.pcm_lock:
                        chunk = bytes(self.pcm[:CHUNK])
                        del self.pcm[:CHUNK]
                    s.sendall(chunk.ljust(CHUNK, b"\0"))
                    t += 0.02
                    time.sleep(max(0, t - time.perf_counter()))
            except OSError:
                pass
            finally:
                s.close()
