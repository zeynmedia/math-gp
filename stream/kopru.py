"""KÖPRÜ SAVAŞI: the streamer bridges across an amplified valley, viewers try to stop him.

World: dimension evora:kopru (datapack stream/evora_kopru_dp, amplified terrain). The bridge starts on a summit at
x=-110, deck y=200, and runs south (+z) over forest, cliffs and a lake 60-140 blocks below.

Levels: each level is a gap of LEN blocks between two floating platforms, built from that level's block
(Tahta -> Taş -> Demir -> Altın -> Elmas -> Zümrüt -> Obsidyen -> Efsane...). The boss bar on top shows the progress.
Reach the far platform: level up, new blocks + better sword, the next gap is longer.

Viewers (only while the streamer is in the bridge world):
  comment "tnt"   -> a TNT with their name falls next to him (once per 20 s each)
  comment "zombi" -> a zombie with their name comes after him on the bridge (once per 20 s each)
  every 300 likes -> a zombie from the latest liker; every 1000 likes -> TNT rain
  gift 1-4 coins -> that many TNT | 5-29 -> 3 zombies + 2 TNT | 30-99 -> zombie army | 100+ -> BOSS zombie
  follow -> golden apple for the streamer | share -> a totem (one free death)
Fall off -> back to the level's platform; "X SENİ DÜŞÜRDÜ" for whoever hit him last, and their pet gets XP.
"""
import json, queue, random, re, threading, time
from pathlib import Path

import mc

HERE = Path(__file__).resolve().parent
STATE = HERE / "kopru.json"
DIM = "evora:kopru"
BX, BY = -110, 200          # bridge line x, deck height (player stands at BY+1)
Z_START = -112              # centre of the first platform, on the summit
LEVELS = [  # name, colour (text), bossbar colour, block, sword, gap length
    ("TAHTA KÖPRÜ", "#C69A5B", "yellow", "oak_planks", "wooden_sword", 40),
    ("TAŞ KÖPRÜ", "gray", "white", "stone_bricks", "stone_sword", 50),
    ("DEMİR KÖPRÜ", "white", "white", "iron_block", "iron_sword", 60),
    ("ALTIN KÖPRÜ", "gold", "yellow", "gold_block", "iron_sword", 70),
    ("ELMAS KÖPRÜ", "aqua", "blue", "diamond_block", "diamond_sword", 80),
    ("ZÜMRÜT KÖPRÜ", "green", "green", "emerald_block", "diamond_sword", 90),
    ("OBSİDYEN KÖPRÜ", "dark_purple", "purple", "obsidian", "netherite_sword", 100),
    ("EFSANE KÖPRÜ", "light_purple", "pink", "crying_obsidian", "netherite_sword", 120),
]
MAX_ZOMBIES = 14

q = queue.Queue()
on = [False]
log = print
st = {}
_last = {}            # (uid, what) -> time, per-viewer cooldowns
_blame = [None, 0]    # (person, time): who hit the streamer last
_likes = {"n": 0, "who": None}


def lvl(i=None):
    i = st["level"] if i is None else i
    return LEVELS[min(i, len(LEVELS) - 1)]


def s(x):
    return json.dumps(str(x), ensure_ascii=False)


def load():
    global st
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        st = {"level": 0, "zc": Z_START, "best": 0, "falls": 0, "built": -1, "hits": {}}


def save():
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def d(c):
    return mc.cmd(f"execute in {DIM} run {c}")


def target_zc():
    return st["zc"] + 3 + lvl()[5] + 4


def platform(zc, i, goal=False):
    name, color, _, block, _, _ = lvl(i)
    d(f"fill {BX-3} {BY+1} {zc-3} {BX+3} {BY+8} {zc+3} air")
    d(f"fill {BX-3} {BY} {zc-3} {BX+3} {BY} {zc+3} {block}")
    for dx in (-3, 3):
        for dz in (-3, 3):
            d(f"setblock {BX+dx} {BY} {zc+dz} sea_lantern")
    d(f"kill @e[type=text_display,tag=evk,x={BX},y={BY+5},z={zc},distance=..3]")
    title = ("HEDEF · " if goal else "") + name
    d(f'summon text_display {BX} {BY+5} {zc} {{Tags:["evk"],billboard:"center",background:1073741824,'
      f'text:{{text:{s(title)},color:"{color}",bold:true}},'
      f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[4f,4f,4f]}}}}')
    if goal:  # two glowing pillars so the target is visible from far away
        for dx in (-3, 3):
            d(f"fill {BX+dx} {BY+1} {zc-3} {BX+dx} {BY+6} {zc-3} {block}")
            d(f"setblock {BX+dx} {BY+7} {zc-3} sea_lantern")


def build_level():
    """Platform under the streamer + the goal platform of the current level (once per level)."""
    if st.get("built") == st["level"]:
        return
    platform(st["zc"], st["level"])
    d(f"fill {BX-2} {BY+1} {st['zc']+4} {BX+2} {BY+10} {target_zc()-4} air")   # clear the mountain out of the way
    d(f"fill {BX-2} {BY} {st['zc']+4} {BX+2} {BY} {target_zc()-4} air")
    platform(target_zc(), st["level"] + 1, goal=True)
    st["built"] = st["level"]
    save()


def player():
    m = re.search(r"online:\s*(.+)", mc.cmd("list"))
    return m.group(1).split(",")[0].strip() if m and m.group(1).strip() else None


def kit(p):
    name, color, _, block, sword, _ = lvl()
    mc.cmd(f"clear {p} #minecraft:swords")
    mc.cmd(f"give {p} {sword}")
    mc.cmd(f"give {p} {block} 128")
    mc.cmd(f"give {p} cooked_beef 16")


def bar(prog):
    name, color, bcol, _, _, length = lvl()
    mc.cmd(f"bossbar set evora:kopru color {bcol}")
    mc.cmd(f"bossbar set evora:kopru max {length}")
    mc.cmd(f"bossbar set evora:kopru value {max(0, min(length, prog))}")
    mc.cmd(f'bossbar set evora:kopru name {{text:"",extra:[{{text:{s(name)},color:"{color}",bold:true}},'
           f'{{text:" · {max(0, prog)}/{length} blok · Seviye {st["level"]+1}",color:"white"}}]}}')


def to_checkpoint(p):
    mc.cmd(f"execute in {DIM} run tp {p} {BX}.5 {BY+1} {st['zc']}.5 0 0")


def start_game(p):
    """Puts the streamer on the current level's platform, survival, kit."""
    build_level()
    to_checkpoint(p)
    mc.cmd(f"gamemode survival {p}")
    mc.cmd(f"execute in {DIM} run spawnpoint {p} {BX} {BY+1} {st['zc']}")
    kit(p)
    bar(0)


def level_up(p):
    st["level"] += 1
    st["zc"] = target_zc()
    st["best"] = 0
    save()
    build_level()
    name, color, *_ = lvl()
    mc.cmd(f'title @a subtitle {{text:"Seviye {st["level"]+1} · sıradaki boşluk {lvl()[5]} blok",color:"white"}}')
    mc.cmd(f'title @a title {{text:{s(name + "!")},color:"{color}",bold:true}}')
    mc.cmd(f"execute at {p} run playsound minecraft:ui.toast.challenge_complete master @a ~ ~ ~ 4 1")
    mc.cmd(f"execute at {p} run particle minecraft:totem_of_undying ~ ~1 ~ 1 2 1 0.5 300 force @a")
    for dx in (-3, 0, 3):
        mc.cmd(f'execute at {p} run summon firework_rocket ~{dx} ~1 ~ {{LifeTime:25,FireworksItem:{{id:"minecraft:firework_rocket",count:1,'
               f'components:{{"minecraft:fireworks":{{explosions:[{{shape:"large_ball",colors:[I;16766720,16711680,65535]}}]}}}}}}}}')
    mc.cmd(f"execute in {DIM} run spawnpoint {p} {BX} {BY+1} {st['zc']}")
    kit(p)
    announce(f"{name} başladı! Boşluk {lvl()[5]} blok.", color)


def announce(text, color="yellow"):
    mc.cmd(f'tellraw @a {{text:{s(text)},color:"{color}",bold:true}}')


def act(text, color="red"):
    mc.cmd(f'title @a actionbar {{text:{s(text)},color:"{color}",bold:true}}')


def in_world(p):
    return DIM in mc.cmd(f"data get entity {p} Dimension")


def pos(p):
    m = re.findall(r"(-?[\d.]+)d", mc.cmd(f"data get entity {p} Pos"))
    return tuple(map(float, m[:3])) if len(m) >= 3 else None


# ---- what viewers send --------------------------------------------------------------------------------------------

def blame(person):
    _blame[0], _blame[1] = person, time.time()


def zombies():
    m = re.search(r"(\d+)", mc.cmd(f"execute in {DIM} if entity @e[tag=evz]") or "")
    return int(m.group(1)) if m else 0


def tnt(p, person, n=1):
    for _ in range(n):
        dx, dz = random.randint(-2, 2), random.randint(-3, 4)
        mc.cmd(f'execute at {p} run summon tnt ~{dx} ~6 ~{dz} {{fuse:60s,Tags:["evt"],CustomName:{s(person["name"][:18])},CustomNameVisible:1b}}')
    blame(person)


def zombie(p, person, boss=False):
    if not boss and zombies() >= MAX_ZOMBIES:
        return
    xyz = pos(p)
    if not xyz:
        return
    x, y, z = xyz
    zz = max(st["zc"], int(z) - 7)   # behind him on the bridge (or on the level platform)
    sx = int(x) if "passed" not in d(f"execute if block {int(x)} {BY} {zz} air") else BX
    name = person["name"][:18] + (" (BOSS)" if boss else "")
    hp = 80 if boss else 20
    r = d(f'summon husk {sx} {BY+1} {zz} {{Tags:["evz"],CustomName:{{text:{s(name)},color:"{"dark_red" if boss else "red"}",bold:true}},'
          f'CustomNameVisible:1b,PersistenceRequired:1b,Health:{hp}f,'
          f'attributes:[{{id:"minecraft:follow_range",base:64}},{{id:"minecraft:max_health",base:{hp}}}'
          + (',{id:"minecraft:scale",base:2.5},{id:"minecraft:attack_damage",base:7}' if boss else '') + ']}')
    if boss:
        d(f"effect give @e[tag=evz,type=husk,x={sx},y={BY+1},z={zz},distance=..2] minecraft:glowing infinite 0 true")
    blame(person)
    return r


def handle(kind, person, kw, p):
    uid, now = person["id"], time.time()

    def ready(what, sec=20):
        if now - _last.get((uid, what), 0) < sec:
            return False
        _last[(uid, what)] = now
        return True

    if kind == "comment":
        text = (kw.get("text") or "").lower()
        if "tnt" in text and ready("tnt"):
            tnt(p, person)
            act(f"{person['name']} TNT attı!")
        elif re.search(r"zomb", text) and ready("zombi"):
            zombie(p, person)
            act(f"{person['name']} zombi yolladı!", "dark_green")
    elif kind == "like":
        _likes["n"] += int(kw.get("count", 1) or 1)
        _likes["who"] = person
        while _likes["n"] >= 300:
            _likes["n"] -= 300
            _likes["k"] = _likes.get("k", 0) + 1
            if _likes["k"] % 3 == 0:
                tnt(p, person, 4)
                act(f"BEĞENİ YAĞMURU! {person['name']} 4 TNT yağdırdı", "gold")
            else:
                zombie(p, person)
                act(f"Beğeniler zombi çağırdı: {person['name']}", "dark_green")
    elif kind == "gift":
        c = int(kw.get("coins", 1) or 1)
        if c >= 100:
            zombie(p, person, boss=True)
            tnt(p, person, 6)
            mc.cmd(f'title @a title {{text:"BOSS!",color:"dark_red",bold:true}}')
            mc.cmd(f'title @a subtitle {{text:{s(person["name"] + " dev zombisini yolladı")},color:"white"}}')
        elif c >= 30:
            for _ in range(8):
                zombie(p, person)
            tnt(p, person, 4)
            announce(f"{person['name']} ZOMBİ ORDUSU yolladı!", "dark_green")
        elif c >= 5:
            for _ in range(3):
                zombie(p, person)
            tnt(p, person, 2)
            act(f"{person['name']}: 3 zombi + 2 TNT!", "light_purple")
        else:
            tnt(p, person, min(5, c))
            act(f"{person['name']} {min(5, c)} TNT attı!", "light_purple")
    elif kind == "follow":
        mc.cmd(f"give {p} golden_apple")
        act(f"{person['name']} takip etti: sana altın elma!", "gold")
    elif kind == "share":
        mc.cmd(f"give {p} totem_of_undying")
        act(f"{person['name']} paylaştı: sana ölümsüzlük totemi!", "aqua")


def fell(p):
    st["falls"] = st.get("falls", 0) + 1
    to_checkpoint(p)
    who, t = _blame
    if who and time.time() - t < 15:
        st["hits"][who["id"]] = st["hits"].get(who["id"], 0) + 1
        mc.cmd(f'title @a title {{text:"DÜŞTÜN!",color:"red",bold:true}}')
        mc.cmd(f'title @a subtitle {{text:{s(who["name"] + " SENİ DÜŞÜRDÜ")},color:"yellow"}}')
        announce(f"{who['name']} yayıncıyı köprüden düşürdü! (+300 XP petine)", "red")
        try:
            import pets
            pets.event("bonus", who, xp=300)
        except Exception:
            pass
    else:
        mc.cmd('title @a title {text:"DÜŞTÜN!",color:"red",bold:true}')
        mc.cmd('title @a subtitle {text:"kendi kendine...",color:"gray"}')
    _blame[0] = None
    save()


def tick(p, now, refill):
    xyz = pos(p)
    if not xyz:
        return
    x, y, z = xyz
    if y < BY - 8:
        fell(p)
        return
    if abs(y - (BY + 1)) < 0.01:   # standing on the deck
        prog = int(z) - (st["zc"] + 3)
        if prog > st["best"]:
            st["best"] = min(prog, lvl()[5])
            bar(st["best"])
        if z >= target_zc() - 3.5 and abs(x - BX) <= 3.5:
            level_up(p)
            bar(0)
    if refill:
        block = lvl()[3]
        m = re.search(r"(\d+)", mc.cmd(f"clear {p} {block} 0") or "")
        if not m or int(m.group(1)) < 64:
            mc.cmd(f"give {p} {block} 64")
        d(f"kill @e[tag=evz,y=-64,dy={BY-40+64}]")   # zombies that fell off


def worker():
    load()
    mc.cmd('bossbar add evora:kopru "KÖPRÜ"')
    mc.cmd("bossbar set evora:kopru style notched_10")
    was_in = False
    last_refill = 0
    seen = [None]
    while True:
        try:
            item = q.get(timeout=0.3)
        except queue.Empty:
            item = None
        try:
            p = player()
            if p != seen[0]:   # someone (re)joined: the bridge game is on -> straight onto the bridge
                seen[0] = p
                if p and st.get("active", True) and not in_world(p):
                    start_game(p)
            inside = bool(p) and in_world(p)
            if inside != was_in:
                mc.cmd(f"bossbar set evora:kopru visible {'true' if inside else 'false'}")
            if not inside:
                was_in = False
                continue
            if not was_in:
                was_in = True
                mc.cmd("bossbar set evora:kopru players @a")
                build_level()
                bar(st["best"])
            if item:
                handle(*item, p)
            now = time.time()
            tick(p, now, now - last_refill > 5)
            if now - last_refill > 5:
                last_refill = now
        except ConnectionRefusedError:
            time.sleep(5)
        except Exception as e:
            log("köprü hata:", type(e).__name__, str(e)[:100])
            time.sleep(1)


def event(kind, p, **kw):
    if on[0] and p is not None:
        q.put((kind, dict(id=p["id"], name=p.get("name") or p["id"], follow=p.get("follow", False)), kw))


def start(logger=print):
    global log
    log = logger
    on[0] = True
    threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":  # python stream/kopru.py  -> put the streamer on the bridge now
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    load()
    p = player()
    print("oyuncu:", p)
    if p:
        mc.cmd('bossbar add evora:kopru "KÖPRÜ"')
        mc.cmd("bossbar set evora:kopru players @a")
        mc.cmd("bossbar set evora:kopru style notched_10")
        start_game(p)
        save()
