"""FÜZE SAVAŞI on the NeoForge 1.21.1 + Ballistix server (minecraft-fuze/, FUZE.bat, RCON port 25576).

The map:
  SENİN ÜSSÜN (0, 0): the streamer's 4 silos. Put a missile + a warhead in one: it fires itself at a viewer tower.
  A ring of VIEWER TOWERS 60 blocks out: every attacker gets their own red tower with their name and a silo on top,
  so you see where each missile comes from. İZLEYİCİ ÜSSÜ (160, 0) is the fallback launch site.

Viewers ATTACK (real Ballistix missiles at the streamer's current position, from the viewer's own tower):
  comment "füze"/"roket"  -> Tier 1 + condensive (once per 30 s each)          base -5
  every 500 likes         -> Tier 1 + shrapnel from the latest liker             base -5
  gift 1-4 coins          -> Tier 1 + fragmentation (one per coin, up to 3)      base -5 each
  gift 5-29               -> Tier 2 + thermobaric                                base -10
  gift 30-99              -> Tier 2 chemical + Tier 2 incendiary                 base -10 each
  gift 100+               -> Tier 3 + NUCLEAR                                     base -40
Viewers DEFEND (comment "destek", or follow): a helper "Ahmet · DESTEK" comes to the base with a laser turret and a
  radar for 2 minutes; while helpers are up, half of the incoming missiles are shot down in the air.
  follow also gives the streamer ammo; share gives him a nuclear warhead.
The streamer hits a tower: "AHMET YOK EDİLDİ", the tower is down for 3 minutes.
ROUND (5 min): boss bar "ÜS CANI". Base at 0 -> "ÜS DÜŞTÜ", the top attacker wins a profile look.
  Base standing at the end, or 5 towers down -> "YAYINCI KAZANDI", the top supporter wins a profile look.
Silos are launched by writing their block data (target, items, power) and a 1 s redstone pulse; no wiring needed.
"""
import json, math, queue, random, re, threading, time
from pathlib import Path

import mc

F = mc.FUZE.cmd
HERE = Path(__file__).resolve().parent
STATE = HERE / "fuze.json"
PB = (0, 0)       # streamer base (x, z)
VB = (160, 0)     # viewers' island base (fallback launch site)
MY_SILOS = [(-3, 0), (3, 0), (0, -3), (0, 3)]                       # offsets from PB
V_SILOS = [(dx, dz) for dx in (-8, 8) for dz in (-8, -3, 3, 8)]      # offsets from VB
RING, TOWERS = 60, 12                                                # viewer towers around PB
HELP_SLOTS = [(-6, -6), (6, -6), (-6, 6), (6, 6)]                    # helper posts at the corners of the base
HELP_TIME = 120
TOWER_DOWN = 180
ROUND_S = 300
DAMAGE = {"ballistix:missiletier1": 5, "ballistix:missiletier2": 10, "ballistix:missiletier3": 40}
COOLDOWN = 3.0
q = queue.Queue()
on = [False]
log = print
win = [None]      # callback(uid): the panel looks at that viewer's profile
st = {}
_last = {}
_likes = {"n": 0}
_round = {"start": time.time(), "hp": 100, "dmg": {}, "help": {}, "people": {}, "towers_down": 0}


def J(text, color="white", bold=True):
    return json.dumps({"text": text, "color": color, "bold": bold}, ensure_ascii=False)


def s(x):
    return json.dumps(str(x), ensure_ascii=False)


def load():
    global st
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        st = {}
    st.setdefault("built", False); st.setdefault("gy", {}); st.setdefault("next_silo", 0); st.setdefault("kills", {})
    st.setdefault("towers", {}); st.setdefault("helpers", {}); st.setdefault("kitted", {})
    st.pop("targets", None)


def save():
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def ground(x, z):
    """Height of the first solid block from the top (chunk must be loaded)."""
    for y in range(160, 40, -1):
        if "passed" not in F(f"execute if block {x} {y} {z} #minecraft:replaceable") and \
           "passed" not in F(f"execute if block {x} {y} {z} air") and \
           "passed" not in F(f"execute if block {x} {y} {z} #minecraft:leaves") and \
           "passed" not in F(f"execute if block {x} {y} {z} #minecraft:logs"):
            return y
    return 64


def label(x, y, z, text, color="gold", scale=3.0, tag="evf"):
    F(f'summon minecraft:text_display {x} {y} {z} {{Tags:["{tag}"],billboard:"center",background:1073741824,'
      f'text:{s(J(text, color))},'
      f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[{scale}f,{scale}f,{scale}f]}}}}')


def pad(cx, cz, r, block, y):
    F(f"fill {cx-r} {y+1} {cz-r} {cx+r} {y+20} {cz+r} air")
    F(f"fill {cx-r} {y-3} {cz-r} {cx+r} {y} {cz+r} {block}")


def build():
    F(f"forceload add {PB[0]-RING-8} {PB[1]-RING-8} {PB[0]+RING+8} {PB[1]+RING+8}")
    F(f"forceload add {VB[0]-16} {VB[1]-16} {VB[0]+16} {VB[1]+16}")
    time.sleep(6)
    if not st["gy"].get("p"):
        gp = ground(*PB)
        st["gy"]["p"] = gp
        pad(*PB, 7, "smooth_stone", gp)
        for dx, dz in MY_SILOS:
            F(f"setblock {PB[0]+dx} {gp+1} {PB[1]+dz} ballistix:vls")
        label(PB[0], gp + 6, PB[1], "SENİN ÜSSÜN", "aqua", 4.0)
        label(PB[0], gp + 4.6, PB[1], "siloya füze + bomba koy: kendi kendine ateşlenir", "white", 1.4)
        F(f"setworldspawn {PB[0]} {gp+1} {PB[1]-5}")
    st["gy"].setdefault("v", 64)
    st["built"] = True
    save()


# ---- viewer towers ------------------------------------------------------------------------------------------------

def tower_xyz(i):
    a = 2 * math.pi * i / TOWERS
    return PB[0] + round(RING * math.cos(a)), PB[1] + round(RING * math.sin(a))


def tower_for(person):
    """The viewer's own tower on the ring (built the first time they attack). Returns its record."""
    uid = person["id"]
    t = st["towers"].get(uid)
    if t:
        t["name"] = person["name"]
        return t
    used = {t["i"] for t in st["towers"].values()}
    free = [i for i in range(TOWERS) if i not in used]
    if not free:  # ring full: the quietest viewer gives up their spot
        old = min(st["towers"], key=lambda u: st["towers"][u]["t"])
        drop_tower(old)
        free = [i for i in range(TOWERS) if i not in {t["i"] for t in st["towers"].values()}]
    i = free[0]
    x, z = tower_xyz(i)
    g = ground(x, z)
    top = g + 12
    F(f"fill {x-2} {g+1} {z-2} {x+2} {top+4} {z+2} air")
    F(f"fill {x-2} {g-2} {z-2} {x+2} {g} {z+2} red_nether_bricks")
    F(f"fill {x-1} {g+1} {z-1} {x+1} {top} {z+1} red_nether_bricks")
    F(f"fill {x-2} {top} {z-2} {x+2} {top} {z+2} nether_brick_slab")
    F(f"setblock {x} {top} {z} red_nether_bricks")
    F(f"setblock {x+1} {top+1} {z} ballistix:vls")
    F(f'summon armor_stand {x-1}.5 {top+1} {z}.5 {{Tags:["evm","evm_{i}"],CustomName:{s(J(person["name"][:18], "red"))},'
      f'CustomNameVisible:1b,ShowArms:1b,ArmorItems:[{{}},{{}},{{id:"minecraft:iron_chestplate",count:1}},{{id:"minecraft:player_head",count:1}}]}}')
    F(f"kill @e[tag=evtl_{i}]")
    label(x, top + 5, z, person["name"][:18], "red", 3.0, f"evtl_{i}")
    t = st["towers"][uid] = {"i": i, "name": person["name"], "t": time.time(), "x": x, "z": z, "top": top, "down": 0}
    save()
    announce(f"{person['name']} kulesini kurdu! ({compass(x, z)})", "red")
    return t


def drop_tower(uid):
    t = st["towers"].pop(uid, None)
    if t:
        F(f"kill @e[tag=evm_{t['i']}]")
        F(f"kill @e[tag=evtl_{t['i']}]")
        F(f"fill {t['x']-2} {t['top']-12} {t['z']-2} {t['x']+2} {t['top']+4} {t['z']+2} air")


def compass(x, z):
    a = math.degrees(math.atan2(z - PB[1], x - PB[0])) % 360
    return ["doğu", "güneydoğu", "güney", "güneybatı", "batı", "kuzeybatı", "kuzey", "kuzeydoğu"][int((a + 22.5) // 45) % 8]


# ---- helpers (support) --------------------------------------------------------------------------------------------

def helper(person, p):
    """A named helper with a laser turret + radar at one of the base corners, for HELP_TIME seconds."""
    uid, now = person["id"], time.time()
    _round["help"][uid] = _round["help"].get(uid, 0) + 1
    _round["people"][uid] = person
    for h in st["helpers"].values():
        if h["uid"] == uid:
            h["until"] = now + HELP_TIME
            act(f"{person['name']} desteğini uzattı! (+2 dk)", "aqua")
            save()
            return
    used = {int(k) for k in st["helpers"]}
    free = [i for i in range(len(HELP_SLOTS)) if i not in used]
    if not free:  # all posts taken: the one ending soonest is relieved
        k = min(st["helpers"], key=lambda k: st["helpers"][k]["until"])
        end_helper(k)
        free = [int(k)]
    i = free[0]
    dx, dz = HELP_SLOTS[i]
    x, z, y = PB[0] + dx, PB[1] + dz, st["gy"]["p"] + 1
    F(f"setblock {x} {y} {z} ballistix:laserturret")
    F(f"setblock {x} {y} {z + (1 if dz > 0 else -1)} ballistix:firecontrolradar")
    F(f'summon armor_stand {x + (1 if dx < 0 else -1)}.5 {y} {z}.5 {{Tags:["evh","evh_{i}"],CustomName:{s(J(person["name"][:16] + " · DESTEK", "aqua"))},'
      f'CustomNameVisible:1b,ShowArms:1b,ArmorItems:[{{id:"minecraft:diamond_boots",count:1}},{{id:"minecraft:diamond_leggings",count:1}},'
      f'{{id:"minecraft:diamond_chestplate",count:1}},{{id:"minecraft:player_head",count:1}}],HandItems:[{{id:"ballistix:rocketlauncher",count:1}},{{}}]}}')
    st["helpers"][str(i)] = {"uid": uid, "name": person["name"], "until": now + HELP_TIME, "x": x, "z": z}
    save()
    power_helpers()
    F(f"execute at {p} run playsound minecraft:block.beacon.activate master @a ~ ~ ~ 2 1.2")
    F(f'title @a actionbar {J(person["name"] + " DESTEĞE GELDİ! Lazer bataryası kuruldu (2 dk)", "aqua")}')


def power_helpers():
    y = st["gy"]["p"] + 1
    for k, h in st["helpers"].items():
        dz = 1 if HELP_SLOTS[int(k)][1] > 0 else -1
        F(f"data merge block {h['x']} {y} {h['z'] + dz} {{propertydata:{{joules:200000.0d,running:1b}}}}")
        F(f"data merge block {h['x']} {y} {h['z']} {{propertydata:{{joules:200000.0d,bound:[I;{h['x']},{y},{h['z'] + dz}],islinked:1b}}}}")


def end_helper(k):
    h = st["helpers"].pop(str(k), None)
    if h:
        y = st["gy"]["p"] + 1
        dz = 1 if HELP_SLOTS[int(k)][1] > 0 else -1
        F(f"setblock {h['x']} {y} {h['z']} air")
        F(f"setblock {h['x']} {y} {h['z'] + dz} air")
        F(f"kill @e[tag=evh_{k}]")
        act(f"{h['name']} destekten ayrıldı", "gray")
        save()


# ---- launching ----------------------------------------------------------------------------------------------------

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


def launch(x, z, y, missile, warhead, target, below="red_concrete"):
    tx, ty, tz = target
    F(f'data merge block {x} {y} {z} {{propertydata:{{machineinventory:{{0:{{id:"{missile}",count:1}},1:{{id:"{warhead}",count:1}},2:{{}},size:3}},'
      f'joules:10000.0d,target:[I;{tx},{ty},{tz}],hasmissile:1b,hasexplosive:1b}}}}')
    pulse(x, y - 1, z, below)


def act(text, color="red"):
    F(f"title @a actionbar {J(text, color)}")


def announce(text, color="yellow"):
    F(f"tellraw @a {J(text, color)}")


def fire_at_streamer(p, person, missile, warhead, label_txt, big=False):
    xyz = pos(p)
    if not xyz:
        return
    uid = person["id"]
    _round["people"][uid] = person
    t = tower_for(person)
    if t["down"] > time.time():   # their tower is down: the missile comes from the island base
        i = st["next_silo"] % len(V_SILOS)
        st["next_silo"] = i + 1
        dx, dz = V_SILOS[i]
        launch(VB[0] + dx, VB[1] + dz, st["gy"]["v"] + 1, missile, warhead, xyz)
        where = "adadan"
    else:
        t["t"] = time.time()
        launch(t["x"] + 1, t["z"], t["top"] + 1, missile, warhead, xyz, below="red_nether_bricks")
        where = compass(t["x"], t["z"])
    F(f"execute at {p} run playsound minecraft:entity.wither.spawn master {p} ~ ~ ~ {1.0 if big else 0.4} {0.6 if big else 1.4}")
    if big:
        F(f'title @a title {J("NÜKLEER FÜZE!", "dark_red")}')
        F(f'title @a subtitle {J(person["name"] + " ateşledi · KAÇ!", "yellow")}')
    act(f"{person['name']}: {label_txt} GELİYOR! ({where}) KAÇ!")
    intercepted = False
    if st["helpers"] and random.random() < 0.5:   # a helper's laser gets it in the air
        time.sleep(1.5)
        F("ballistix wipeallmissiles")
        h = random.choice(list(st["helpers"].values()))
        F(f"execute at {p} run particle minecraft:explosion_emitter ~ ~25 ~ 2 2 2 0 3 force @a")
        F(f"execute at {p} run playsound minecraft:entity.generic.explode master @a ~ ~20 ~ 3 0.8")
        act(f"{h['name']}'in lazeri {person['name']}'in füzesini DÜŞÜRDÜ!", "aqua")
        _round["help"][h["uid"]] = _round["help"].get(h["uid"], 0) + 1
        intercepted = True
    if not intercepted:
        dmg = DAMAGE.get(missile, 5)
        _round["hp"] = max(0, _round["hp"] - dmg)
        _round["dmg"][uid] = _round["dmg"].get(uid, 0) + dmg
        hp_bar()
    save()


def hp_bar():
    hp = _round["hp"]
    left = max(0, int(ROUND_S - (time.time() - _round["start"])))
    F(f"bossbar set evora:us value {hp}")
    F(f"bossbar set evora:us color {'green' if hp > 60 else 'yellow' if hp > 25 else 'red'}")
    F(f'bossbar set evora:us name {json.dumps({"text": "", "extra": [{"text": "ÜS CANI ", "color": "aqua", "bold": True}, {"text": f"{hp}/100", "color": "white", "bold": True}, {"text": f"  ·  tur {left // 60}:{left % 60:02d}  ·  yıkılan kule {_round['towers_down']}/5", "color": "gray"}]}, ensure_ascii=False)}')


def end_round(streamer_won):
    pick = _round["help"] if streamer_won else _round["dmg"]
    uid = max(pick, key=lambda u: pick[u]) if pick else None
    who = _round["people"].get(uid, {}).get("name") if uid else None
    if streamer_won:
        F(f'title @a title {J("YAYINCI KAZANDI!", "green")}')
        F(f'title @a subtitle {J(("En büyük destek: " + who) if who else "Üs ayakta kaldı", "white")}')
    else:
        F(f'title @a title {J("ÜS DÜŞTÜ!", "dark_red")}')
        F(f'title @a subtitle {J(("En çok vuran: " + who) if who else "İzleyiciler kazandı", "yellow")}')
    F("execute as @a at @s run playsound minecraft:ui.toast.challenge_complete master @s ~ ~ ~ 4 1")
    if who:
        announce(f"Turun kazananı {who}! Profiline bakıyoruz!", "gold")
        if win[0]:
            try:
                win[0](uid)
            except Exception:
                pass
    _round.update(start=time.time(), hp=100, dmg={}, help={}, towers_down=0)
    hp_bar()


def handle(kind, person, kw, p):
    uid, now = person["id"], time.time()
    if kind == "comment":
        text = (kw.get("text") or "").lower()
        if re.search(r"f[uü]ze|roket|n[uü]kle", text) and now - _last.get(uid, 0) >= 30:
            _last[uid] = now
            fire_at_streamer(p, person, "ballistix:missiletier1", "ballistix:condensive", "FÜZE")
        elif re.search(r"destek|yard[iı]m|koru", text) and now - _last.get((uid, "d"), 0) >= 30:
            _last[(uid, "d")] = now
            helper(person, p)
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
        helper(person, p)
    elif kind == "share":
        F(f"give {p} ballistix:nuclear")
        act(f"{person['name']} paylaştı: sana NÜKLEER BAŞLIK!", "aqua")


def my_silos(p):
    """The streamer's silos fire themselves once loaded: at a random standing viewer tower."""
    gp = st["gy"]["p"] + 1
    now = time.time()
    for dx, dz in MY_SILOS:
        x, z = PB[0] + dx, PB[1] + dz
        r = F(f"data get block {x} {gp} {z} propertydata")
        if "hasmissile: 1b" in r and "hasexplosive: 1b" in r:
            up = [t for t in st["towers"].values() if t["down"] <= now]
            if up:
                t = random.choice(up)
                tgt, name = (t["x"] - 1, t["top"] + 1, t["z"]), t["name"]
            else:
                tgt, name = (VB[0], st["gy"]["v"] + 2, VB[1]), "İzleyici adası"
            F(f"data merge block {x} {gp} {z} {{propertydata:{{joules:10000.0d,target:[I;{tgt[0]},{tgt[1]},{tgt[2]}]}}}}")
            pulse(x, gp - 1, z, "smooth_stone")
            announce(f"Yayıncı füze ateşledi! Hedef: {name}", "aqua")


def check_towers():
    now = time.time()
    for uid, t in list(st["towers"].items()):
        if t["down"] > now:
            continue
        if t["down"] and t["down"] <= now:   # back up after the downtime
            t["down"] = 0
            F(f'summon armor_stand {t["x"]-1}.5 {t["top"]+1} {t["z"]}.5 {{Tags:["evm","evm_{t["i"]}"],CustomName:{s(J(t["name"][:18], "red"))},'
              f'CustomNameVisible:1b,ShowArms:1b,ArmorItems:[{{}},{{}},{{id:"minecraft:iron_chestplate",count:1}},{{id:"minecraft:player_head",count:1}}]}}')
            announce(f"{t['name']} kulesini onardı!", "red")
            continue
        if "passed" not in F(f"execute if entity @e[tag=evm_{t['i']}]"):
            t["down"] = now + TOWER_DOWN
            st["kills"][t["name"]] = st["kills"].get(t["name"], 0) + 1
            _round["towers_down"] += 1
            F(f'title @a title {J(t["name"].upper(), "red")}')
            F(f'title @a subtitle {J("YOK EDİLDİ! (kule 3 dk sustu)", "gold")}')
            F("execute as @a at @s run playsound minecraft:entity.firework_rocket.large_blast master @s ~ ~ ~ 3 1")
            announce(f"{t['name']}'in kulesi yok edildi!", "gold")
            save()
            if _round["towers_down"] >= 5:
                end_round(True)


def worker():
    load()
    F('bossbar add evora:us "ÜS CANI"')
    F("bossbar set evora:us max 100")
    F("bossbar set evora:us players @a")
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
                    F("bossbar set evora:us players @a")
                    if not st["kitted"].get(p):
                        kit(p)
                        st["kitted"][p] = True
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
                check_towers()
                power_helpers()
                for k, h in list(st["helpers"].items()):
                    if h["until"] < now:
                        end_helper(k)
                if _round["hp"] <= 0:
                    end_round(False)
                elif now - _round["start"] >= ROUND_S:
                    end_round(True)
                hp_bar()
        except ConnectionRefusedError:
            time.sleep(10)   # the missile server isn't running: nothing to do
        except Exception as e:
            log("füze hata:", type(e).__name__, str(e)[:100])
            time.sleep(2)


def event(kind, p, **kw):
    if on[0] and p is not None:
        q.put((kind, dict(id=p["id"], name=p.get("name") or p["id"]), kw))


def start(logger=print, on_win=None):
    global log
    log = logger
    win[0] = on_win
    on[0] = True
    threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":  # python stream/fuze.py   -> (re)build the streamer base now
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    load()
    build()
    print("üs hazır", st["gy"])
