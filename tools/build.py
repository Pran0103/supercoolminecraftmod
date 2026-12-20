"""Builds the Fighter Jets data pack from models/*.json.

Output: build/FighterJets/ (data pack folder) and dist/FighterJets.zip
Engine design (all vanilla, no mods, no resource pack):
  * root  = invisible item_display the pilot rides; carries all state in scoreboards.
  * parts = block_display passengers of the root. Each part's display transformation is a
            precomputed 4x4 matrix (part box + roll about the fuselage centerline).
            Yaw/pitch come from the entity Rotation, copied from the root every tick.
  * seat  = interaction passenger; right-click it to board.
  * barrel roll / banking = switching between 36 precomputed roll frames (10 deg each),
            smoothed client-side with display interpolation.
"""
import json, os, glob, shutil, sys, math, zipfile
sys.path.insert(0, os.path.dirname(__file__))
import jetlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GROUPS = [  # (type, first trigger value, ids)
    ("jet", 11, ["f15", "f35", "mig29", "su57", "j20", "j35", "f2", "gcap"]),
    ("car", 21, ["furia", "vento", "kestrel", "autobahn", "volt", "thunder", "rally", "dune"]),
    ("tank", 31, ["bastion", "taiga", "warhorse", "viper"]),
]
ORDER = [i for _, _, ids in GROUPS for i in ids]
TRIG = "vehicle"
HP = {"jet": 80, "car": 60, "tank": 300}
ROLL_STEPS = 36
NS = "jets"

# ---- pack.mcmeta values (see factcheck.md) ----
BASE_FORMAT = 48          # 1.21 / 1.21.1
KB_MIN_FORMAT = 57        # 1.21.2+: player "input" predicate exists
MAX_FORMAT = 99

def fnum(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    if s in ("-0", ""):
        s = "0"
    return s + "f"

def mat_snbt(M):
    return "[" + ",".join(fnum(M[r, c]) for r in range(4) for c in range(4)) + "]"

class Pack:
    def __init__(self, base):
        self.base = base
        self.files = {}

    def add(self, rel, text):
        if rel in self.files:
            raise RuntimeError("duplicate file " + rel)
        self.files[rel] = text

    def fn(self, name, lines, overlay=None):
        prefix = f"{overlay}/" if overlay else ""
        body = "\n".join(l for l in (x.strip() for x in lines) if l) + "\n"
        self.add(f"{prefix}data/{NS}/function/{name}.mcfunction", body)

    def json(self, rel, obj):
        self.add(rel, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")

    def write(self):
        if os.path.exists(self.base):
            shutil.rmtree(self.base)
        for rel, text in self.files.items():
            p = os.path.join(self.base, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)

def load_models():
    models = []
    for mid in ORDER:
        path = os.path.join(ROOT, "models", f"{mid}.json")
        if not os.path.exists(path):
            if os.environ.get("ALLOW_MISSING"):
                print("  (skipping missing model", mid, ")")
                continue
            raise SystemExit(f"missing model {path}")
        m = jetlib.load(path)
        errs = jetlib.validate(m)
        if errs:
            raise SystemExit(f"{mid}: {errs}")
        if m["id"] != mid:
            raise SystemExit(f"{path}: id {m['id']} != {mid}")
        models.append(m)
    return models

def trig_value(mid):
    for _, base, ids in GROUPS:
        if mid in ids:
            return base + ids.index(mid)

def model_consts(m):
    if jetlib.vtype(m) != "jet":
        return ground_consts(m)
    lo, hi = jetlib.model_bounds(m, 0)
    st = m["stats"]
    nose = hi[2] + 0.3                      # blocks ahead of the root
    clear = -lo[1]                          # blocks from root down to the lowest point
    halfspan = max(abs(lo[0]), abs(hi[0]))
    return {
        "max": int(st["max_kmh"]), "cru": int(st["cruise_kmh"]), "acc": int(st["accel"]),
        "trn": int(st["turn"]), "rlt": int(st["roll_ticks"]), "stl": int(st["stall_kmh"]),
        "tko": int(st["takeoff_kmh"]),
        "nose": int(round(nose * 1000)), "clear": int(round(clear * 1000)),
        "wing": int(round(max(halfspan - 0.3, 0.5) * 1000)),
        "len": float(hi[2] - lo[2]), "span": float(2 * halfspan),
    }

def ground_consts(m):
    lo, hi = jetlib.model_bounds(m, 0)
    st = m["stats"]
    halfw = max(abs(lo[0]), abs(hi[0]))
    c = {
        "max": int(st["max_kmh"]), "rev": int(st["reverse_kmh"]), "acc": int(st["accel"]),
        "trn": int(st["turn"]), "brk": int(st["brake"]),
        "front": int(round(hi[2] * 1000)), "rear": int(round(-lo[2] * 1000)),
        "clear": int(round(-lo[1] * 1000)), "hw": int(round(max(halfw - 0.15, 0.3) * 1000)),
        "len": float(hi[2] - lo[2]), "span": float(2 * halfw),
    }
    if jetlib.vtype(m) == "tank":
        c["ttn"] = int(st["turret_turn"])
        c["rld"] = int(st["reload_ticks"])
    return c

def gen(models):
    P = Pack(os.path.join(ROOT, "build", "VanillaVehicles"))
    S = "jets.tmp"   # temp objective (fake players #...)

    # ---------------- pack.mcmeta ----------------
    P.json("pack.mcmeta", {
        "pack": {
            "description": "Vanilla Vehicles: jets, cars and tanks. No mods needed.",
            "pack_format": BASE_FORMAT,
            "supported_formats": [BASE_FORMAT, MAX_FORMAT],
            "min_format": BASE_FORMAT,
            "max_format": MAX_FORMAT,
        },
        "overlays": {"entries": [
            {"formats": [KB_MIN_FORMAT, MAX_FORMAT], "min_format": KB_MIN_FORMAT,
             "max_format": MAX_FORMAT, "directory": "kb"}
        ]},
    })

    # ---------------- tags ----------------
    P.json("data/minecraft/tags/function/load.json", {"values": [f"{NS}:load"]})
    P.json("data/minecraft/tags/function/tick.json", {"values": [f"{NS}:tick"]})
    P.json(f"data/{NS}/tags/block/passable.json", {"values": [
        {"id": t, "required": False} for t in
        ["#minecraft:air", "#minecraft:small_flowers", "#minecraft:saplings", "#minecraft:crops",
         "#minecraft:signs", "#minecraft:banners", "#minecraft:buttons", "#minecraft:pressure_plates",
         "#minecraft:rails", "#minecraft:wool_carpets",
         "minecraft:short_grass", "minecraft:tall_grass", "minecraft:fern", "minecraft:large_fern",
         "minecraft:dead_bush", "minecraft:bush", "minecraft:short_dry_grass", "minecraft:tall_dry_grass",
         "minecraft:leaf_litter", "minecraft:snow", "minecraft:vine", "minecraft:glow_lichen",
         "minecraft:fire", "minecraft:soul_fire", "minecraft:light", "minecraft:structure_void",
         "minecraft:sweet_berry_bush", "minecraft:sugar_cane", "minecraft:redstone_wire", "minecraft:lever",
         "minecraft:tripwire", "minecraft:torch", "minecraft:wall_torch", "minecraft:soul_torch",
         "minecraft:soul_wall_torch", "minecraft:redstone_torch", "minecraft:redstone_wall_torch",
         "minecraft:lantern", "minecraft:soul_lantern", "minecraft:cobweb", "minecraft:pink_petals",
         "minecraft:sunflower", "minecraft:lilac", "minecraft:rose_bush", "minecraft:peony", "minecraft:pitcher_plant",
         "minecraft:brown_mushroom", "minecraft:red_mushroom", "minecraft:moss_carpet", "minecraft:pale_moss_carpet",
         "minecraft:lily_pad", "minecraft:wildflowers", "minecraft:firefly_bush", "minecraft:hanging_roots",
         "minecraft:nether_sprouts", "minecraft:crimson_roots", "minecraft:warped_roots", "minecraft:small_dripleaf",
         "minecraft:cave_vines", "minecraft:cave_vines_plant", "minecraft:twisting_vines", "minecraft:twisting_vines_plant",
         "minecraft:weeping_vines", "minecraft:weeping_vines_plant", "minecraft:sculk_vein", "minecraft:pale_hanging_moss",
         "minecraft:spore_blossom", "minecraft:big_dripleaf_stem", "minecraft:pointed_dripstone", "minecraft:scaffolding",
         "minecraft:white_carpet"]]})

    # ---------------- boarding advancement ----------------
    P.json(f"data/{NS}/advancement/board.json", {
        "criteria": {"board": {
            "trigger": "minecraft:player_interacted_with_entity",
            "conditions": {"entity": [{
                "condition": "minecraft:entity_properties", "entity": "this",
                "predicate": {"type": "minecraft:interaction", "nbt": "{Tags:[\"jets.seat\"]}"}}]}}},
        "rewards": {"function": f"{NS}:board/try"},
    })

    P.json(f"data/{NS}/advancement/fire.json", {
        "criteria": {"fire": {
            "trigger": "minecraft:player_hurt_entity",
            "conditions": {"entity": [{
                "condition": "minecraft:entity_properties", "entity": "this",
                "predicate": {"type": "minecraft:interaction", "nbt": "{Tags:[\"jets.seat\"]}"}}]}}},
        "rewards": {"function": f"{NS}:fire/try"},
    })
    P.json(f"data/{NS}/tags/entity_type/ignore.json", {"values": [
        {"id": t, "required": False} for t in
        ["minecraft:item_display", "minecraft:block_display", "minecraft:text_display", "minecraft:interaction",
         "minecraft:marker", "minecraft:item", "minecraft:experience_orb", "minecraft:arrow",
         "minecraft:spectral_arrow", "minecraft:trident", "minecraft:area_effect_cloud", "minecraft:armor_stand",
         "minecraft:painting", "minecraft:item_frame", "minecraft:glow_item_frame", "minecraft:falling_block",
         "minecraft:tnt", "minecraft:lightning_bolt", "minecraft:fishing_bobber", "minecraft:leash_knot",
         "minecraft:snowball", "minecraft:egg", "minecraft:ender_pearl", "minecraft:potion",
         "minecraft:splash_potion", "minecraft:lingering_potion", "minecraft:wind_charge", "minecraft:breeze_wind_charge",
         "minecraft:firework_rocket", "minecraft:experience_bottle", "minecraft:small_fireball", "minecraft:fireball",
         "minecraft:dragon_fireball", "minecraft:wither_skull", "minecraft:shulker_bullet", "minecraft:llama_spit",
         "minecraft:eye_of_ender", "minecraft:evoker_fangs"]]})
    P.json(f"data/{NS}/tags/block/ground_passable.json", {"values": [
        f"#{NS}:passable", {"id": "minecraft:water", "required": False}, {"id": "minecraft:bubble_column", "required": False},
        {"id": "minecraft:seagrass", "required": False}, {"id": "minecraft:tall_seagrass", "required": False},
        {"id": "minecraft:kelp", "required": False}, {"id": "minecraft:kelp_plant", "required": False}]})

    objectives = ["jets.spd", "jets.thr", "jets.yaw", "jets.pit", "jets.bank", "jets.brl", "jets.brd",
                  "jets.rstep", "jets.gnd", "jets.sink", "jets.ab", "jets.mdl", "jets.own", "jets.id",
                  "jets.max", "jets.cru", "jets.acc", "jets.trn", "jets.rlt", "jets.stl", "jets.tko",
                  "jets.nose", "jets.clear", "jets.stall", "jets.jid", "jets.wing",
                  "jets.rev", "jets.brk", "jets.front", "jets.rear", "jets.hw", "jets.ttn", "jets.rld",
                  "jets.tyaw", "jets.rl", "jets.hp", "jets.vt", S]

    # ---------------- load / tick ----------------
    P.fn("load", [f"scoreboard objectives add {o} dummy" for o in objectives] + [
        f"scoreboard objectives add {TRIG} trigger",
        f"execute unless score #next jets.id matches 1.. run scoreboard players set #next jets.id 1",
        f"execute unless score #next jets.jid matches 1.. run scoreboard players set #next jets.jid 1",
        f"execute unless data storage {NS}:cfg allow_trigger run data modify storage {NS}:cfg allow_trigger set value 1b",
        f"execute unless data storage {NS}:cfg crash_damage run data modify storage {NS}:cfg crash_damage set value 10",
        f"execute unless data storage {NS}:cfg shell_damage run data modify storage {NS}:cfg shell_damage set value 16",
        # constants used in math
        f"scoreboard players set #2 {S} 2", f"scoreboard players set #10 {S} 10",
        f"scoreboard players set #14 {S} 14", f"scoreboard players set #25 {S} 25",
        f"scoreboard players set #30 {S} 30", f"scoreboard players set #100 {S} 100",
        f"scoreboard players set #3600 {S} 3600", f"scoreboard players set #36 {S} 36",
        f"scoreboard players set #1000 {S} 1000", f"scoreboard players set #4 {S} 4", f"scoreboard players set #-1 {S} -1",
        f"scoreboard players set #3 {S} 3", f"scoreboard players set #20 {S} 20",
        f"scoreboard players set #6 {S} 6", f"scoreboard players set #-6 {S} -6",
    ])

    P.fn("tick", [
        f"execute as @a[tag=jets.pilot] run function {NS}:pilot/check",
        f"execute as @e[type=minecraft:item_display,tag=jets.root,tag=jets.jet] at @s run function {NS}:jet/tick",
        f"execute as @e[type=minecraft:item_display,tag=jets.root,tag=jets.gv] at @s run function {NS}:gv/tick",
        f"execute if data storage {NS}:cfg {{allow_trigger:1b}} run scoreboard players enable @a {TRIG}",
        f"execute as @a[scores={{{TRIG}=1..}}] at @s run function {NS}:trigger",
        f"scoreboard players set @a[scores={{{TRIG}=..-1}}] {TRIG} 0",
    ])

    # ---------------- player id / pilot bookkeeping ----------------
    P.fn("player/ensure_id", [
        "execute if score @s jets.id matches 1.. run return 0",
        "scoreboard players operation @s jets.id = #next jets.id",
        "scoreboard players add #next jets.id 1",
    ])
    P.fn("pilot/check", [
        f"scoreboard players set #r {S} 0",
        f"execute on vehicle if entity @s[tag=jets.root] run scoreboard players set #r {S} 1",
        f"execute if score #r {S} matches 0 run function {NS}:pilot/left",
    ])
    P.fn("pilot/left", [
        "tag @s remove jets.pilot",
        "title @s actionbar \"\"",
        # parachute: slow falling so leaving a jet mid-air is survivable
        "execute unless entity @s[nbt={OnGround:1b}] if block ~ ~-2 ~ #minecraft:air if block ~ ~-4 ~ #minecraft:air run effect give @s minecraft:slow_falling 12 0 true",
    ])

    # ---------------- boarding ----------------
    P.fn("board/try", [
        f"advancement revoke @s only {NS}:board",
        "tag @s add jets.boarding",
        f"execute if entity @s[tag=jets.pilot] as @e[type=minecraft:interaction,tag=jets.seat,distance=..16] if function {NS}:board/match run data remove entity @s interaction",
        "execute if entity @s[tag=jets.pilot] run return run tag @s remove jets.boarding",
        f"execute as @e[type=minecraft:interaction,tag=jets.seat,distance=..16,sort=nearest] if function {NS}:board/match run function {NS}:board/mount",
        "tag @s remove jets.boarding",
    ])
    P.fn("board/match", [
        "execute on target if entity @s[tag=jets.boarding] run return 1",
        "return 0",
    ])
    P.fn("board/mount", [
        "data remove entity @s interaction",
        "execute on vehicle run tag @s add jets.mt",
        f"scoreboard players set #occ {S} 0",
        f"execute as @e[type=minecraft:item_display,tag=jets.mt,limit=1] on passengers if entity @s[type=minecraft:player] run scoreboard players set #occ {S} 1",
        f"execute if score #occ {S} matches 0 as @a[tag=jets.boarding,limit=1] run function {NS}:board/seat",
        f"execute if score #occ {S} matches 1 run tellraw @a[tag=jets.boarding] {{\"text\":\"Someone is already in that vehicle.\",\"color\":\"red\"}}",
        "tag @e[tag=jets.mt] remove jets.mt",
    ])
    P.fn("board/seat", [
        "ride @s mount @e[type=minecraft:item_display,tag=jets.mt,limit=1]",
        f"scoreboard players set #r {S} 0",
        f"execute on vehicle if entity @s[tag=jets.root] run scoreboard players set #r {S} 1",
        f"execute if score #r {S} matches 0 run return run tellraw @s {{\"text\":\"Couldn't board: get off whatever you're riding first.\",\"color\":\"red\"}}",
        "tag @s remove jets.boarding",
        "tag @s add jets.pilot",
        "playsound minecraft:block.iron_trapdoor.close master @s ~ ~ ~ 1 0.6",
        f"scoreboard players set #vt {S} 0",
        f"execute on vehicle run scoreboard players operation #vt {S} = @s jets.vt",
        f"execute if score #vt {S} matches 1 run function {NS}:controls/help_jet",
        f"execute if score #vt {S} matches 2 run function {NS}:controls/help_car",
        f"execute if score #vt {S} matches 3 run function {NS}:controls/help_tank",
    ])

    # ---------------- controls: raw input (base = hotbar slot, overlay kb = keyboard 1.21.2+) ----------------
    P.fn("controls/read", [
        f"scoreboard players set #mode {S} 0",
        f"execute store result score #slot {S} run data get entity @s SelectedItemSlot",
    ])
    for key, var in [("forward", "kf"), ("backward", "kb"), ("left", "kl"), ("right", "kr"), ("jump", "kj")]:
        P.add(f"kb/data/{NS}/predicate/key/{key}.json", json.dumps({
            "condition": "minecraft:entity_properties", "entity": "this",
            "predicate": {"type_specific": {"type": "minecraft:player", "input": {key: True}}}}, indent=2) + "\n")
    P.fn("controls/read", [f"scoreboard players set #mode {S} 1"] + [
        f"execute if predicate {NS}:key/{key} run scoreboard players set #{var} {S} 1"
        for key, var in [("forward", "kf"), ("backward", "kb"), ("left", "kl"), ("right", "kr"), ("jump", "kj")]
    ], overlay="kb")

    def tl(parts):
        return "tellraw @s [" + ",".join(parts) + "]"
    def row(k, v):
        return tl([f'{{"text":" {k}","color":"yellow"}}', f'{{"text":" {v}","color":"gray"}}'])
    def head(t):
        return tl([f'{{"text":"\\n{t}","color":"gold","bold":true}}'])
    eject = row("Shift", "get out (from a jet you get a parachute)")
    P.fn("controls/help_jet", [
        head("✈ Cleared for takeoff!"),
        row("Mouse", "steer (the jet follows where you look)"),
        row("Hotbar 1-5", "throttle 0/25/50/75/100%"), row("Hotbar 6", "afterburner"),
        row("Hotbar 7 / 8", "barrel roll left / right"), row("Hotbar 9", "hold current throttle"), eject,
        tl(['{"text":" Take off: full throttle, then look up once you pass takeoff speed.","color":"gray","italic":true}']),
    ])
    P.fn("controls/help_jet", [
        head("✈ Cleared for takeoff!"),
        row("Mouse", "steer (the jet follows where you look)"), row("W / S", "throttle up / down"),
        row("Space", "afterburner (hold)"), row("A / D", "barrel roll left / right"), eject,
        tl(['{"text":" Take off: hold W to full throttle, then look up once you pass takeoff speed.","color":"gray","italic":true}']),
    ], overlay="kb")
    P.fn("controls/help_car", [
        head("🏁 Ready to drive!"),
        row("Mouse", "steer (the car turns toward where you look)"),
        row("Hotbar 1", "brake / stop"), row("Hotbar 2-4", "drive slow / medium / fast"),
        row("Hotbar 5", "reverse"), row("Hotbar 6-9", "coast"), eject,
    ])
    P.fn("controls/help_car", [
        head("🏁 Ready to drive!"),
        row("W / S", "gas / brake and reverse"), row("A / D", "steer"), row("Space", "handbrake"),
        row("Mouse", "look around freely"), eject,
    ], overlay="kb")
    P.fn("controls/help_tank", [
        head("💥 Tank ready!"),
        row("Mouse", "aim the turret (the hull also turns toward where you look)"),
        row("Left-click", "fire the main gun"),
        row("Hotbar 1", "brake / stop"), row("Hotbar 2-4", "drive slow / medium / fast"),
        row("Hotbar 5", "reverse"), row("Hotbar 6-9", "coast"), eject,
    ])
    P.fn("controls/help_tank", [
        head("💥 Tank ready!"),
        row("W / S", "drive forward / back"), row("A / D", "turn the hull"),
        row("Mouse", "aim the turret"), row("Left-click", "fire the main gun"), row("Space", "brake"), eject,
    ], overlay="kb")

    # ---------------- per-jet tick ----------------
    P.fn("pilot/read", [
        f"scoreboard players set #has {S} 1",
        f"execute store result score #lyaw {S} run data get entity @s Rotation[0] 10",
        f"execute store result score #lpit {S} run data get entity @s Rotation[1] 10",
        f"function {NS}:controls/read",
    ])
    P.fn("vehicle/reset_inputs", [f"scoreboard players set #{v} {S} {d}" for v, d in
        [("dead", 0), ("has", 0), ("dthr", 0), ("setthr", -1), ("kab", 0), ("kf", 0), ("kb", 0), ("kl", 0),
         ("kr", 0), ("kj", 0), ("mode", 0), ("slot", -1)]])
    P.fn("jet/tick", [
        f"function {NS}:vehicle/reset_inputs",
        f"execute on passengers if entity @s[type=minecraft:player] run function {NS}:pilot/read",
        f"execute if score #has {S} matches 1 run function {NS}:jet/manned",
        f"execute if score #has {S} matches 0 run function {NS}:jet/unmanned",
        f"function {NS}:jet/physics",
        f"function {NS}:jet/move",
        f"execute if score #dead {S} matches 1 run return 0",
        f"function {NS}:jet/visual",
    ])
    P.fn("jet/inputs", [
        f"execute if score #mode {S} matches 1 if score #kf {S} matches 1 run scoreboard players set #dthr {S} 2",
        f"execute if score #mode {S} matches 1 if score #kb {S} matches 1 run scoreboard players set #dthr {S} -3",
        f"execute if score #mode {S} matches 1 if score #kj {S} matches 1 run scoreboard players set #kab {S} 1",
        f"execute if score #mode {S} matches 1 if score #kj {S} matches 1 run scoreboard players set #setthr {S} 100",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 0..4 run scoreboard players operation #setthr {S} = #slot {S}",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 0..4 run scoreboard players operation #setthr {S} *= #25 {S}",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 5 run scoreboard players set #setthr {S} 100",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 5 run scoreboard players set #kab {S} 1",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 6 run scoreboard players set #kl {S} 1",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 7 run scoreboard players set #kr {S} 1",
    ])
    P.fn("jet/manned", [
        f"function {NS}:jet/inputs",
        f"execute if score #setthr {S} matches 0.. run scoreboard players operation @s jets.thr = #setthr {S}",
        f"scoreboard players operation @s jets.thr += #dthr {S}",
        "execute if score @s jets.thr matches ..-1 run scoreboard players set @s jets.thr 0",
        "execute if score @s jets.thr matches 101.. run scoreboard players set @s jets.thr 100",
        f"scoreboard players operation @s jets.ab = #kab {S}",
        # target speed
        f"scoreboard players operation #tgt {S} = @s jets.thr",
        f"scoreboard players operation #tgt {S} *= @s jets.cru",
        f"scoreboard players operation #tgt {S} /= #100 {S}",
        f"execute if score @s jets.ab matches 1 run scoreboard players operation #tgt {S} = @s jets.max",
        # barrel roll start (airborne, not already rolling)
        f"execute if score @s jets.gnd matches 0 if score @s jets.brl matches 0 if score #kl {S} matches 1 run function {NS}:jet/roll_start_l",
        f"execute if score @s jets.gnd matches 0 if score @s jets.brl matches 0 if score #kr {S} matches 1 run function {NS}:jet/roll_start_r",
        # desired attitude = where the pilot looks
        f"scoreboard players operation #dyaw {S} = #lyaw {S}",
        f"scoreboard players operation #dpit {S} = #lpit {S}",
    ])
    P.fn("jet/roll_start_l", [
        "scoreboard players operation @s jets.brl = @s jets.rlt",
        "scoreboard players set @s jets.brd -1",
        "playsound minecraft:item.trident.riptide_1 master @a[distance=..48] ~ ~ ~ 0.8 1.4",
    ])
    P.fn("jet/roll_start_r", [
        "scoreboard players operation @s jets.brl = @s jets.rlt",
        "scoreboard players set @s jets.brd 1",
        "playsound minecraft:item.trident.riptide_1 master @a[distance=..48] ~ ~ ~ 0.8 1.4",
    ])
    P.fn("jet/unmanned", [
        "scoreboard players set @s jets.thr 0",
        "scoreboard players set @s jets.ab 0",
        f"scoreboard players set #tgt {S} 0",
        f"scoreboard players operation #dyaw {S} = @s jets.yaw",
        f"scoreboard players set #dpit {S} 0",
    ])

    # physics: speed, stall, steering
    P.fn("jet/physics", [
        # --- speed toward target ---
        f"scoreboard players operation #d {S} = #tgt {S}",
        f"scoreboard players operation #d {S} -= @s jets.spd",
        f"execute if score #d {S} > @s jets.acc run scoreboard players operation #d {S} = @s jets.acc",
        f"execute if score @s jets.gnd matches 0 if score #d {S} matches ..-13 run scoreboard players set #d {S} -12",
        f"execute if score @s jets.gnd matches 1 if score #d {S} matches ..-31 run scoreboard players set #d {S} -30",
        f"scoreboard players operation @s jets.spd += #d {S}",
        # climbing costs speed, diving adds it (airborne)
        f"scoreboard players operation #g {S} = @s jets.pit",
        f"scoreboard players operation #g {S} /= #30 {S}",
        f"execute if score @s jets.gnd matches 0 run scoreboard players operation @s jets.spd += #g {S}",
        "execute if score @s jets.spd matches ..-1 run scoreboard players set @s jets.spd 0",
        f"scoreboard players operation #cap {S} = @s jets.max",
        f"scoreboard players operation #cap {S} *= #14 {S}",
        f"scoreboard players operation #cap {S} /= #10 {S}",
        f"execute if score @s jets.spd > #cap {S} run scoreboard players operation @s jets.spd = #cap {S}",
        # --- stall: airborne and slower than stall speed ---
        "scoreboard players set @s jets.stall 0",
        "execute if score @s jets.gnd matches 0 if score @s jets.spd < @s jets.stl run scoreboard players set @s jets.stall 1",
        "execute if score @s jets.stall matches 1 run scoreboard players add @s jets.sink 25",
        "execute if score @s jets.stall matches 0 run scoreboard players remove @s jets.sink 60",
        "execute if score @s jets.sink matches ..-1 run scoreboard players set @s jets.sink 0",
        "execute if score @s jets.sink matches 901.. run scoreboard players set @s jets.sink 900",
        f"execute if score @s jets.stall matches 1 if score #has {S} matches 1 run scoreboard players set #dpit {S} 300",
        # --- on the ground: stay level until fast enough and the pilot looks up ---
        f"execute if score @s jets.gnd matches 1 if score #has {S} matches 1 if score @s jets.spd >= @s jets.tko if score #lpit {S} matches ..-50 run function {NS}:jet/takeoff",
        f"execute if score @s jets.gnd matches 1 run scoreboard players set #dpit {S} 0",
        # --- turn rate ---
        f"scoreboard players operation #rate {S} = @s jets.trn",
        f"execute if score @s jets.stall matches 1 run scoreboard players operation #rate {S} /= #2 {S}",
        f"execute if score @s jets.gnd matches 1 run scoreboard players set #rate {S} 25",
        f"execute if score @s jets.gnd matches 1 if score @s jets.spd matches ..49 run scoreboard players set #rate {S} 15",
        f"scoreboard players operation #nrate {S} = #rate {S}",
        f"scoreboard players operation #nrate {S} *= #-1 {S}",
        # --- yaw: shortest signed difference, clamped ---
        f"scoreboard players operation #dy {S} = #dyaw {S}",
        f"scoreboard players operation #dy {S} -= @s jets.yaw",
        f"scoreboard players add #dy {S} 37800",
        f"scoreboard players operation #dy {S} %= #3600 {S}",
        f"scoreboard players remove #dy {S} 1800",
        f"execute if score #dy {S} > #rate {S} run scoreboard players operation #dy {S} = #rate {S}",
        f"execute if score #dy {S} < #nrate {S} run scoreboard players operation #dy {S} = #nrate {S}",
        f"scoreboard players operation @s jets.yaw += #dy {S}",
        f"scoreboard players add @s jets.yaw 37800",
        f"scoreboard players operation @s jets.yaw %= #3600 {S}",
        f"scoreboard players remove @s jets.yaw 1800",
        # --- pitch ---
        f"execute if score #dpit {S} matches ..-851 run scoreboard players set #dpit {S} -850",
        f"execute if score #dpit {S} matches 851.. run scoreboard players set #dpit {S} 850",
        f"scoreboard players operation #dp {S} = #dpit {S}",
        f"scoreboard players operation #dp {S} -= @s jets.pit",
        f"execute if score #dp {S} > #rate {S} run scoreboard players operation #dp {S} = #rate {S}",
        f"execute if score #dp {S} < #nrate {S} run scoreboard players operation #dp {S} = #nrate {S}",
        f"scoreboard players operation @s jets.pit += #dp {S}",
        # --- bank target from the turn ---
        f"scoreboard players operation #bt {S} = #dy {S}",
        f"scoreboard players operation #bt {S} *= #14 {S}",
        f"execute if score #bt {S} matches 751.. run scoreboard players set #bt {S} 750",
        f"execute if score #bt {S} matches ..-751 run scoreboard players set #bt {S} -750",
        f"execute if score @s jets.gnd matches 1 run scoreboard players set #bt {S} 0",
    ])
    P.fn("jet/takeoff", [
        "scoreboard players set @s jets.gnd 0",
        "tp @s ~ ~0.3 ~",
        "playsound minecraft:entity.firework_rocket.launch master @a[distance=..48] ~ ~ ~ 1 0.6",
    ])

    # movement + collisions + ground contact
    P.fn("jet/move", [
        "execute store result entity @s Rotation[0] float 0.1 run scoreboard players get @s jets.yaw",
        "execute store result entity @s Rotation[1] float 0.1 run scoreboard players get @s jets.pit",
        # probe distances ahead: nose, nose+speed/2, nose+speed
        # 5 probes from the nose to nose+speed (spacing <= speed/4 <= ~0.9 blocks)
        f"scoreboard players operation #q {S} = @s jets.spd",
        f"scoreboard players operation #q {S} /= #4 {S}",
        f"scoreboard players operation #n1 {S} = @s jets.nose",
        f"scoreboard players operation #n2 {S} = #n1 {S}",
        f"scoreboard players operation #n2 {S} += #q {S}",
        f"scoreboard players operation #n3 {S} = #n2 {S}",
        f"scoreboard players operation #n3 {S} += #q {S}",
        f"scoreboard players operation #n4 {S} = #n3 {S}",
        f"scoreboard players operation #n4 {S} += #q {S}",
        f"scoreboard players operation #n5 {S} = #n1 {S}",
        f"scoreboard players operation #n5 {S} += @s jets.spd",
    ] + [f"execute store result storage {NS}:m mv.n{i} double 0.001 run scoreboard players get #n{i} {S}" for i in range(1, 6)] + [
        f"execute store result storage {NS}:m mv.w double 0.001 run scoreboard players get @s jets.wing",
        f"execute store result storage {NS}:m mv.s double 0.001 run scoreboard players get @s jets.spd",
        f"execute store result storage {NS}:m mv.k double -0.001 run scoreboard players get @s jets.sink",
        f"scoreboard players operation #c1 {S} = @s jets.clear",
        f"scoreboard players add #c1 {S} 50",
        f"scoreboard players operation #c2 {S} = @s jets.clear",
        f"scoreboard players add #c2 {S} 1000",
        f"execute store result storage {NS}:m mv.c1 double 0.001 run scoreboard players get #c1 {S}",
        f"execute store result storage {NS}:m mv.c2 double 0.001 run scoreboard players get #c2 {S}",
        f"scoreboard players set #hit {S} 0",
        f"execute if score @s jets.spd matches 1.. run function {NS}:jet/probe with storage {NS}:m mv",
        f"execute if score #hit {S} matches 1 run function {NS}:jet/hit",
        f"execute if score #hit {S} matches 1 run data modify storage {NS}:m mv.s set value 0.0d",
        f"execute if score #dead {S} matches 1 run return 0",
        f"function {NS}:jet/step with storage {NS}:m mv",
        f"function {NS}:jet/ground with storage {NS}:m mv",
    ])
    probe = [f"$execute at @s rotated as @s positioned ^ ^{jetlib.CENTER_Y} ^$(n{i}) unless block ~ ~ ~ #{NS}:passable run scoreboard players set #hit {S} 1" for i in range(1, 6)]
    probe += [f"$execute if score @s jets.gnd matches 0 at @s rotated as @s positioned ^$(w) ^{jetlib.CENTER_Y} ^ unless block ~ ~ ~ #{NS}:passable run scoreboard players set #hit {S} 1",
              f"$execute if score @s jets.gnd matches 0 at @s rotated as @s positioned ^-$(w) ^{jetlib.CENTER_Y} ^ unless block ~ ~ ~ #{NS}:passable run scoreboard players set #hit {S} 1"]
    P.fn("jet/probe", probe)
    P.fn("jet/hit", [
        f"execute if score #has {S} matches 1 if score @s jets.spd matches 501.. run return run function {NS}:jet/crash",
        "scoreboard players set @s jets.spd 0",
        "playsound minecraft:block.anvil.land master @a[distance=..32] ~ ~ ~ 0.5 0.5",
    ])
    P.fn("jet/step", [
        "$execute at @s rotated as @s run tp @s ^ ^ ^$(s)",
        "$execute at @s run tp @s ~ ~$(k) ~",
    ])
    P.fn("jet/ground", [
        # grounded: rolled off an edge? otherwise snap onto the surface
        f"$execute if score @s jets.gnd matches 1 at @s positioned ~ ~-$(c1) ~ if block ~ ~ ~ #{NS}:passable run return run scoreboard players set @s jets.gnd 0",
        "$execute if score @s jets.gnd matches 1 at @s positioned ~ ~-$(c1) ~ align y run return run tp @s ~ ~$(c2) ~",
        # airborne: touching down?
        f"$execute if score @s jets.gnd matches 0 at @s positioned ~ ~-$(c1) ~ unless block ~ ~ ~ #{NS}:passable run function {NS}:jet/touchdown",
    ])
    P.fn("jet/touchdown", [
        f"execute if score #has {S} matches 0 run return run function {NS}:jet/land",
        f"scoreboard players operation #lmax {S} = @s jets.tko",
        f"scoreboard players operation #lmax {S} *= #14 {S}",
        f"scoreboard players operation #lmax {S} /= #10 {S}",
        f"execute if score @s jets.spd > #lmax {S} run return run function {NS}:jet/crash",
        f"execute if score @s jets.pit matches 251.. run return run function {NS}:jet/crash",
        f"execute if score @s jets.sink matches 601.. run return run function {NS}:jet/crash",
        f"function {NS}:jet/land",
    ])
    P.fn("jet/land", [
        "scoreboard players set @s jets.gnd 1",
        "scoreboard players set @s jets.pit 0",
        "scoreboard players set @s jets.sink 0",
        "scoreboard players set @s jets.brl 0",
        "execute store result entity @s Rotation[1] float 0.1 run scoreboard players get @s jets.pit",
        f"function {NS}:jet/snap with storage {NS}:m mv",
        "playsound minecraft:block.iron_door.close master @a[distance=..32] ~ ~ ~ 0.8 0.5",
    ])
    P.fn("jet/snap", [
        "$execute at @s positioned ~ ~-$(c1) ~ align y run tp @s ~ ~$(c2) ~",
    ])
    P.fn("jet/crash", [
        "particle minecraft:explosion_emitter ~ ~1 ~ 0 0 0 0 1 force",
        "particle minecraft:large_smoke ~ ~1 ~ 2 1 2 0.05 80 force",
        "particle minecraft:flame ~ ~1 ~ 2 1 2 0.05 60 force",
        "playsound minecraft:entity.generic.explode master @a[distance=..96] ~ ~ ~ 3 0.7",
        f"execute on passengers if entity @s[type=minecraft:player] run function {NS}:pilot/crashed with storage {NS}:cfg",
        f"function {NS}:jet/remove",
    ])
    P.fn("pilot/crashed", [
        "ride @s dismount",
        "$damage @s $(crash_damage) minecraft:fly_into_wall",
        f"tellraw @s {{\"text\":\"Your vehicle was destroyed! Get a new one with /trigger {TRIG}\",\"color\":\"red\"}}",
    ])
    P.fn("jet/remove", [
        "execute on passengers if entity @s[type=minecraft:player] run ride @s dismount",
        "execute on passengers if entity @s[type=!minecraft:player] run kill @s",
        f"scoreboard players operation #jid {S} = @s jets.jid",
        f"execute as @e[type=minecraft:block_display,tag=jets.part] if score @s jets.jid = #jid {S} run kill @s",
        f"scoreboard players set #dead {S} 1",
        "kill @s",
    ])

    # visuals: bank + barrel roll frames, part rotation sync, afterburner, HUD
    P.fn("jet/visual", [
        # smooth bank toward target
        f"scoreboard players operation #db {S} = #bt {S}",
        f"scoreboard players operation #db {S} -= @s jets.bank",
        f"execute if score #db {S} matches 61.. run scoreboard players set #db {S} 60",
        f"execute if score #db {S} matches ..-61 run scoreboard players set #db {S} -60",
        f"scoreboard players operation @s jets.bank += #db {S}",
        # barrel roll offset = (rlt - brl + 1) * 3600 / rlt * brd
        f"scoreboard players set #ro {S} 0",
        f"execute if score @s jets.brl matches 1.. run function {NS}:jet/roll_tick",
        f"scoreboard players operation #tot {S} = @s jets.bank",
        f"scoreboard players operation #tot {S} += #ro {S}",
        f"scoreboard players add #tot {S} 36050",
        f"scoreboard players operation #tot {S} /= #100 {S}",
        f"scoreboard players operation #tot {S} %= #36 {S}",
        f"execute unless score #tot {S} = @s jets.rstep run function {NS}:jet/apply_roll",
        # parts follow the root (teleport => client-side smoothing of position AND rotation)
        f"scoreboard players operation #jid {S} = @s jets.jid",
        f"execute at @s rotated as @s as @e[type=minecraft:block_display,tag=jets.part,distance=..16] if score @s jets.jid = #jid {S} run tp @s ~ ~ ~ ~ ~",
        # model-specific effects and HUD
        f"execute store result storage {NS}:m v.m int 1 run scoreboard players get @s jets.mdl",
        f"execute at @s run function {NS}:jet/model_fx with storage {NS}:m v",
    ])
    P.fn("jet/roll_tick", [
        f"scoreboard players operation #ro {S} = @s jets.rlt",
        f"scoreboard players operation #ro {S} -= @s jets.brl",
        f"scoreboard players add #ro {S} 1",
        f"scoreboard players operation #ro {S} *= #3600 {S}",
        f"scoreboard players operation #ro {S} /= @s jets.rlt",
        f"scoreboard players operation #ro {S} *= @s jets.brd",
        "scoreboard players remove @s jets.brl 1",
    ])
    P.fn("jet/apply_roll", [
        f"scoreboard players operation @s jets.rstep = #tot {S}",
        f"execute store result storage {NS}:m r.m int 1 run scoreboard players get @s jets.mdl",
        f"execute store result storage {NS}:m r.s int 1 run scoreboard players get @s jets.rstep",
        f"scoreboard players operation #jid {S} = @s jets.jid",
        f"execute at @s as @e[type=minecraft:block_display,tag=jets.part,distance=..16] if score @s jets.jid = #jid {S} run function {NS}:jet/apply_roll_m with storage {NS}:m r",
    ])
    P.fn("jet/apply_roll_m", ["$function " + NS + ":model/m$(m)/r$(s)"])
    P.fn("jet/model_fx", ["$function " + NS + ":model/m$(m)/fx"])

    # ---------------- ground vehicles (cars + tanks) ----------------
    P.fn("gv/tick", [
        f"function {NS}:vehicle/reset_inputs",
        "execute if score @s jets.rl matches 1.. run scoreboard players remove @s jets.rl 1",
        f"execute on passengers if entity @s[type=minecraft:player] run function {NS}:pilot/read",
        f"scoreboard players set #tgt {S} 0",
        f"scoreboard players set #brake {S} 0",
        f"scoreboard players set #steer {S} 0",
        f"scoreboard players set #lookst {S} 0",
        f"execute if score #has {S} matches 1 run function {NS}:gv/inputs",
        f"execute if score #has {S} matches 0 run scoreboard players set #brake {S} 1",
        f"function {NS}:gv/drive",
        f"function {NS}:gv/move",
        f"execute if score #dead {S} matches 1 run return 0",
        f"function {NS}:gv/visual",
    ])
    P.fn("gv/inputs", [
        # keyboard (1.21.2+)
        f"execute if score #mode {S} matches 1 if score #kf {S} matches 1 run scoreboard players operation #tgt {S} = @s jets.max",
        f"execute if score #mode {S} matches 1 if score #kb {S} matches 1 if score @s jets.spd matches 51.. run scoreboard players set #brake {S} 1",
        f"execute if score #mode {S} matches 1 if score #kb {S} matches 1 if score @s jets.spd matches ..50 run function {NS}:gv/tgt_reverse",
        f"execute if score #mode {S} matches 1 if score #kj {S} matches 1 run scoreboard players set #brake {S} 2",
        f"execute if score #mode {S} matches 1 if score #kl {S} matches 1 run scoreboard players set #steer {S} -1",
        f"execute if score #mode {S} matches 1 if score #kr {S} matches 1 run scoreboard players set #steer {S} 1",
        # hotbar (1.21 / 1.21.1): steer toward where the driver looks
        f"execute if score #mode {S} matches 0 run scoreboard players set #lookst {S} 1",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 0 run scoreboard players set #brake {S} 1",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 1 run function {NS}:gv/tgt_third",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 2 run function {NS}:gv/tgt_two_thirds",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 3 run scoreboard players operation #tgt {S} = @s jets.max",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 4 if score @s jets.spd matches 51.. run scoreboard players set #brake {S} 1",
        f"execute if score #mode {S} matches 0 if score #slot {S} matches 4 if score @s jets.spd matches ..50 run function {NS}:gv/tgt_reverse",
    ])
    P.fn("gv/tgt_reverse", [
        f"scoreboard players operation #tgt {S} = @s jets.rev",
        f"scoreboard players operation #tgt {S} *= #-1 {S}",
    ])
    P.fn("gv/tgt_third", [
        f"scoreboard players operation #tgt {S} = @s jets.max",
        f"scoreboard players operation #tgt {S} /= #3 {S}",
    ])
    P.fn("gv/tgt_two_thirds", [
        f"scoreboard players operation #tgt {S} = @s jets.max",
        f"scoreboard players operation #tgt {S} *= #2 {S}",
        f"scoreboard players operation #tgt {S} /= #3 {S}",
    ])
    P.fn("gv/drive", [
        # --- speed ---
        f"execute if score #brake {S} matches 1.. run function {NS}:gv/brake",
        f"execute if score #brake {S} matches 0 run function {NS}:gv/accel",
        # --- steering rate ---
        f"scoreboard players operation #rate {S} = @s jets.trn",
        f"execute if entity @s[tag=jets.car] run function {NS}:gv/car_rate",
        f"scoreboard players operation #nrate {S} = #rate {S}",
        f"scoreboard players operation #nrate {S} *= #-1 {S}",
        # keyboard steering (cars steer the other way in reverse)
        f"execute if entity @s[tag=jets.car] if score @s jets.spd matches ..-1 run scoreboard players operation #steer {S} *= #-1 {S}",
        f"execute if score #steer {S} matches 1 run scoreboard players operation @s jets.yaw += #rate {S}",
        f"execute if score #steer {S} matches -1 run scoreboard players operation @s jets.yaw -= #rate {S}",
        # look steering (hotbar mode)
        f"execute if score #lookst {S} matches 1 run function {NS}:gv/look_steer",
        f"scoreboard players add @s jets.yaw 37800",
        f"scoreboard players operation @s jets.yaw %= #3600 {S}",
        f"scoreboard players remove @s jets.yaw 1800",
        # --- turret follows the gunner's view ---
        f"execute if entity @s[tag=jets.tank] if score #has {S} matches 1 run function {NS}:gv/turret_aim",
    ])
    P.fn("gv/brake", [
        f"scoreboard players operation #b {S} = @s jets.brk",
        f"execute if score #brake {S} matches 2 run scoreboard players operation #b {S} *= #2 {S}",
        f"execute if score @s jets.spd matches 1.. run function {NS}:gv/brake_pos",
        f"execute if score @s jets.spd matches ..-1 run function {NS}:gv/brake_neg",
    ])
    P.fn("gv/brake_pos", [
        f"scoreboard players operation @s jets.spd -= #b {S}",
        "execute if score @s jets.spd matches ..-1 run scoreboard players set @s jets.spd 0",
    ])
    P.fn("gv/brake_neg", [
        f"scoreboard players operation @s jets.spd += #b {S}",
        "execute if score @s jets.spd matches 1.. run scoreboard players set @s jets.spd 0",
    ])
    P.fn("gv/accel", [
        f"scoreboard players operation #d {S} = #tgt {S}",
        f"scoreboard players operation #d {S} -= @s jets.spd",
        f"scoreboard players operation #lim {S} = @s jets.acc",
        # coasting: gentle rolling resistance
        f"execute if score #tgt {S} matches 0 run scoreboard players set #lim {S} 6",
        f"scoreboard players operation #nlim {S} = #lim {S}",
        f"scoreboard players operation #nlim {S} *= #-1 {S}",
        f"execute if score #d {S} > #lim {S} run scoreboard players operation #d {S} = #lim {S}",
        f"execute if score #d {S} < #nlim {S} run scoreboard players operation #d {S} = #nlim {S}",
        f"scoreboard players operation @s jets.spd += #d {S}",
    ])
    P.fn("gv/car_rate", [
        # cars only turn while rolling: rate = trn * min(|spd|, max/2) / (max/2)
        f"scoreboard players operation #as {S} = @s jets.spd",
        f"execute if score #as {S} matches ..-1 run scoreboard players operation #as {S} *= #-1 {S}",
        f"scoreboard players operation #half {S} = @s jets.max",
        f"scoreboard players operation #half {S} /= #2 {S}",
        f"execute if score #as {S} > #half {S} run scoreboard players operation #as {S} = #half {S}",
        f"scoreboard players operation #rate {S} *= #as {S}",
        f"scoreboard players operation #rate {S} /= #half {S}",
    ])
    P.fn("gv/look_steer", [
        f"scoreboard players operation #dy {S} = #lyaw {S}",
        f"scoreboard players operation #dy {S} -= @s jets.yaw",
        f"scoreboard players add #dy {S} 37800",
        f"scoreboard players operation #dy {S} %= #3600 {S}",
        f"scoreboard players remove #dy {S} 1800",
        f"execute if score #dy {S} > #rate {S} run scoreboard players operation #dy {S} = #rate {S}",
        f"execute if score #dy {S} < #nrate {S} run scoreboard players operation #dy {S} = #nrate {S}",
        f"scoreboard players operation @s jets.yaw += #dy {S}",
    ])
    P.fn("gv/turret_aim", [
        f"scoreboard players operation #tr {S} = @s jets.ttn",
        f"scoreboard players operation #ntr {S} = #tr {S}",
        f"scoreboard players operation #ntr {S} *= #-1 {S}",
        f"scoreboard players operation #dt {S} = #lyaw {S}",
        f"scoreboard players operation #dt {S} -= @s jets.tyaw",
        f"scoreboard players add #dt {S} 37800",
        f"scoreboard players operation #dt {S} %= #3600 {S}",
        f"scoreboard players remove #dt {S} 1800",
        f"execute if score #dt {S} > #tr {S} run scoreboard players operation #dt {S} = #tr {S}",
        f"execute if score #dt {S} < #ntr {S} run scoreboard players operation #dt {S} = #ntr {S}",
        f"scoreboard players operation @s jets.tyaw += #dt {S}",
        f"scoreboard players add @s jets.tyaw 37800",
        f"scoreboard players operation @s jets.tyaw %= #3600 {S}",
        f"scoreboard players remove @s jets.tyaw 1800",
    ])
    P.fn("gv/move", [
        "execute store result entity @s Rotation[0] float 0.1 run scoreboard players get @s jets.yaw",
        "data modify entity @s Rotation[1] set value 0.0f",
        # probe distance: ahead of the bumper (or behind it when reversing) by this tick's travel
        f"scoreboard players operation #pz {S} = @s jets.front",
        f"scoreboard players operation #pz {S} += @s jets.spd",
        f"execute if score @s jets.spd matches ..-1 run scoreboard players operation #pz {S} = @s jets.rear",
        f"execute if score @s jets.spd matches ..-1 run scoreboard players operation #pz {S} -= @s jets.spd",
        f"execute if score @s jets.spd matches ..-1 run scoreboard players operation #pz {S} *= #-1 {S}",
        f"scoreboard players set #lo {S} 500",
        f"scoreboard players operation #lo {S} -= @s jets.clear",
        f"scoreboard players operation #hi {S} = #lo {S}",
        f"scoreboard players add #hi {S} 1000",
        f"execute store result storage {NS}:m g.z double 0.001 run scoreboard players get #pz {S}",
        f"execute store result storage {NS}:m g.lo double 0.001 run scoreboard players get #lo {S}",
        f"execute store result storage {NS}:m g.hi double 0.001 run scoreboard players get #hi {S}",
        f"execute store result storage {NS}:m g.w double 0.001 run scoreboard players get @s jets.hw",
        f"execute store result storage {NS}:m g.s double 0.001 run scoreboard players get @s jets.spd",
        f"scoreboard players operation #c1 {S} = @s jets.clear",
        f"scoreboard players add #c1 {S} 50",
        f"scoreboard players operation #c2 {S} = @s jets.clear",
        f"scoreboard players add #c2 {S} 1000",
        f"execute store result storage {NS}:m g.c1 double 0.001 run scoreboard players get #c1 {S}",
        f"execute store result storage {NS}:m g.c2 double 0.001 run scoreboard players get #c2 {S}",
        f"scoreboard players operation #fz {S} = @s jets.front",
        f"scoreboard players operation #fz {S} *= #6 {S}",
        f"scoreboard players operation #fz {S} /= #10 {S}",
        f"scoreboard players operation #rz {S} = @s jets.rear",
        f"scoreboard players operation #rz {S} *= #-6 {S}",
        f"scoreboard players operation #rz {S} /= #10 {S}",
        f"execute store result storage {NS}:m g.fz double 0.001 run scoreboard players get #fz {S}",
        f"execute store result storage {NS}:m g.rz double 0.001 run scoreboard players get #rz {S}",
        f"scoreboard players set #blo {S} 0",
        f"scoreboard players set #bhi {S} 0",
        f"execute unless score @s jets.spd matches 0 run function {NS}:gv/probe with storage {NS}:m g",
        f"execute if score #bhi {S} matches 1 run function {NS}:gv/bump",
        f"execute if score #dead {S} matches 1 run return 0",
        f"execute if score #bhi {S} matches 0 unless score @s jets.spd matches 0 run function {NS}:gv/step with storage {NS}:m g",
        f"execute if score #bhi {S} matches 0 if score #blo {S} matches 1 at @s run tp @s ~ ~1.05 ~",
        f"function {NS}:gv/ram",
        f"function {NS}:gv/settle with storage {NS}:m g",
    ])
    gprobe = []
    for xs in ("^-$(w)", "^", "^$(w)"):
        gprobe.append(f"$execute at @s rotated as @s positioned {xs} ^$(lo) ^$(z) unless block ~ ~ ~ #{NS}:ground_passable run scoreboard players set #blo {S} 1")
        gprobe.append(f"$execute at @s rotated as @s positioned {xs} ^$(hi) ^$(z) unless block ~ ~ ~ #{NS}:ground_passable run scoreboard players set #bhi {S} 1")
    P.fn("gv/probe", gprobe)
    P.fn("gv/bump", [
        f"scoreboard players operation #as {S} = @s jets.spd",
        f"execute if score #as {S} matches ..-1 run scoreboard players operation #as {S} *= #-1 {S}",
        "scoreboard players set @s jets.spd 0",
        "playsound minecraft:block.anvil.land master @a[distance=..32] ~ ~ ~ 0.6 0.6",
        # hard hits damage the vehicle
        f"scoreboard players operation #as {S} /= #20 {S}",
        f"execute if score #as {S} matches 15.. run scoreboard players operation @s jets.hp -= #as {S}",
        f"execute if score @s jets.hp matches ..0 run function {NS}:jet/crash",
    ])
    P.fn("gv/step", ["$execute at @s rotated as @s run tp @s ^ ^ ^$(s)"])
    P.fn("gv/ram", [
        # running into mobs/players at speed hurts them
        f"scoreboard players operation #as {S} = @s jets.spd",
        f"execute if score #as {S} matches ..-1 run scoreboard players operation #as {S} *= #-1 {S}",
        f"execute if score #as {S} matches ..299 run return 0",
        f"scoreboard players operation #as {S} /= #100 {S}",
        f"execute store result storage {NS}:m ram.d int 1 run scoreboard players get #as {S}",
        f"execute store result storage {NS}:m ram.z double 0.001 run scoreboard players get #pz {S}",
        f"execute store result storage {NS}:m ram.lo double 0.001 run scoreboard players get #lo {S}",
        f"function {NS}:gv/ram_m with storage {NS}:m ram",
    ])
    P.fn("gv/ram_m", [
        f"$execute at @s rotated as @s positioned ^ ^$(lo) ^$(z) as @e[type=!#{NS}:ignore,tag=!jets.pilot,distance=..1.8] run damage @s $(d) minecraft:generic",
    ])
    P.fn("gv/settle", [
        f"$execute store success score #air {S} at @s positioned ~ ~-$(c1) ~ if block ~ ~ ~ #{NS}:ground_passable",
        # supported by the front or rear axle (e.g. halfway up a step)?
        f"$execute at @s rotated as @s positioned ^ ^-$(c1) ^$(fz) unless block ~ ~ ~ #{NS}:ground_passable run scoreboard players set #air {S} 0",
        f"$execute at @s rotated as @s positioned ^ ^-$(c1) ^$(rz) unless block ~ ~ ~ #{NS}:ground_passable run scoreboard players set #air {S} 0",
        f"execute if score #air {S} matches 1 run scoreboard players add @s jets.sink 80",
        "execute if score @s jets.sink matches 901.. run scoreboard players set @s jets.sink 900",
        f"execute if score #air {S} matches 0 run scoreboard players set @s jets.sink 0",
        f"execute if score #air {S} matches 1 store result storage {NS}:m gf.k double -0.001 run scoreboard players get @s jets.sink",
        f"execute if score #air {S} matches 1 run function {NS}:gv/fall with storage {NS}:m gf",
        f"$execute at @s positioned ~ ~-$(c1) ~ unless block ~ ~ ~ #{NS}:ground_passable align y run tp @s ~ ~$(c2) ~",
    ])
    P.fn("gv/fall", ["$execute at @s run tp @s ~ ~$(k) ~"])
    P.fn("gv/visual", [
        f"scoreboard players operation #jid {S} = @s jets.jid",
        f"execute at @s rotated as @s as @e[type=minecraft:block_display,tag=jets.part,tag=!jets.tur,distance=..16] if score @s jets.jid = #jid {S} run tp @s ~ ~ ~ ~ ~",
        f"execute store result storage {NS}:m v.m int 1 run scoreboard players get @s jets.mdl",
        f"execute store result storage {NS}:m v.ty float 0.1 run scoreboard players get @s jets.tyaw",
        f"execute at @s run function {NS}:jet/model_fx with storage {NS}:m v",
    ])

    # ---------------- tank gun ----------------
    P.fn("fire/try", [
        f"advancement revoke @s only {NS}:fire",
        "execute unless entity @s[tag=jets.pilot] run return 0",
        "tag @s add jets.shooter",
        f"execute on vehicle if entity @s[tag=jets.tank] at @s run function {NS}:fire/tank",
        "tag @s remove jets.shooter",
    ])
    P.fn("fire/tank", [
        "execute if score @s jets.rl matches 1.. run return run playsound minecraft:block.dispenser.fail master @a[tag=jets.shooter] ~ ~ ~ 1 1.2",
        "scoreboard players operation @s jets.rl = @s jets.rld",
        "tag @s add jets.shooting",
        f"execute store result score #ap {S} run data get entity @a[tag=jets.shooter,limit=1] Rotation[1] 10",
        f"execute if score #ap {S} matches ..-151 run scoreboard players set #ap {S} -150",
        f"execute if score #ap {S} matches 101.. run scoreboard players set #ap {S} 100",
        f"execute store result storage {NS}:m f.m int 1 run scoreboard players get @s jets.mdl",
        f"execute store result storage {NS}:m f.ty float 0.1 run scoreboard players get @s jets.tyaw",
        f"execute store result storage {NS}:m f.tp float 0.1 run scoreboard players get #ap {S}",
        f"scoreboard players set #steps {S} 0",
        f"function {NS}:fire/muzzle_m with storage {NS}:m f",
        "tag @s remove jets.shooting",
    ])
    P.fn("fire/muzzle_m", [f"$function {NS}:model/m$(m)/muzzle with storage {NS}:m f"])
    P.fn("fire/shot", [
        "particle minecraft:explosion ~ ~ ~ 0 0 0 0 1 force",
        "particle minecraft:large_smoke ~ ~ ~ 0.3 0.3 0.3 0.02 12 force",
        "particle minecraft:flame ~ ~ ~ 0.2 0.2 0.2 0.02 8 force",
        "playsound minecraft:entity.generic.explode master @a[distance=..96] ~ ~ ~ 2 1.6",
        "playsound minecraft:entity.firework_rocket.blast master @a[distance=..96] ~ ~ ~ 3 0.5",
        f"function {NS}:fire/step",
    ])
    P.fn("fire/step", [
        f"scoreboard players add #steps {S} 1",
        "particle minecraft:smoke ~ ~ ~ 0 0 0 0 1 force",
        f"execute unless block ~ ~ ~ #{NS}:passable run return run function {NS}:fire/impact",
        f"execute positioned ~ ~-1 ~ if entity @e[type=!#{NS}:ignore,tag=!jets.shooter,distance=..1.3] run return run function {NS}:fire/impact",
        f"execute if entity @e[type=minecraft:item_display,tag=jets.root,tag=!jets.shooting,distance=..3.5] run return run function {NS}:fire/impact",
        f"execute if score #steps {S} matches 200.. run return run function {NS}:fire/impact",
        f"execute positioned ^ ^ ^1 run function {NS}:fire/step",
    ])
    P.fn("fire/impact", [
        "particle minecraft:explosion_emitter ~ ~ ~ 0 0 0 0 1 force",
        "particle minecraft:large_smoke ~ ~ ~ 1 1 1 0.05 40 force",
        "particle minecraft:flame ~ ~ ~ 1 1 1 0.05 30 force",
        "playsound minecraft:entity.generic.explode master @a[distance=..128] ~ ~ ~ 4 0.8",
        f"function {NS}:fire/hurt with storage {NS}:cfg",
        "execute as @e[type=minecraft:item_display,tag=jets.root,tag=!jets.shooting,distance=..4.5] run scoreboard players remove @s jets.hp 100",
        f"execute as @e[type=minecraft:item_display,tag=jets.root,scores={{jets.hp=..0}}] at @s run function {NS}:jet/crash",
    ])
    P.fn("fire/hurt", [
        f"$execute as @e[type=!#{NS}:ignore,tag=!jets.shooter,distance=..4] run damage @s $(shell_damage) minecraft:explosion by @a[tag=jets.shooter,limit=1]",
    ])

    # ---------------- trigger menu / spawning ----------------
    def tlr(cmd, label):
        return ('tellraw @s [{"text":" /trigger %s set %s","color":"yellow"},{"text":"  %s","color":"gray"}]' % (TRIG, cmd, label))
    menu = ['tellraw @s {"text":"\\nVanilla Vehicles: pick one","color":"gold","bold":true}']
    titles = {"jet": "✈ Fighter jets", "car": "🏁 Cars", "tank": "💥 Tanks"}
    present = {m["id"] for m in models}
    for t, base, ids in GROUPS:
        ids = [i for i in ids if i in present]
        if not ids:
            continue
        menu.append('tellraw @s {"text":"%s","color":"aqua"}' % titles[t])
        for mid in ids:
            m = next(x for x in models if x["id"] == mid)
            menu.append(tlr(trig_value(mid), "%s (%s)" % (m["name"], m.get("country", ""))))
    menu.append(tlr(99, "remove my vehicle"))
    menu.append('tellraw @s {"text":"Your vehicle appears where you stand. Right-click it to get in.","color":"gray","italic":true}')
    P.fn("menu", menu)
    trig = [f"execute if score @s {TRIG} matches 1 run function {NS}:menu"]
    for m in models:
        trig.append(f"execute if score @s {TRIG} matches {trig_value(m['id'])} run function {NS}:spawn/{m['id']}")
    trig += [
        f"execute if score @s {TRIG} matches 99 run function {NS}:remove_mine",
        f"function {NS}:trigger_check",
        f"scoreboard players set @s {TRIG} 0",
    ]
    P.fn("trigger", trig)
    valid = sorted([1, 99] + [trig_value(m["id"]) for m in models])
    P.fn("trigger_check", [f"execute if score @s {TRIG} matches {v} run return 0" for v in valid] + [f"function {NS}:menu"])
    P.fn("remove_mine", [
        f"function {NS}:player/ensure_id",
        f"scoreboard players operation #own {S} = @s jets.id",
        f"execute as @e[type=minecraft:item_display,tag=jets.root] if score @s jets.own = #own {S} run function {NS}:jet/remove",
    ])
    P.fn("remove_all", [
        f"execute as @e[type=minecraft:item_display,tag=jets.root] run function {NS}:jet/remove",
        "kill @e[tag=jets.part]",
        "kill @e[tag=jets.seat]",
    ])
    P.fn("uninstall", [
        f"function {NS}:remove_all",
    ] + [f"scoreboard objectives remove {o}" for o in objectives] + [
        f"scoreboard objectives remove {TRIG}",
        f"data remove storage {NS}:m v", f"data remove storage {NS}:m mv", f"data remove storage {NS}:m r",
        f"data remove storage {NS}:m g", f"data remove storage {NS}:m gf", f"data remove storage {NS}:m f",
        f"data remove storage {NS}:m ram",
        f"data remove storage {NS}:cfg allow_trigger", f"data remove storage {NS}:cfg crash_damage",
        f"data remove storage {NS}:cfg shell_damage",
        "tellraw @s {\"text\":\"Vanilla Vehicles uninstalled. Now remove the data pack file and /reload.\",\"color\":\"gold\"}",
    ])
    rows = {"jet": (14, 12), "car": (32, 6), "tank": (44, 9)}
    spawn_all = []
    for t, base, ids in GROUPS:
        ids = [i for i in ids if i in present]
        dist, gap = rows[t]
        lines = [f"execute rotated ~ 0 positioned ^{(k - (len(ids) - 1) / 2) * gap:.1f} ^ ^{dist} run function {NS}:spawn/build_{mid}"
                 for k, mid in enumerate(ids)]
        lines.append("tag @e[tag=jets.justbuilt] remove jets.justbuilt")
        P.fn(f"spawn_all_{t}s", lines)
        spawn_all.append(f"function {NS}:spawn_all_{t}s")
    P.fn("spawn_all", spawn_all)

    for i, m in enumerate(models):
        idx = i + 1
        c = model_consts(m)
        mid = m["id"]
        vt = jetlib.vtype(m)
        sc, py = jetlib.scale_of(m), jetlib.pivot_of(m)
        P.fn(f"spawn/{mid}", [
            f"function {NS}:player/ensure_id",
            f"scoreboard players operation #own {S} = @s jets.id",
            f"execute as @e[type=minecraft:item_display,tag=jets.root] if score @s jets.own = #own {S} run function {NS}:jet/remove",
            f"execute rotated ~ 0 run function {NS}:spawn/build_{mid}",
            f"scoreboard players operation @e[type=minecraft:item_display,tag=jets.justbuilt] jets.own = #own {S}",
            "tag @e[tag=jets.justbuilt] remove jets.justbuilt",
            "tellraw @s [{\"text\":\"%s ready. \",\"color\":\"gold\"},{\"text\":\"Right-click it to get in.\",\"color\":\"gray\"}]" % m["name"],
        ])
        tags = ["jets.root", "jets.new", "jets.justbuilt"] + (["jets.jet"] if vt == "jet" else ["jets.gv", f"jets.{vt}"])
        P.fn(f"spawn/build_{mid}", [
            "summon minecraft:item_display ~ ~ ~ {Tags:[%s],teleport_duration:2}" % ",".join(f'"{t}"' for t in tags),
            "execute as @e[type=minecraft:item_display,tag=jets.new,limit=1] run tp @s ~ ~ ~ ~ 0",
            f"execute as @e[type=minecraft:item_display,tag=jets.new,limit=1] at @s run function {NS}:model/m{idx}/init",
            "tag @e[tag=jets.new] remove jets.new",
        ])
        init = [
            f"scoreboard players set @s jets.mdl {idx}",
            f"scoreboard players set @s jets.vt {({'jet': 1, 'car': 2, 'tank': 3})[vt]}",
            f"scoreboard players set @s jets.hp {HP[vt]}",
            "scoreboard players operation @s jets.jid = #next jets.jid",
            "scoreboard players add #next jets.jid 1",
            "execute store result score @s jets.yaw run data get entity @s Rotation[0] 10",
            "scoreboard players operation @s jets.tyaw = @s jets.yaw",
        ] + [f"scoreboard players set @s jets.{k} 0" for k in
             ("pit", "spd", "thr", "brl", "brd", "bank", "sink", "ab", "stall", "rstep", "own", "rl")]
        init.append(f"scoreboard players set @s jets.gnd 1")
        keys = ("max", "cru", "acc", "trn", "rlt", "stl", "tko", "nose", "clear", "wing") if vt == "jet" else \
               ("max", "rev", "acc", "trn", "brk", "front", "rear", "clear", "hw") + (("ttn", "rld") if vt == "tank" else ())
        init += [f"scoreboard players set @s jets.{k} {c[k]}" for k in keys]
        tp = m.get("turret_pivot", [0, 0])
        for pi, part in enumerate(m["parts"]):
            tur = part.get("group") == "turret"
            M = jetlib.part_matrix(part, 0, sc, py, (tp[0], tp[1]) if tur else (0.0, 0.0))
            ptags = ["jets.part", f"jets.p{pi}", "jets.np"] + (["jets.tur"] if tur else [])
            init.append(
                "summon minecraft:block_display ~ ~ ~ {Tags:[%s],block_state:{Name:\"%s\"},transformation:%s,"
                "teleport_duration:2,interpolation_duration:2,view_range:4.0f}"
                % (",".join(f'"{t}"' for t in ptags), part["block"], mat_snbt(M)))
        init.append("scoreboard players operation @e[type=minecraft:block_display,tag=jets.np] jets.jid = @s jets.jid")
        init.append("execute rotated as @s as @e[type=minecraft:block_display,tag=jets.np,tag=!jets.tur] run tp @s ~ ~ ~ ~ ~")
        if vt == "tank":
            init.append(f"execute rotated as @s positioned ^{tp[0] * sc:.3f} ^ ^{tp[1] * sc:.3f} as @e[type=minecraft:block_display,tag=jets.np,tag=jets.tur] run tp @s ~ ~ ~ ~ ~")
        init.append("tag @e[type=minecraft:block_display,tag=jets.np] remove jets.np")
        w, h = {"jet": (3.0, 2.2), "car": (2.6, 2.0), "tank": (3.0, 2.2)}[vt]
        init += [
            "summon minecraft:interaction ~ ~ ~ {Tags:[\"jets.seat\",\"jets.ns\"],width:%.1ff,height:%.1ff,response:1b}" % (w, h),
            "ride @e[type=minecraft:interaction,tag=jets.ns,limit=1] mount @s",
            "tag @e[type=minecraft:interaction,tag=jets.ns] remove jets.ns",
            # stand the vehicle on its lowest point (root sits 'clear' blocks above the ground)
            "tp @s ~ ~%.3f ~" % max(c["clear"] / 1000, 0),
        ]
        P.fn(f"model/m{idx}/init", init)
        name = m["name"]
        if vt == "jet":
            for step in range(ROLL_STEPS):
                ang = step * (360 / ROLL_STEPS)
                lines = []
                for pi, part in enumerate(m["parts"]):
                    M = jetlib.part_matrix(part, ang, sc, py)
                    lines.append("execute if entity @s[tag=jets.p%d] run return run data merge entity @s "
                                 "{transformation:%s,start_interpolation:0}" % (pi, mat_snbt(M)))
                P.fn(f"model/m{idx}/r{step}", lines)
            fx = []
            for (x, y, z) in m["exhausts"]:
                lx, ly, lz = x * sc, py + y * sc, z * sc - 0.2
                fx.append(f"execute if score @s jets.ab matches 1 rotated as @s run particle minecraft:flame ^{lx:.2f} ^{ly:.2f} ^{lz:.2f} 0.08 0.08 0.08 0.02 6 force")
                fx.append(f"execute if score @s jets.ab matches 1 rotated as @s run particle minecraft:small_flame ^{lx:.2f} ^{ly:.2f} ^{lz - 0.4:.2f} 0.05 0.05 0.05 0.01 4 force")
                fx.append(f"execute if score @s jets.ab matches 0 if score @s jets.thr matches 50.. rotated as @s run particle minecraft:smoke ^{lx:.2f} ^{ly:.2f} ^{lz:.2f} 0.05 0.05 0.05 0.0 1 force")
            fx.append(f"function {NS}:model/m{idx}/hud")
            P.fn(f"model/m{idx}/fx", fx)
            def bar(tail):
                return ("on passengers if entity @s[type=minecraft:player] run title @s actionbar "
                        f"[{{\"text\":\"✈ {name}  \",\"color\":\"gold\"}},{{\"text\":\"SPD \",\"color\":\"gray\"}},{{\"score\":{{\"name\":\"#hs\",\"objective\":\"{S}\"}},\"color\":\"white\"}},"
                        f"{{\"text\":\"  \"}},{tail}]")
            alt = f"{{\"text\":\"ALT \",\"color\":\"gray\"}},{{\"score\":{{\"name\":\"#halt\",\"objective\":\"{S}\"}},\"color\":\"white\"}}"
            thr = f"{{\"text\":\"  THR \",\"color\":\"gray\"}},{{\"score\":{{\"name\":\"#ht\",\"objective\":\"{S}\"}},\"color\":\"white\"}},{{\"text\":\"%\",\"color\":\"gray\"}}"
            P.fn(f"model/m{idx}/hud", [
                f"scoreboard players operation #hs {S} = @s jets.spd",
                f"scoreboard players operation #ht {S} = @s jets.thr",
                f"execute store result score #halt {S} run data get entity @s Pos[1]",
                f"scoreboard players set #hm {S} 0",
                f"execute if score @s jets.ab matches 1 run scoreboard players set #hm {S} 3",
                f"execute if score @s jets.stall matches 1 run scoreboard players set #hm {S} 2",
                f"execute if score @s jets.gnd matches 1 run scoreboard players set #hm {S} 1",
                f"execute if score #hm {S} matches 0 " + bar(alt + "," + thr),
                f"execute if score #hm {S} matches 1 " + bar(
                    f"{{\"text\":\"THR \",\"color\":\"gray\"}},{{\"score\":{{\"name\":\"#ht\",\"objective\":\"{S}\"}},\"color\":\"white\"}},{{\"text\":\"%  ON GROUND, takeoff at SPD {c['tko']}\",\"color\":\"gray\"}}"),
                f"execute if score #hm {S} matches 2 " + bar(alt + f",{{\"text\":\"  STALL! NOSE DOWN\",\"color\":\"red\",\"bold\":true}}"),
                f"execute if score #hm {S} matches 3 " + bar(alt + f",{{\"text\":\"  AFTERBURNER\",\"color\":\"red\"}}"),
            ])
        else:
            icon = "🏁" if vt == "car" else "💥"
            def gbar(tail):
                return ("on passengers if entity @s[type=minecraft:player] run title @s actionbar "
                        f"[{{\"text\":\"{icon} {name}  \",\"color\":\"gold\"}},{{\"text\":\"SPD \",\"color\":\"gray\"}},{{\"score\":{{\"name\":\"#hs\",\"objective\":\"{S}\"}},\"color\":\"white\"}},"
                        f"{{\"text\":\"  HP \",\"color\":\"gray\"}},{{\"score\":{{\"name\":\"#hp\",\"objective\":\"{S}\"}},\"color\":\"white\"}}{tail}]")
            fx = [
                f"scoreboard players operation #hs {S} = @s jets.spd",
                f"execute if score #hs {S} matches ..-1 run scoreboard players operation #hs {S} *= #-1 {S}",
                f"scoreboard players operation #hp {S} = @s jets.hp",
            ]
            if vt == "car":
                fx += [
                    f"execute if score @s jets.spd matches 0.. " + gbar(""),
                    f"execute if score @s jets.spd matches ..-1 " + gbar(",{\"text\":\"  REVERSE\",\"color\":\"yellow\"}"),
                ]
            else:
                fx += [
                    f"execute if score @s jets.rl matches 0 " + gbar(",{\"text\":\"  GUN READY\",\"color\":\"green\",\"bold\":true}"),
                    f"execute if score @s jets.rl matches 1.. " + gbar(",{\"text\":\"  RELOADING\",\"color\":\"red\"}"),
                    f"function {NS}:model/m{idx}/turret with storage {NS}:m v",
                ]
                P.fn(f"model/m{idx}/turret", [
                    f"$execute rotated as @s positioned ^{tp[0] * sc:.3f} ^ ^{tp[1] * sc:.3f} rotated $(ty) 0 as @e[type=minecraft:block_display,tag=jets.tur,distance=..16] if score @s jets.jid = #jid {S} run tp @s ~ ~ ~ ~ ~",
                ])
                mx, my, mz = m["muzzle"]
                P.fn(f"model/m{idx}/muzzle", [
                    f"$execute rotated as @s positioned ^{tp[0] * sc:.3f} ^ ^{tp[1] * sc:.3f} rotated $(ty) $(tp) positioned ^{(mx - tp[0]) * sc:.3f} ^{py + my * sc:.3f} ^{(mz - tp[1]) * sc:.3f} run function {NS}:fire/shot",
                ])
            P.fn(f"model/m{idx}/fx", fx)
    return P

def main():
    models = load_models()
    P = gen(models)
    P.write()
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    zpath = os.path.join(ROOT, "dist", "VanillaVehicles.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in sorted(P.files):
            z.write(os.path.join(P.base, rel), rel)
    print(f"{len(P.files)} files, zip {os.path.getsize(zpath)//1024} KB -> {zpath}")
    for m in models:
        c = model_consts(m)
        print(f"  {trig_value(m['id'])}: {m['name']:<26} {jetlib.vtype(m):4} parts={len(m['parts']):3d} len={c['len']:.1f} span={c['span']:.1f} clear={c['clear']}")

if __name__ == "__main__":
    main()
