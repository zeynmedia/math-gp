"""Top-down picture of the pet farm with every awake pet at its real position (asks the server over RCON).
python stream/farm_snap.py OUT.png"""
import io, json, re, sys, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

import mc, pets

X0, Z0, X1, Z1 = 262, -112, 372, 46  # world area drawn (minecraft/ciftlik: meadow, windmill, farmhouse, lake stage)
PX = 8                              # pixels per block
REGION = pets.HERE.parent / "minecraft" / "ciftlik" / "dimensions" / "minecraft" / "overworld" / "region"


def to_px(x, z):
    return int((x - X0) * PX), int((z - Z0) * PX)


def rect(d, x1, z1, x2, z2, fill, outline=None, w=1):
    a, b = to_px(x1, z1)
    c, e = to_px(x2 + 1, z2 + 1)
    d.rectangle([a, b, c, e], fill=fill, outline=outline, width=w)


def font(n):
    for f in ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        try:
            return ImageFont.truetype(f, n)
        except OSError:
            pass
    return ImageFont.load_default()


def main(out):
    import mc_topview
    mc.cmd("save-all flush")  # the picture is drawn from the region files on disk
    tmp = str(Path(out).with_name("_top.png"))
    mc_topview.main(str(REGION), tmp, (X0, Z0, X1, Z1))
    im = Image.open(tmp).convert("RGB")
    im = im.resize((im.width * PX, im.height * PX), Image.NEAREST)
    d = ImageDraw.Draw(im)
    f, fs = font(34), font(22)
    pets.load()
    shown = 0
    for pet in sorted(pets.pets.values(), key=lambda p: p["size"]):
        if not pet.get("awake"):
            continue
        r = mc.cmd(f"data get entity @e[tag=evp_{pet['n']},limit=1] Pos")
        m = re.findall(r"(-?[\d.]+)d", r)
        if len(m) < 3:
            continue
        x, z = float(m[0]), float(m[2])
        px, pz = to_px(x, z)
        rad = int(14 + 10 * pet["size"])
        av = None
        try:  # profile picture from the panel's saved people (same url the pet was drawn from)
            url = PEOPLE.get(pet["uid"], {}).get("avatar")
            if url:
                raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=8).read()
                av = Image.open(io.BytesIO(raw)).convert("RGB").resize((2 * rad, 2 * rad))
        except Exception:
            pass
        mask = Image.new("L", (2 * rad, 2 * rad), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, 2 * rad - 1, 2 * rad - 1], fill=255)
        ring = (255, 215, 0) if pet.get("coins") else (255, 255, 255)
        d.ellipse([px - rad - 4, pz - rad - 4, px + rad + 4, pz + rad + 4], fill=ring)
        im.paste(av or Image.new("RGB", (2 * rad, 2 * rad), (130, 130, 140)), (px - rad, pz - rad), mask)
        d.text((px, pz + rad + 16), f"{pet['name'][:16]} ({pets.NAMES.get(pet['kind'], pet['kind'])}) x{pet['size']:.1f}",
               fill=(255, 255, 255), font=fs, anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0))
        shown += 1
    d.text((20, 20), f"Evora Pet Çiftliği · {shown} pet", fill=(255, 255, 255), font=font(40), stroke_width=4, stroke_fill=(0, 0, 0))
    im.save(out)
    print(out, shown)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        _d = json.load(open(pets.HERE / "panel-people.json", encoding="utf-8"))["people"]
        PEOPLE = _d if isinstance(_d, dict) else {p["id"]: p for p in _d}
    except Exception:
        PEOPLE = {}
    main(sys.argv[1] if len(sys.argv) > 1 else "farm.png")
