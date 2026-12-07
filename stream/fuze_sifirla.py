"""FUZE_SIFIRLA.bat calls this: fresh Mattupolis from minecraft-fuze/_harita/mattupolis.zip, game state back to start."""
import json, shutil, zipfile
from pathlib import Path
R = Path(__file__).resolve().parent.parent / "minecraft-fuze"
shutil.rmtree(R / "mattupolis", ignore_errors=True)
tmp = R / "_harita" / "_acilan"
shutil.rmtree(tmp, ignore_errors=True)
zipfile.ZipFile(R / "_harita" / "mattupolis.zip").extractall(tmp)
src = next(p for p in tmp.iterdir() if (p / "level.dat").exists())
shutil.rmtree(src / "players", ignore_errors=True)
shutil.move(str(src), str(R / "mattupolis"))
shutil.rmtree(tmp, ignore_errors=True)
st = {"built": False, "sky": True, "pb": [570, -532], "vb": [570, -532], "gy": {"p": 62, "v": 200}, "next_silo": 0, "kills": {},
      "towers": {}, "helpers": {}, "kitted": {}, "mode": "saklambac"}
json.dump(st, open(Path(__file__).resolve().parent / "fuze.json", "w", encoding="utf-8"))
print("Harita sifirlandi.")
