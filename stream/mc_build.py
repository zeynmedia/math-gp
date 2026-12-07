"""Builds the Evora pet farm in the flat world (run once; safe to run again). python stream/mc_build.py

Layout (ground is y=-61, so everything stands at y=-60):
  spawn (0,-60,-47) between the barn (north, z -70..-56) and the farm gate
  farm x -40..40, z -40..40, split by two 3-wide paths into four pens:
    NW dogs & foxes | NE cats, rabbits, frogs | SW chickens, pigs, cows, sheep, horses | SE pandas, bears, llamas
  giants' stage x 50..80, z -15..15 (pets that grew huge are moved here)
Fences have invisible barriers on top: grown pets step higher and would walk over a bare fence.
"""
import json, random, sys
from mc import cmd

Y = -60   # standing level
G = -61   # ground level
out = []


def run(c):
    r = cmd(c)
    if any(w in r for w in ("Unknown", "Incorrect", "Invalid", "Expected", "error", "Error")):
        print("!!", c[:90], "->", r[:160].replace("\n", " "))
    out.append(r)
    return r


def label(x, y, z, text, color="gold", scale=3.0):
    run(f"kill @e[type=text_display,tag=evlabel,x={x},y={y},z={z},distance=..1]")
    run(f'summon minecraft:text_display {x} {y} {z} {{Tags:["evlabel"],billboard:"center",background:1073741824,'
        f'text:{{text:{json.dumps(text, ensure_ascii=False)},color:"{color}",bold:true}},'
        f'transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],translation:[0f,0f,0f],scale:[{scale}f,{scale}f,{scale}f]}}}}')


def fence_line(x1, z1, x2, z2, fence="oak_fence"):
    run(f"fill {x1} {Y} {z1} {x2} {Y} {z2} {fence}")
    run(f"fill {x1} {Y+1} {z1} {x2} {Y+4} {z2} barrier")


def main():
    # world rules: always noon, no weather, no wild mobs, no drops, nobody wrecks the farm
    for r in ("advance_time false", "advance_weather false", "spawn_mobs false", "mob_drops false", "mob_griefing false",
              "spawn_wandering_traders false", "spawn_patrols false", "show_death_messages false"):
        run("gamerule " + r)
    run("time set noon")
    run("weather clear")
    run("difficulty peaceful")
    run("forceload remove all")
    run("forceload add -48 -80 88 48")

    # clean slate on the build area (keeps the ground)
    for x in range(-48, 89, 32):
        run(f"fill {x} {Y} -80 {min(x+31, 88)} {Y+6} 48 air")
    run(f"fill -48 {G} -80 88 {G} 48 grass_block")

    # outer fence of the farm
    fence_line(-40, -40, 40, -40)
    fence_line(-40, 40, 40, 40)
    fence_line(-40, -40, -40, 40)
    fence_line(40, -40, 40, 40)
    # the two paths through the middle, fenced on both sides
    run(f"fill -40 {G} -1 40 {G} 1 dirt_path")
    run(f"fill -1 {G} -40 1 {G} 40 dirt_path")
    for a, b in ((-39, -2), (2, 39)):
        fence_line(a, -2, b, -2)
        fence_line(a, 2, b, 2)
        fence_line(-2, a, -2, b)
        fence_line(2, a, 2, b)
    # openings: farm gate north (to spawn) and east (to the stage)
    run(f"fill -1 {Y} -40 1 {Y+4} -40 air")
    run(f"fill 40 {Y} -1 40 {Y+4} 1 air")
    run(f"fill -1 {G} -56 1 {G} -41 dirt_path")
    run(f"fill 41 {G} -1 49 {G} 1 dirt_path")
    # the crossing in the middle: a stone circle with a lantern post
    run(f"fill -1 {G} -1 1 {G} 1 stone_bricks")
    run(f"setblock 0 {Y} 0 stone_brick_wall")
    run(f"setblock 0 {Y+1} 0 stone_brick_wall")
    run(f"setblock 0 {Y+2} 0 lantern")

    # lanterns on the outer fence every 8 blocks (replacing the barrier right above the post)
    for i in range(-40, 41, 8):
        for x, z in ((i, -40), (i, 40), (-40, i), (40, i)):
            if not (abs(x) <= 1 and z == -40) and not (x == 40 and abs(z) <= 1):
                run(f"setblock {x} {Y+1} {z} lantern")

    # each pen: a pond, a couple of trees, flowers
    rnd = random.Random(7)
    pens = {"nw": (-39, -39, -3, -3), "ne": (3, -39, 39, -3), "sw": (-39, 3, -3, 39), "se": (3, 3, 39, 39)}
    for name, (x1, z1, x2, z2) in pens.items():
        cx, cz = (x1 + x2) // 2, (z1 + z2) // 2
        run(f"fill {cx+6} {G} {cz+6} {cx+10} {G} {cz+9} water")
        run(f"fill {cx+5} {G} {cz+5} {cx+11} {G} {cz+5} mud_bricks")
        for _ in range(2):
            run(f"setblock {cx+rnd.randint(6,10)} {Y} {cz+rnd.randint(6,9)} lily_pad")
        for tx, tz in ((x1 + 4, z1 + 4), (x2 - 4, z1 + 5), (x1 + 5, z2 - 4)):
            run(f"place feature minecraft:{rnd.choice(['oak', 'birch', 'fancy_oak'])} {tx} {Y} {tz}")
        flowers = ["poppy", "dandelion", "cornflower", "oxeye_daisy", "azure_bluet", "allium", "red_tulip", "pink_tulip", "lily_of_the_valley"]
        for _ in range(45):
            x, z = rnd.randint(x1 + 1, x2 - 1), rnd.randint(z1 + 1, z2 - 1)
            if not (cx + 4 <= x <= cx + 12 and cz + 4 <= z <= cz + 10):
                run(f"setblock {x} {Y} {z} {rnd.choice(flowers)} keep")
        for _ in range(40):
            run(f"setblock {rnd.randint(x1+1, x2-1)} {Y} {rnd.randint(z1+1, z2-1)} short_grass keep")

    # giants' stage
    run(f"fill 50 {G} -15 80 {G} 15 smooth_quartz")
    run(f"fill 51 {G} -14 79 {G} 14 white_concrete")
    run(f"fill 60 {G} -5 70 {G} 5 gold_block")
    for x1, z1, x2, z2 in ((50, -15, 80, -15), (50, 15, 80, 15), (80, -15, 80, 15), (50, -15, 50, -2), (50, 2, 50, 15)):
        run(f"fill {x1} {Y} {z1} {x2} {Y+1} {z2} glass")
        run(f"fill {x1} {Y+2} {z1} {x2} {Y+8} {z2} barrier")
    run(f"fill 50 {Y} -1 50 {Y+8} 1 barrier")  # the stage's gate stays shut for the giants
    for x, z in ((50, -15), (80, -15), (50, 15), (80, 15)):
        run(f"fill {x} {Y} {z} {x} {Y+3} {z} gold_block")
        run(f"setblock {x} {Y+4} {z} sea_lantern")

    # barn (just for looks: pets "sleeping in the barn" are put away to keep the game smooth)
    run(f"fill -10 {Y} -70 10 {Y+5} -57 stripped_spruce_log hollow")
    run(f"fill -9 {Y} -69 9 {Y+4} -58 red_terracotta hollow")
    run(f"fill -8 {Y} -68 8 {Y+3} -59 air")
    run(f"fill -9 {G} -69 9 {G} -58 spruce_planks")
    for i in range(0, 6):
        run(f"fill {-11+i} {Y+6+i} -71 {11-i} {Y+6+i} -56 dark_oak_planks")
    run(f"fill -2 {Y} -57 2 {Y+3} -57 air")
    for x in (-3, 3):
        run(f"setblock {x} {Y+2} -56 lantern")
    for x in range(-7, 8, 3):
        run(f"setblock {x} {Y} -67 hay_block")
        run(f"setblock {x} {Y+1} -67 hay_block")

    # spawn
    run(f"fill -2 {G} -50 2 {G} -44 polished_andesite")
    run(f"setworldspawn 0 {Y} -47")

    # signs
    label(0, Y + 9, -40, "EVORA ÇİFTLİĞİ", "gold", 4.0)
    label(-21, Y + 7, -21, "KÖPEK BAHÇESİ", "aqua")
    label(21, Y + 7, -21, "KEDİ & TAVŞAN", "light_purple")
    label(-21, Y + 7, 21, "ÇİFTLİK", "yellow")
    label(21, Y + 7, 21, "VAHŞİ KÖŞE", "green")
    label(65, Y + 11, 0, "DEVLER SAHNESİ", "gold", 4.0)
    label(0, Y + 9, -63, "AHIR", "red", 3.0)
    label(0, Y + 7.5, -63, "uyuyan petler burada", "white", 1.6)

    bad = sum(1 for r in out if any(w in r for w in ("Unknown", "Incorrect", "Invalid", "Expected")))
    print(f"{len(out)} komut, {bad} hata")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
