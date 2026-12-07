"""FÜZE SAVAŞI on the NeoForge 1.21.1 + Ballistix server (minecraft-fuze/, FUZE.bat, RCON port 25576).

Two bases 160 blocks apart:
  SENİN ÜSSÜN (0, 0): the streamer's silos. Put a missile + a warhead in a silo: it fires itself at a viewer target.
  İZLEYİCİ ÜSSÜ (160, 0): the viewers' silos + one armour stand per attacker, with their name on it.
Viewers fire real Ballistix missiles at the streamer's current position:
  comment "füze"         -> Tier 1 + condensive (once per 30 s each)
  every 500 likes        -> Tier 1 + shrapnel from the latest liker
  gift 1-4 coins         -> Tier 1 + fragmentation (one per coin, up to 3)
  gift 5-29              -> Tier 2 + thermobaric
  gift 30-99             -> Tier 2 chemical + Tier 2 incendiary
  gift 100+              -> Tier 3 + NUCLEAR
  follow -> ammo for the streamer (Tier 2 + thermobaric); share -> a nuclear warhead for him
Each attacker gets a named target in the viewers' base. Blow it up: "X YOK EDİLDİ!".
Silos are launched by writing their block data (target, items, power) and a redstone pulse; no wiring needed.
"""
import json, queue, random, re, threading, time
from pathlib import Path

import mc

F = mc.FUZE.cmd
HERE = Path(__file__).resolve().parent
STATE = HERE / "fuze.json"
PB = (0, 0)       # streamer base (x, z)
VB = (160, 0)     # viewers' base
MY_SILOS = [(-3, 0), (3, 0), (0, -3), (0, 3)]                       # offsets from PB
V_SILOS = [(dx, dz) for dx in (-8, 8) for dz in (-8, -3, 3, 8)]      # offsets from VB
SLOTS = [(dx, dz) for dx in (-4, 0, 4) for dz in (-4, 0, 4)]         # attacker targets around VB
COOLDOWN = 3.0
q = queue.Queue()
on = [False]
log = print
st = {}
_last = {}
_likes = {"n": 0}


def s(x):
    return json.dumps(str(x), ensure_ascii=False)


def load():
    global st
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        st = {"built": False, "gy": {}, "targets": {}, "next_silo": 0, "kills": {}}


def save():
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def ground(x, z):
    """Height of the first solid block from the top (chunk must be loaded)."""
    for y in range(160, 40, -1):
        if "passed" not in F(f"execute if block {x} {y} {z} #minecraft:replaceable") and \
           "passed" not in F(f"execute if block {x} {y} {z} air") and \
           "passed" not in F(f"execute if block {x} {y} {z} #minecraft:leaves"):
            return y
    return 64


def label(x, y, z, text, color="gold", scale=3.0, tag="evf"):
    F(f'summon minecraft:text_display {x} {y} {z} {{Tags:["{tag}"],billboard:"center",background:1073741824,'
      f'text:{s(json.dumps({"text": text, "color": color, "bold": True}, ensure_ascii=False))},'
      f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[{scale}f,{scale}f,{scale}f]}}}}')


def pad(cx, cz, r, block, y):
    F(f"fill {cx-r} {y+1} {cz-r} {cx+r} {y+20} {cz+r} air")
    F(f"fill {cx-r} {y-3} {cz-r} {cx+r} {y} {cz+r} {block}")


def build():
    F(f"forceload add {PB[0]-16} {PB[1]-16} {VB[0]+16} {VB[1]+16}")
    time.sleep(6)
    gp, gv = ground(*PB), ground(*VB)
    st["gy"] = {"p": gp, "v": gv}
    F("kill @e[tag=evf]")
    pad(*PB, 7, "smooth_stone", gp)
    pad(*VB, 12, "red_concrete", gv)
    for dx, dz in MY_SILOS:
        F(f"setblock {PB[0]+dx} {gp+1} {PB[1]+dz} ballistix:vls")
    for dx, dz in V_SILOS:
        F(f"setblock {VB[0]+dx} {gv+1} {VB[1]+dz} ballistix:vls")
    label(PB[0], gp + 6, PB[1], "SENİN ÜSSÜN", "aqua", 4.0)
    label(PB[0], gp + 4.6, PB[1], "siloya füze + bomba koy: kendi kendine ateşlenir", "white", 1.4)
    label(VB[0], gv + 9, VB[1], "İZLEYİCİ ÜSSÜ", "red", 5.0)
    F(f"setworldspawn {PB[0]} {gp+1} {PB[1]-5}")
    st["built"] = True
    save()


def kit(p):
    for item, n in (("ballistix:missiletier1", 8), ("ballistix:missiletier2", 4), ("ballistix:missiletier3", 2),
                    ("ballistix:condensive", 8), ("ballistix:thermobaric", 4), ("ballistix:nuclear", 1),
                    ("ballistix:radargun", 1), ("minecraft:cooked_beef", 16)):
        F(f"give {p} {item} {n}")


def player():
    m = re.search(r"online:\s*(.+)", F("list"))
    return m.group(1).split(",")[0].strip() if m and m.group(1).strip() else None


def pos(p):
    m = re.findall(r"(-?[\d.]+)d", F(f"data get entity {p} Pos"))
    return tuple(int(float(v)) for v in m[:3]) if len(m) >= 3 else None


def pulse(x, y, z, back):
    """A redstone pulse under a silo: it has to last a few ticks or the silo never sees it."""
    F(f"setblock {x} {y} {z} redstone_block")
    time.sleep(1.0)
    F(f"setblock {x} {y} {z} {back}")


def launch(x, z, y, missile, warhead, target):
    tx, ty, tz = target
    F(f'data merge block {x} {y} {z} {{propertydata:{{machineinventory:{{0:{{id:"{missile}",count:1}},1:{{id:"{warhead}",count:1}},2:{{}},size:3}},'
      f'joules:10000.0d,target:[I;{tx},{ty},{tz}],hasmissile:1b,hasexplosive:1b}}}}')
    pulse(x, y - 1, z, "red_concrete")


def act(text, color="red"):
    F(f'title @a actionbar {json.dumps({"text": text, "color": color, "bold": True}, ensure_ascii=False)}')


def announce(text, color="yellow"):
    F(f'tellraw @a {json.dumps({"text": text, "color": color, "bold": True}, ensure_ascii=False)}')


def target_for(person):
    """Every attacker gets a named armour stand in the viewers' base: the streamer's targets."""
    uid = person["id"]
    if uid in st["targets"]:
        return
    used = {t["slot"] for t in st["targets"].values()}
    free = [i for i in range(len(SLOTS)) if i not in used]
    if not free:
        oldest = min(st["targets"], key=lambda u: st["targets"][u]["t"])
        F(f"kill @e[tag=evm_{st['targets'][oldest]['slot']}]")
        free = [st["targets"].pop(oldest)["slot"]]
    i = free[0]
    dx, dz = SLOTS[i]
    x, z, y = VB[0] + dx, VB[1] + dz, st["gy"]["v"] + 1
    F(f"fill {x} {y} {z} {x} {y+1} {z} red_concrete")
    F(f'summon armor_stand {x}.5 {y+2} {z}.5 {{Tags:["evm","evm_{i}"],CustomName:{s(json.dumps({"text": person["name"][:18], "color": "red", "bold": True}, ensure_ascii=False))},'
      f'CustomNameVisible:1b,ShowArms:1b,ArmorItems:[{{}},{{}},{{id:"minecraft:iron_chestplate",count:1}},{{id:"minecraft:player_head",count:1}}]}}')
    st["targets"][uid] = {"slot": i, "name": person["name"], "t": time.time()}
    save()


def fire_at_streamer(p, person, missile, warhead, label_txt, big=False):
    xyz = pos(p)
    if not xyz:
        return
    i = st["next_silo"] % len(V_SILOS)
    st["next_silo"] = i + 1
    dx, dz = V_SILOS[i]
    launch(VB[0] + dx, VB[1] + dz, st["gy"]["v"] + 1, missile, warhead, xyz)
    target_for(person)
    F(f"execute at {p} run playsound minecraft:entity.wither.spawn master {p} ~ ~ ~ {1.0 if big else 0.4} {0.6 if big else 1.4}")
    if big:
        F(f'title @a title {json.dumps({"text": "NÜKLEER FÜZE!", "color": "dark_red", "bold": True}, ensure_ascii=False)}')
        F(f'title @a subtitle {json.dumps({"text": person["name"] + " ateşledi · KAÇ!", "color": "yellow"}, ensure_ascii=False)}')
    act(f"{person['name']}: {label_txt} GELİYOR! KAÇ!")


def handle(kind, person, kw, p):
    uid, now = person["id"], time.time()
    if kind == "comment":
        text = (kw.get("text") or "").lower()
        if re.search(r"f[uü]ze|roket|nük|nuk", text) and now - _last.get(uid, 0) >= 30:
            _last[uid] = now
            fire_at_streamer(p, person, "ballistix:missiletier1", "ballistix:condensive", "FÜZE")
    elif kind == "like":
        _likes["n"] += int(kw.get("count", 1) or 1)
        while _likes["n"] >= 500:
            _likes["n"] -= 500
            fire_at_streamer(p, person, "ballistix:missiletier1", "ballistix:shrapnel", "BEĞENİ FÜZESİ")
    elif kind == "gift":
        c = int(kw.get("coins", 1) or 1)
        if c >= 100:
            fire_at_streamer(p, person, "ballistix:missiletier3", "ballistix:nuclear", "NÜKLEER FÜZE", big=True)
        elif c >= 30:
            fire_at_streamer(p, person, "ballistix:missiletier2", "ballistix:chemical", "KİMYASAL FÜZE")
            q.put(("_later", person, {"m": "ballistix:missiletier2", "w": "ballistix:incendiary", "l": "YANGIN FÜZESİ"}))
        elif c >= 5:
            fire_at_streamer(p, person, "ballistix:missiletier2", "ballistix:thermobaric", "TERMOBARİK FÜZE")
        else:
            fire_at_streamer(p, person, "ballistix:missiletier1", "ballistix:fragmentation", "PARÇACIK FÜZESİ")
            for _ in range(min(3, c) - 1):
                q.put(("_later", person, {"m": "ballistix:missiletier1", "w": "ballistix:fragmentation", "l": "PARÇACIK FÜZESİ"}))
    elif kind == "_later":
        fire_at_streamer(p, person, kw["m"], kw["w"], kw["l"])
    elif kind == "follow":
        F(f"give {p} ballistix:missiletier2"); F(f"give {p} ballistix:thermobaric")
        target_for(person)
        act(f"{person['name']} takip etti: sana mühimmat! (onun hedefi de üste kondu)", "gold")
    elif kind == "share":
        F(f"give {p} ballistix:nuclear")
        act(f"{person['name']} paylaştı: sana NÜKLEER BAŞLIK!", "aqua")


def my_silos(p):
    """The streamer's silos fire themselves once loaded: at a random attacker target."""
    gp = st["gy"]["p"] + 1
    for dx, dz in MY_SILOS:
        x, z = PB[0] + dx, PB[1] + dz
        r = F(f"data get block {x} {gp} {z} propertydata")
        if "hasmissile: 1b" in r and "hasexplosive: 1b" in r:
            tg = list(st["targets"].values())
            t = random.choice(tg) if tg else {"slot": 4, "name": "İzleyici üssü"}
            sx, sz = SLOTS[t["slot"]]
            F(f"data merge block {x} {gp} {z} {{propertydata:{{joules:10000.0d,target:[I;{VB[0]+sx},{st['gy']['v']+2},{VB[1]+sz}]}}}}")
            pulse(x, gp - 1, z, "smooth_stone")
            announce(f"Yayıncı füze ateşledi! Hedef: {t['name']}", "aqua")


def check_targets():
    for uid, t in list(st["targets"].items()):
        if "passed" not in F(f"execute if entity @e[tag=evm_{t['slot']}]"):
            st["targets"].pop(uid)
            st["kills"][t["name"]] = st["kills"].get(t["name"], 0) + 1
            F(f'title @a title {json.dumps({"text": t["name"], "color": "red", "bold": True}, ensure_ascii=False)}')
            F(f'title @a subtitle {json.dumps({"text": "YOK EDİLDİ!", "color": "gold", "bold": True}, ensure_ascii=False)}')
            announce(f"{t['name']} yok edildi! 💥", "gold")
            save()


def worker():
    load()
    seen = [None]
    last_fire = last_check = 0
    while True:
        try:
            item = q.get(timeout=0.5)
        except queue.Empty:
            item = None
        try:
            p = player()
            if p != seen[0]:
                seen[0] = p
                if p:
                    if not st.get("built"):
                        build()
                    if not st.get("kitted", {}).get(p):
                        kit(p)
                        st.setdefault("kitted", {})[p] = True
                        save()
            if not p:
                continue
            now = time.time()
            if item:
                wait = COOLDOWN - (now - last_fire)
                if wait > 0 and item[0] in ("comment", "like", "gift", "_later"):
                    time.sleep(wait)
                handle(*item, p)
                last_fire = time.time()
            if now - last_check > 2:
                last_check = now
                my_silos(p)
                check_targets()
        except ConnectionRefusedError:
            time.sleep(10)   # the missile server isn't running: nothing to do
        except Exception as e:
            log("füze hata:", type(e).__name__, str(e)[:100])
            time.sleep(2)


def event(kind, p, **kw):
    if on[0] and p is not None:
        q.put((kind, dict(id=p["id"], name=p.get("name") or p["id"]), kw))


def start(logger=print):
    global log
    log = logger
    on[0] = True
    threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":  # python stream/fuze.py build   -> build both bases now
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    load()
    build()
    print("üsler kuruldu", st["gy"])
