"""Edits the downloaded "The Farm" world (minecraft/ciftlik) for the pet stream. Safe to run again.
python stream/mc_build_farm.py

Found with mc_topview.py: windmill ~(322,-49), farmhouse ~(282,-99), bridge ~(227,-36), lake south (water y=62).
Pet meadow x 312..356, z -32..4 (flattened to grass at y=70), split by paths into four pens.
Giants' stage: a quartz platform floating on the lake, x 298..324, z 18..38.
"""
import json, random, sys
from mc import cmd

G, Y = 70, 71           # ground, standing level in the meadow
X1, Z1, X2, Z2 = 312, -32, 356, 4
MX, MZ = 334, -14       # where the paths cross
SG = 63                 # stage floor (on the lake)
out = []


def run(c):
    r = cmd(c)
    if any(w in r for w in ("Unknown", "Incorrect", "Invalid", "Expected", "not loaded", "Too many")):
        print("!!", c[:90], "->", r[:160].replace("\n", " "))
    out.append(r)
    return r


def label(x, y, z, text, color="gold", scale=3.0):
    run(f"kill @e[type=text_display,tag=evlabel,x={x},y={y},z={z},distance=..1]")
    run(f'summon minecraft:text_display {x} {y} {z} {{Tags:["evlabel"],billboard:"center",background:1073741824,'
        f'text:{{text:{json.dumps(text, ensure_ascii=False)},color:"{color}",bold:true}},'
        f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[{scale}f,{scale}f,{scale}f]}}}}')


def fence(x1, z1, x2, z2, kind="spruce_fence"):
    run(f"fill {x1} {Y} {z1} {x2} {Y} {z2} {kind}")
    run(f"fill {x1} {Y+1} {z1} {x2} {Y+4} {z2} barrier")


def main():
    for r in ("advance_time false", "advance_weather false", "spawn_mobs false", "mob_drops false", "mob_griefing false",
              "spawn_wandering_traders false", "spawn_patrols false", "show_death_messages false", "fire_spread_radius_around_player 0"):
        run("gamerule " + r)
    run("time set noon"); run("weather clear"); run("difficulty peaceful")
    run("forceload remove all")
    run(f"forceload add {X1-8} {Z1-24} {X2+8} {Z2+40}")

    # flatten the meadow: clear trees/grass above, fill dips, grass on top
    run(f"fill {X1} {Y} {Z1} {X2} {Y+15} {Z2} air")
    run(f"fill {X1} {G-4} {Z1} {X2} {G-1} {Z2} dirt replace air")
    run(f"fill {X1} {G} {Z1} {X2} {G} {Z2} grass_block")

    # fences: outer ring and the two paths
    fence(X1, Z1, X2, Z1); fence(X1, Z2, X2, Z2); fence(X1, Z1, X1, Z2); fence(X2, Z1, X2, Z2)
    run(f"fill {X1} {G} {MZ-1} {X2} {G} {MZ+1} dirt_path")
    run(f"fill {MX-1} {G} {Z1} {MX+1} {G} {Z2} dirt_path")
    for a, b in ((X1 + 1, MX - 2), (MX + 2, X2 - 1)):
        fence(a, MZ - 2, b, MZ - 2); fence(a, MZ + 2, b, MZ + 2)
    for a, b in ((Z1 + 1, MZ - 2), (MZ + 2, Z2 - 1)):
        fence(MX - 2, a, MX - 2, b); fence(MX + 2, a, MX + 2, b)
    for x, z in ((MX, Z1), (MX, Z2), (X1, MZ), (X2, MZ)):   # gates open on the paths
        run(f"fill {x-1 if z in (Z1, Z2) else x} {Y} {z-1 if x in (X1, X2) else z} {x+1 if z in (Z1, Z2) else x} {Y+4} {z+1 if x in (X1, X2) else z} air")
    run(f"fill {MX-1} {G} {MZ-1} {MX+1} {G} {MZ+1} mossy_cobblestone")
    run(f"setblock {MX} {Y} {MZ} mossy_cobblestone_wall"); run(f"setblock {MX} {Y+1} {MZ} mossy_cobblestone_wall"); run(f"setblock {MX} {Y+2} {MZ} lantern")
    for i in range(X1, X2 + 1, 6):
        for z in (Z1, Z2):
            if abs(i - MX) > 1: run(f"setblock {i} {Y+1} {z} lantern")
    for i in range(Z1, Z2 + 1, 6):
        for x in (X1, X2):
            if abs(i - MZ) > 1: run(f"setblock {x} {Y+1} {i} lantern")

    # pens: a pond, a tree, hay, flowers
    rnd = random.Random(11)
    pens = {"nw": (X1 + 1, Z1 + 1, MX - 3, MZ - 3), "ne": (MX + 3, Z1 + 1, X2 - 1, MZ - 3),
            "sw": (X1 + 1, MZ + 3, MX - 3, Z2 - 1), "se": (MX + 3, MZ + 3, X2 - 1, Z2 - 1)}
    for (a, b, c, d) in pens.values():
        cx, cz = (a + c) // 2, (b + d) // 2
        run(f"fill {cx+2} {G} {cz+1} {cx+5} {G} {cz+3} water")
        run(f"setblock {cx+3} {Y} {cz+2} lily_pad")
        run(f"place feature minecraft:{rnd.choice(['oak', 'birch'])} {a+2} {Y} {b+2}")
        run(f"setblock {c-1} {Y} {d-1} hay_block"); run(f"setblock {c-2} {Y} {d-1} hay_block"); run(f"setblock {c-1} {Y+1} {d-1} hay_block")
        for _ in range(25):
            x, z = rnd.randint(a, c), rnd.randint(b, d)
            if not (cx + 1 <= x <= cx + 6 and cz <= z <= cz + 4):
                run(f"setblock {x} {Y} {z} {rnd.choice(['poppy','dandelion','cornflower','oxeye_daisy','azure_bluet','short_grass','short_grass'])} keep")

    # giants' stage floating on the lake, with a boardwalk from the meadow
    run(f"fill 298 {SG} 18 324 {SG} 38 smooth_quartz")
    run(f"fill 299 {SG} 19 323 {SG} 37 white_concrete")
    run(f"fill 306 {SG} 23 316 {SG} 33 gold_block")
    for x1, z1, x2, z2 in ((298, 18, 309, 18), (313, 18, 324, 18), (298, 38, 324, 38), (298, 18, 298, 38), (324, 18, 324, 38)):
        run(f"fill {x1} {SG+1} {z1} {x2} {SG+1} {z2} glass")
        run(f"fill {x1} {SG+2} {z1} {x2} {SG+9} {z2} barrier")
    run(f"fill 310 {SG+1} 18 312 {SG+9} 18 barrier")
    for x, z in ((298, 18), (324, 18), (298, 38), (324, 38)):
        run(f"fill {x} {SG+1} {z} {x} {SG+4} {z} gold_block"); run(f"setblock {x} {SG+5} {z} sea_lantern")
    run(f"fill 310 {SG} 5 312 {SG} 17 spruce_planks keep")   # boardwalk (only where there's water/air)
    run(f"fill 310 {SG+1} 5 312 {SG+6} 17 air")
    run(f"fill 310 {SG+1} {Z2+1} 312 {G} 4 air")

    # spawn on the path north of the meadow, by the windmill
    run(f"fill {MX-2} {G} {Z1-8} {MX+2} {G} {Z1-2} polished_andesite")
    run(f"fill {MX-2} {Y} {Z1-8} {MX+2} {Y+3} {Z1-2} air")
    run(f"setworldspawn {MX} {Y} {Z1-5} 0")

    label(MX, Y + 9, Z1, "EVORA ÇİFTLİĞİ", "gold", 4.0)
    label((X1 + MX) // 2, Y + 7, (Z1 + MZ) // 2, "KÖPEK BAHÇESİ", "aqua")
    label((MX + X2) // 2, Y + 7, (Z1 + MZ) // 2, "KEDİ & TAVŞAN", "light_purple")
    label((X1 + MX) // 2, Y + 7, (MZ + Z2) // 2, "ÇİFTLİK", "yellow")
    label((MX + X2) // 2, Y + 7, (MZ + Z2) // 2, "VAHŞİ KÖŞE", "green")
    label(311, SG + 12, 28, "DEVLER SAHNESİ", "gold", 4.0)
    label(282, 82, -99, "AHIR", "red", 3.0)
    label(282, 80.5, -99, "uyuyan petler burada", "white", 1.6)

    bad = sum(1 for r in out if any(w in r for w in ("Unknown", "Incorrect", "Invalid", "Expected", "not loaded", "Too many")))
    print(f"{len(out)} komut, {bad} hata")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
