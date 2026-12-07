"""Viewer pets on the Minecraft farm (minecraft/ server, built by mc_build.py).

Every viewer who writes a comment gets a pet with their profile picture, name and level floating above it.

The game, in one line: everything a viewer does gives XP, XP gives levels, levels make the pet bigger.
  like 2 XP each (likes are the main fuel) | comment 10 XP (once per 3 s) | share 100 | follow 200 | gift 200 per coin
  level = floor(sqrt(XP / 10)) + 1        size = 0.6 + 0.12 per level, up to 6x
  Yavru 1-4 | Genç 5-9 | Yetişkin 10-14 | DEV 15-24 (moves to the stage on the lake) | EFSANE 25+ (always glows)
  e.g. ~1000 likes or 10 roses -> DEV;  ~2900 likes or one 29-coin gift -> EFSANE
Every 5 minutes a round ends: the sidebar shows the round's XP, the top one wins a profile look on the tablet.
The panel feeds events in with event(); a worker thread talks to the server over RCON, so TikTok events never wait.
State lives in stream/pets.json; the animals themselves stay in the world between streams.
"""
import io, json, queue, random, re, threading, time, urllib.request
from pathlib import Path

import mc

HERE = Path(__file__).resolve().parent
STATE = HERE / "pets.json"
Y = 71          # standing level in the pet meadow (minecraft/ciftlik, built by mc_build_farm.py)
STAGE_Y = 64    # the giants' stage floats on the lake

# what a viewer can ask for in a comment -> (entity, pen)
KINDS = {
    "köpek": ("wolf", "nw"), "kopek": ("wolf", "nw"), "tilki": ("fox", "nw"),
    "kedi": ("cat", "ne"), "tavşan": ("rabbit", "ne"), "tavsan": ("rabbit", "ne"), "kurbağa": ("frog", "ne"), "kurbaga": ("frog", "ne"),
    "tavuk": ("chicken", "sw"), "domuz": ("pig", "sw"), "inek": ("cow", "sw"), "koyun": ("sheep", "sw"), "at": ("horse", "sw"),
    "panda": ("panda", "se"), "ayı": ("polar_bear", "se"), "ayi": ("polar_bear", "se"), "lama": ("llama", "se"), "keçi": ("goat", "se"),
}
NAMES = {"wolf": "köpeği", "fox": "tilkisi", "cat": "kedisi", "rabbit": "tavşanı", "frog": "kurbağası", "chicken": "tavuğu",
         "pig": "domuzu", "cow": "ineği", "sheep": "koyunu", "horse": "atı", "panda": "pandası", "polar_bear": "ayısı",
         "llama": "laması", "goat": "keçisi"}
PENS = {"nw": (314, -30, 330, -18), "ne": (338, -30, 354, -18), "sw": (314, -10, 330, 2), "se": (338, -10, 354, 2)}
STAGE = (301, 21, 321, 35)
XP = {"like": 2, "comment": 10, "share": 100, "follow": 200, "coin": 200}
STAGES = [(25, "EFSANE", "light_purple"), (15, "DEV", "gold"), (10, "Yetişkin", "aqua"), (5, "Genç", "green"), (1, "Yavru", "white")]
GIANT_LV, LEGEND_LV = 15, 25
MAX_AWAKE = 60          # more than this many pets on the farm: the quietest go to sleep in the barn
SLEEP_AFTER = 15 * 60   # ...if they've been quiet this long
ROUND_S = 5 * 60        # every round the biggest pet of the round wins a profile look
AV = 32                 # avatar is AV x AV pixels
PX = ""      # one gapless pixel: needs the evora_px resource pack (stream/evora_px) in the client

pets = {}   # uid -> {n, name, kind, size, awake, last, giant, avatar_done}
q = queue.Queue()
on = [False]
log = print
win = [None]   # callback(uid): the panel looks at the winner's profile
_dirty = set()
_round = {"start": time.time(), "grown": {}}


def load():
    global pets
    try:
        pets = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        pets = {}


def save():
    try:
        STATE.write_text(json.dumps(pets, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def event(kind, p, **kw):
    """From the panel: kind is comment / like / gift / follow; p is the panel's person dict."""
    if on[0] and p is not None:
        q.put((kind, dict(id=p["id"], name=p.get("name") or p["id"], avatar=p.get("avatar", ""), follow=p.get("follow", False)), kw))


def s(x):  # SNBT string
    return json.dumps(str(x), ensure_ascii=False)


def sel(pet, av=False):
    return f"@e[tag={'eva' if av else 'evp'}_{pet['n']},limit=1]"


def avatar_rows(url):
    """The profile picture as AV rows of coloured full-block characters (neighbouring same colours merged)."""
    from PIL import Image
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    raw = urllib.request.urlopen(req, timeout=10).read()
    im = Image.open(io.BytesIO(raw)).convert("RGB").resize((AV, AV), Image.LANCZOS)
    rows = []
    for y in range(AV):
        runs = []
        for x in range(AV):
            r, g, b = (min(255, (c // 8) * 8 + 4) for c in im.getpixel((x, y)))  # fewer distinct colours -> more merging
            col = f"#{r:02X}{g:02X}{b:02X}"
            if runs and runs[-1][0] == col:
                runs[-1][1] += 1
            else:
                runs.append([col, 1])
        parts = [f'{{text:"{PX * n}",color:"{c}",font:"evora:px"}}' for c, n in runs]
        chunks, cur = [], []                       # RCON packets top out near 1446 bytes: split long rows
        for p in parts:
            if cur and len(",".join(cur + [p]).encode()) > 1100:
                chunks.append(",".join(cur)); cur = []
            cur.append(p)
        chunks.append(",".join(cur))
        rows.append(chunks)
    return rows


def level(xp):
    return int((max(0, xp) / 10) ** 0.5) + 1


def size_of(lv):
    return round(min(6.0, 0.6 + 0.12 * (lv - 1)), 2)


def stage(lv):
    return next((name, color) for need, name, color in STAGES if lv >= need)


def name_part(pet, p_follow=True):
    lv = level(pet.get("xp", 0))
    st, color = stage(lv)
    nc = "gold" if pet.get("coins") else ("white" if p_follow else "gray")
    return (f'{{text:"",extra:[{{text:{s(pet["name"][:18])},color:"{nc}",bold:true}},'
            f'{{text:" Lv {lv} ",color:"yellow",bold:true}},{{text:{s(st)},color:"{color}",bold:true}}]}}')


def av_scale(pet):
    return round(0.12 * (0.7 + 0.3 * pet["size"]), 3)


def name_scale(pet):
    return round(7 * av_scale(pet), 3)


def tf(scale, y):
    return (f"{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,{y:.3f}f,0f],"
            f"scale:[{scale}f,{scale}f,{scale}f]}}")


def layout(pet):
    """Name line just above the pet, the picture above the name; both grow with the pet."""
    sn = name_scale(pet)
    mc.cmd(f"data modify entity {sel(pet, True)} transformation set value {tf(av_scale(pet), 0.35 + 0.25 * sn + 0.05)}")
    mc.cmd(f"data modify entity @e[tag=evn_{pet['n']},limit=1] transformation set value {tf(sn, 0.35)}")


def draw(pet, url, follow):
    """(Re)draw the floating picture + name above the pet."""
    a = sel(pet, True)
    mc.cmd(f"data modify entity @e[tag=evn_{pet['n']},limit=1] text set value {name_part(pet, follow)}")
    mc.cmd(f'data modify entity {a} text set value {{text:"",extra:[""]}}')
    if url:
        try:
            for chunks in avatar_rows(url):
                for c in chunks:
                    mc.cmd(f'data modify entity {a} text.extra append value {{text:"",extra:[{c}]}}')
                mc.cmd(f'data modify entity {a} text.extra append value "\\n"')
            pet["avatar_done"] = True
        except Exception as e:
            log("pet resmi alınamadı:", pet["name"], type(e).__name__)


def spawn(pet, url, follow):
    ent, pen = pet["kind"], KINDS_BY_ENT[pet["kind"]]
    x1, z1, x2, z2 = STAGE if pet.get("giant") else PENS[pen]
    x, z = random.randint(x1, x2), random.randint(z1, z2)
    y = STAGE_Y if pet.get("giant") else Y
    sc = av_scale(pet)
    mc.cmd(f"kill @e[tag=evp_{pet['n']}]")
    mc.cmd(f"kill @e[tag=eva_{pet['n']}]")
    mc.cmd(f"kill @e[tag=evn_{pet['n']}]")
    r = mc.cmd(
        f'summon minecraft:{ent} {x} {y} {z} {{Tags:["evpet","evp_{pet["n"]}"],PersistenceRequired:1b,Invulnerable:1b,'
        f'CustomName:{s(pet["name"][:18])},CustomNameVisible:0b,'
        f'Passengers:[{{id:"minecraft:text_display",Tags:["evav","eva_{pet["n"]}"],billboard:"center",background:0,line_width:400,'
        f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0.35f,0f],scale:[{sc}f,{sc}f,{sc}f]}},'
        f'text:{{text:"",extra:[""]}}}},'
        f'{{id:"minecraft:text_display",Tags:["evav","evn_{pet["n"]}"],billboard:"center",background:1073741824,line_width:600,'
        f'transformation:{tf(name_scale(pet), 0.35)},text:""}}]}}')
    if "Summoned" not in r:
        log("pet doğmadı:", pet["name"], r[:120])
        return False
    mc.cmd(f"attribute {sel(pet)} minecraft:scale base set {pet['size']:.2f}")
    pet["awake"] = True
    layout(pet)
    draw(pet, url, follow)
    return True


KINDS_BY_ENT = {}
for _k, (_e, _p) in KINDS.items():
    KINDS_BY_ENT.setdefault(_e, _p)


def announce(text, color="yellow"):
    mc.cmd(f'tellraw @a {{text:{s(text)},color:"{color}",bold:true}}')


def gain(pet, xp):
    """XP in; sizes, labels and the sidebar are updated in flush() (batched, likes come in floods)."""
    pet["xp"] = pet.get("xp", 0) + xp
    _round["grown"][pet["uid"]] = _round["grown"].get(pet["uid"], 0) + xp
    _round.setdefault("pending", {})[pet["uid"]] = _round.get("pending", {}).get(pet["uid"], 0) + xp
    _dirty.add(pet["uid"])


def handle(kind, p, kw):
    uid, now = p["id"], time.time()
    pet = pets.get(uid)
    text = (kw.get("text") or "").lower()
    asked = next((KINDS[w] for w in re.findall(r"[a-zçğıöşü]+", text) if w in KINDS), None)
    if pet is None:
        if kind == "like" and not p["follow"]:
            return  # a pet is born on a comment, follow or gift; likes alone don't spawn one
        ent = asked[0] if asked else ("wolf" if p["follow"] else "chicken")
        pet = pets[uid] = {"uid": uid, "n": max([x["n"] for x in pets.values()] + [0]) + 1, "name": p["name"], "kind": ent,
                           "size": size_of(1), "xp": 0, "lv": 1, "awake": False, "last": now, "born": now, "coins": 0, "avatar": p["avatar"]}
        if spawn(pet, p["avatar"], p["follow"]):
            announce(f"{p['name']} çiftliğe katıldı! ({NAMES.get(ent, ent)} doğdu)", "green")
        return
    pet["last"] = now
    pet["name"] = p["name"]
    if p["avatar"]:
        pet["avatar"] = p["avatar"]
    if not pet.get("awake"):
        spawn(pet, p["avatar"], p["follow"])
        announce(f"{p['name']} geri geldi, {NAMES.get(pet['kind'], 'peti')} ahırdan çıktı!", "aqua")
    elif not pet.get("avatar_done") and p["avatar"]:
        draw(pet, p["avatar"], p["follow"])
    if asked and asked[0] != pet["kind"] and kind == "comment":
        pet["kind"] = asked[0]  # "kedi" -> the pet becomes a cat, same size
        spawn(pet, p["avatar"], p["follow"])
        return
    if kind == "comment":
        if now - pet.get("last_c", 0) >= 3:  # spam doesn't count faster than one every 3 s
            pet["last_c"] = now
            gain(pet, XP["comment"])
    elif kind == "like":
        gain(pet, XP["like"] * max(1, int(kw.get("count", 1) or 1)))
    elif kind == "share":
        gain(pet, XP["share"])
    elif kind == "bonus":  # from the bridge game: this viewer knocked the streamer off
        gain(pet, int(kw.get("xp", 0)))
    elif kind == "follow":
        if pet["kind"] == "chicken":  # followed: the chicken becomes a dog
            pet["kind"] = "wolf"
            spawn(pet, p["avatar"], True)
            announce(f"{p['name']} takip etti, tavuğu köpek oldu!", "gold")
        gain(pet, XP["follow"])
    elif kind == "gift":
        coins = int(kw.get("coins", 1) or 1)
        pet["coins"] = pet.get("coins", 0) + coins
        mc.cmd(f"effect give {sel(pet)} minecraft:glowing 90 0 true")
        mc.cmd(f"execute at {sel(pet)} run particle minecraft:totem_of_undying ~ ~1 ~ 0.5 1 0.5 0.3 60 force @a")
        gain(pet, XP["coin"] * coins)
        announce(f"{p['name']} hediye attı: +{XP['coin'] * coins} XP!", "light_purple")


def flush():
    """Apply XP: new level -> new size, label and effects; DEV moves to the stage; round XP to the sidebar."""
    pend = _round.pop("pending", {})
    for uid, xp in pend.items():
        pet = pets.get(uid)
        if pet:
            h = f"p{pet['n']}"
            mc.cmd(f"scoreboard players add {h} evtur {xp}")
            if not pet.get("sb_named"):
                mc.cmd(f'scoreboard players display name {h} evtur {{text:{s(pet["name"][:16])},color:"white"}}')
                pet["sb_named"] = True
    for uid in list(_dirty):
        _dirty.discard(uid)
        pet = pets.get(uid)
        if not pet or not pet.get("awake"):
            continue
        lv, old = level(pet.get("xp", 0)), pet.get("lv", 1)
        if lv == old and pet.get("size") == size_of(lv) and (lv < GIANT_LV or pet.get("giant")):
            continue
        pet["lv"], pet["size"] = lv, size_of(lv)
        mc.cmd(f"attribute {sel(pet)} minecraft:scale base set {pet['size']:.2f}")
        layout(pet)
        mc.cmd(f"data modify entity @e[tag=evn_{pet['n']},limit=1] text set value {name_part(pet)}")
        if lv > old:
            mc.cmd(f"execute at {sel(pet)} run particle minecraft:happy_villager ~ ~1 ~ 0.6 0.8 0.6 0 25 force @a")
            mc.cmd(f'title @a actionbar {{text:{s(pet["name"] + " Lv " + str(lv) + "!")},color:"yellow",bold:true}}')
            st_new, st_old = stage(lv)[0], stage(old)[0]
            if st_new != st_old:
                color = stage(lv)[1]
                mc.cmd(f'title @a subtitle {{text:{s(pet["name"] + " · " + NAMES.get(pet["kind"], "peti"))},color:"white"}}')
                mc.cmd(f'title @a title {{text:{s(st_new + "!")},color:"{color}",bold:true}}')
                mc.cmd(f"execute at {sel(pet)} run playsound minecraft:ui.toast.challenge_complete master @a ~ ~ ~ 4 1")
                announce(f"{pet['name']}'in {NAMES.get(pet['kind'], 'peti')} {st_new} oldu! (Lv {lv})", color)
        if lv >= LEGEND_LV:
            mc.cmd(f"effect give {sel(pet)} minecraft:glowing infinite 0 true")
        if lv >= GIANT_LV and not pet.get("giant"):
            pet["giant"] = True
            x1, z1, x2, z2 = STAGE
            mc.cmd(f"tp {sel(pet)} {random.randint(x1, x2)} {STAGE_Y} {random.randint(z1, z2)}")
            announce(f"{pet['name']}'in {NAMES.get(pet['kind'], 'peti')} DEV oldu, Devler Sahnesi'ne taşındı!", "gold")


def housekeeping():
    now = time.time()
    awake = sorted([p for p in pets.values() if p.get("awake")], key=lambda p: p["last"])
    for pet in awake[:max(0, len(awake) - MAX_AWAKE)]:
        if now - pet["last"] > SLEEP_AFTER:
            mc.cmd(f"kill @e[tag=eva_{pet['n']}]")
            mc.cmd(f"kill @e[tag=evn_{pet['n']}]")
            mc.cmd(f"kill @e[tag=evp_{pet['n']}]")
            pet["awake"] = False
    if now - _round["start"] >= ROUND_S:
        grown = _round["grown"]
        _round["start"], _round["grown"] = now, {}
        mc.cmd("scoreboard players reset * evtur")
        for p in pets.values():
            p.pop("sb_named", None)
        if grown:
            uid = max(grown, key=lambda u: grown[u])
            pet = pets.get(uid)
            if pet:
                announce(f"Turun kazananı: {pet['name']} (+{grown[uid]} XP)! Profiline bakıyoruz!", "gold")
                mc.cmd(f'title @a title {{text:"TUR BİTTİ",color:"gold",bold:true}}')
                mc.cmd(f'title @a subtitle {{text:{s("Kazanan: " + pet["name"])},color:"white"}}')
                mc.cmd(f"effect give {sel(pet)} minecraft:glowing 60 0 true")
                if win[0]:
                    win[0](uid)
    save()


def check_world():
    """After a restart: pets that should be on the farm but aren't (new map, world reset) are spawned again."""
    mc.cmd('scoreboard objectives add evtur dummy {text:"TUR XP · 5 dk",color:"gold",bold:true}')
    mc.cmd("scoreboard objectives setdisplay sidebar evtur")
    for pet in pets.values():  # pets from before the XP system: size comes from level now
        pet.setdefault("xp", 0)
        pet.pop("sb_named", None)
        pet["lv"] = level(pet["xp"])
        pet["size"] = size_of(pet["lv"])
    for pet in pets.values():
        if pet.get("awake") and "passed" not in mc.cmd(f"execute if entity @e[tag=evp_{pet['n']}]"):
            pet["giant"] = False  # a new map: everyone starts in the meadow, giants move to the stage again on the next growth
            spawn(pet, pet.get("avatar", ""), True)
            if pet.get("lv", 1) >= GIANT_LV:
                _dirty.add(pet["uid"])
    save()


def worker():
    load()
    last_flush = last_house = 0
    checked = False
    while True:
        try:
            item = q.get(timeout=1)
        except queue.Empty:
            item = None
        try:
            if not checked:
                check_world()
                checked = True
            if item:
                handle(*item)
            now = time.time()
            if now - last_flush >= 2:
                last_flush = now
                flush()
            if now - last_house >= 30:
                last_house = now
                housekeeping()
        except ConnectionRefusedError:
            time.sleep(5)  # the Minecraft server isn't running: try again later
        except Exception as e:
            log("pet hata:", type(e).__name__, str(e)[:100])
            time.sleep(1)


def start(logger=print, on_win=None):
    global log
    log = logger
    win[0] = on_win
    on[0] = True
    threading.Thread(target=worker, daemon=True).start()
