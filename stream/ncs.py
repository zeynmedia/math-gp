"""NCS (NoCopyrightSounds) shuffle player: the channel's latest songs from YouTube, played on the speakers.
NCS asks for credit: put "Music: NCS (NoCopyrightSounds)" in the LIVE title or description."""
import random, subprocess, sys, time

VOL = sys.argv[1] if len(sys.argv) > 1 else "22"  # ffplay volume 0-100: quiet, the host talks over it
while True:
    ids = subprocess.run([sys.executable, "-m", "yt_dlp", "--flat-playlist", "--playlist-end", "150", "--print", "%(id)s",
                          "https://www.youtube.com/@NoCopyrightSounds/videos"], capture_output=True, text=True).stdout.split()
    random.shuffle(ids)
    if not ids:
        time.sleep(30)
        continue
    for vid in ids:
        dl = subprocess.Popen([sys.executable, "-m", "yt_dlp", "-q", "--js-runtimes", "node", "-f", "bestaudio", "-o", "-", f"https://www.youtube.com/watch?v={vid}"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        subprocess.run(["ffplay", "-hide_banner", "-loglevel", "error", "-nodisp", "-autoexit", "-volume", VOL, "-i", "-"], stdin=dl.stdout)
        dl.kill()
