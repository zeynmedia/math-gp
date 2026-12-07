"""Top-down render of a Minecraft world straight from its region files (no client needed).
python stream/mc_topview.py WORLD_REGION_DIR OUT.png [x1 z1 x2 z2]   (block coords; default: everything found)
Also writes OUT.json: per-column top block + height, for planning builds."""
import gzip, io, json, math, struct, sys, zlib
from pathlib import Path
from PIL import Image


def nbt(buf):
    f = io.BytesIO(buf)

    def rd(n):
        return f.read(n)

    def payload(t):
        if t == 1: return struct.unpack(">b", rd(1))[0]
        if t == 2: return struct.unpack(">h", rd(2))[0]
        if t == 3: return struct.unpack(">i", rd(4))[0]
        if t == 4: return struct.unpack(">q", rd(8))[0]
        if t == 5: return struct.unpack(">f", rd(4))[0]
        if t == 6: return struct.unpack(">d", rd(8))[0]
        if t == 7: n = struct.unpack(">i", rd(4))[0]; return rd(n)
        if t == 8: n = struct.unpack(">H", rd(2))[0]; return rd(n).decode("utf-8", "replace")
        if t == 9:
            et, n = struct.unpack(">bi", rd(5)); return [payload(et) for _ in range(n)]
        if t == 10:
            d = {}
            while True:
                tt = rd(1)[0]
                if tt == 0: return d
                k = payload(8); d[k] = payload(tt)
        if t == 11: n = struct.unpack(">i", rd(4))[0]; return struct.unpack(f">{n}i", rd(4 * n))
        if t == 12: n = struct.unpack(">i", rd(4))[0]; return struct.unpack(f">{n}q", rd(8 * n))
        raise ValueError(t)
    t = rd(1)[0]
    payload(8)
    return payload(t)


def chunks(path):
    data = Path(path).read_bytes()
    for i in range(1024):
        off = int.from_bytes(data[i * 4:i * 4 + 3], "big") * 4096
        if not off:
            continue
        ln, comp = struct.unpack(">ib", data[off:off + 5])
        raw = data[off + 5:off + 4 + ln]
        yield nbt(zlib.decompress(raw) if comp == 2 else gzip.decompress(raw) if comp == 1 else raw)


COL = {
    "grass_block": (95, 160, 60), "short_grass": (95, 160, 60), "tall_grass": (90, 150, 55), "fern": (80, 140, 50),
    "water": (50, 90, 200), "sand": (220, 210, 160), "gravel": (140, 135, 130), "dirt": (130, 95, 60), "coarse_dirt": (120, 90, 60),
    "dirt_path": (180, 150, 95), "farmland": (110, 75, 45), "wheat": (210, 190, 80), "carrots": (230, 130, 30), "potatoes": (190, 170, 70),
    "beetroots": (160, 60, 60), "pumpkin": (220, 130, 30), "melon": (120, 170, 50), "hay_block": (200, 170, 40),
    "stone": (125, 125, 125), "cobblestone": (115, 115, 115), "andesite": (135, 135, 135), "snow": (240, 240, 250),
}


def color(name):
    n = name.split(":")[-1]
    if n in COL: return COL[n]
    for k, c in (("leaves", (50, 110, 40)), ("log", (100, 75, 45)), ("planks", (160, 120, 75)), ("stairs", (150, 110, 70)),
                 ("slab", (150, 110, 70)), ("fence", (140, 105, 65)), ("glass", (180, 220, 230)), ("stone", (125, 125, 125)),
                 ("brick", (150, 90, 70)), ("wool", (220, 220, 220)), ("flower", (230, 80, 120)), ("tulip", (230, 80, 120)),
                 ("poppy", (220, 40, 40)), ("dandelion", (240, 220, 40)), ("terracotta", (160, 90, 65)), ("concrete", (200, 200, 200)),
                 ("lantern", (250, 200, 80)), ("door", (130, 95, 55)), ("roof", (90, 60, 40)), ("ice", (150, 190, 240))):
        if k in n: return c
    return (170, 170, 170)


SKIP = {"air", "cave_air", "void_air", "light", "barrier", "structure_void"}


def column_tops(ch):
    """{(x,z): (y, block)} of the highest non-air block per column in this chunk."""
    lvl = ch.get("Level", ch)
    secs = lvl.get("sections") or lvl.get("Sections") or []
    cx, cz = lvl.get("xPos"), lvl.get("zPos")
    tops = {}
    for s in sorted(secs, key=lambda s: -s.get("Y", 0)):
        bs = s.get("block_states")
        if not bs: continue
        pal = [(p if isinstance(p, str) else p.get("Name") or p.get("id") or p.get("") or "air").split(":")[-1].split("[")[0] for p in bs["palette"]]  # 26.x: plain names, or {"": name} or {id, properties}
        if len(pal) == 1 and pal[0] in SKIP: continue
        data = bs.get("data")
        bits = max(4, math.ceil(math.log2(len(pal)))) if len(pal) > 1 else 0
        per = 64 // bits if bits else 0
        mask = (1 << bits) - 1 if bits else 0
        for i in range(4095, -1, -1):
            y, z, x = i >> 8, (i >> 4) & 15, i & 15
            if (x, z) in tops: continue
            if bits:
                v = data[i // per]
                if v < 0: v += 1 << 64
                b = pal[(v >> ((i % per) * bits)) & mask]
            else:
                b = pal[0]
            if b not in SKIP:
                tops[(x, z)] = (s["Y"] * 16 + y, b)
        if len(tops) == 256: break
    return cx, cz, tops


def main(region_dir, out, box=None):
    cols = {}
    for f in Path(region_dir).glob("r.*.mca"):
        for ch in chunks(f):
            try:
                cx, cz, tops = column_tops(ch)
            except Exception:
                continue
            for (x, z), v in tops.items():
                cols[(cx * 16 + x, cz * 16 + z)] = v
    xs = [k[0] for k in cols]; zs = [k[1] for k in cols]
    x1, z1, x2, z2 = box or (min(xs), min(zs), max(xs), max(zs))
    im = Image.new("RGB", (x2 - x1 + 1, z2 - z1 + 1), (20, 20, 20))
    px = im.load()
    for (x, z), (y, b) in cols.items():
        if x1 <= x <= x2 and z1 <= z <= z2:
            r, g, bb = color(b)
            yn = cols.get((x, z - 1), (y, b))[0]  # shade slopes like the in-game map
            k = 1.12 if y > yn else 0.85 if y < yn else 1.0
            px[x - x1, z - z1] = (min(255, int(r * k)), min(255, int(g * k)), min(255, int(bb * k)))
    im.save(out)
    json.dump({"box": [x1, z1, x2, z2], "cols": {f"{x},{z}": [y, b] for (x, z), (y, b) in cols.items() if x1 <= x <= x2 and z1 <= z <= z2}},
              open(Path(out).with_suffix(".json"), "w"))
    print(out, im.size, "bounds", (min(xs), min(zs), max(xs), max(zs)))


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], tuple(map(int, a[2:6])) if len(a) >= 6 else None)
