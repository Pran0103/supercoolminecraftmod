# Vanilla Vehicles

Flyable jets, drivable cars and tanks with working cannons, for **Minecraft Java 1.21 to 1.21.11**. It's a plain data pack: it runs on vanilla, Paper, Fabric, Forge or NeoForge servers, and **players don't install any mod or resource pack**.

Every vehicle is built from ordinary Minecraft blocks shown as *block display* entities (stretched, rotated and moved by commands), with an invisible seat the player rides.

## What's in it

| `/trigger vehicle set …` | Vehicle | Type |
|---|---|---|
| 11 | F-15 Eagle | jet |
| 12 | F-35A Lightning II | jet |
| 13 | MiG-29 Fulcrum | jet |
| 14 | Su-57 Felon | jet |
| 15 | Chengdu J-20 Mighty Dragon | jet |
| 16 | Shenyang J-35 | jet |
| 17 | Mitsubishi F-2 | jet |
| 18 | GCAP (concept) | jet |
| 21 | Furia V12 (Italian-style supercar) | car |
| 22 | Vento GT (Italian-style grand tourer) | car |
| 23 | Kestrel RS (German-style track coupe) | car |
| 24 | Autobahn S (German-style sports sedan) | car |
| 25 | Volt Hyper (electric hypercar) | car |
| 26 | Thunder V8 (muscle car) | car |
| 27 | Rally Hatch | car |
| 28 | Dune Raider (off-road pickup) | car |
| 31 | Bastion MBT (modern Western-style tank) | tank |
| 32 | Taiga MBT (modern Eastern-style tank) | tank |
| 33 | Warhorse (WWII-style medium tank) | tank |
| 34 | Viper (8x8 wheeled tank destroyer) | tank |

The cars and tanks are original designs in the style of their class. They have invented names and no real badges.

## Install

1. Download `dist/VanillaVehicles.zip`. Don't unzip it.
2. Put it in your world's `datapacks` folder:
   * Server: `<server>/world/datapacks/`
   * Singleplayer/LAN (CurseForge): right-click the modpack → Open Folder → `saves/<world>/datapacks/`
3. Run `/reload`, or restart. `/datapack list` should show `file/VanillaVehicles.zip`.

## Ready-made server

Download `dist/ServerPack.zip`, unzip it, add a 1.21.x `server.jar`, and run `start.bat` / `start.sh`. The data pack is already installed. See `server-pack/README.txt`.

## Use

* `/trigger vehicle` opens the menu (works for everyone, no op needed). `/trigger vehicle set <number>` spawns a vehicle where you stand. `/trigger vehicle set 99` removes yours. Each player can have one vehicle at a time.
* Right-click a vehicle to get in. Shift to get out (you get a parachute when leaving a jet).
* Ops: `/function jets:spawn_all` lines up everything (or `spawn_all_jets`, `spawn_all_cars`, `spawn_all_tanks`); `/function jets:remove_all` removes everything.

### Controls, Minecraft 1.21.2 and newer

| | Jets | Cars | Tanks |
|---|---|---|---|
| Mouse | steer | look around | aim turret |
| W / S | throttle up / down | gas / brake and reverse | forward / reverse |
| A / D | barrel roll | steer | turn hull |
| Space | afterburner | handbrake | brake |
| Left-click | – | – | fire main gun |

### Controls, Minecraft 1.21 / 1.21.1

These versions can't read movement keys, so the hotbar works as the controls:
* **Jets:** mouse steers; slots 1-5 set throttle 0-100%, slot 6 is afterburner, slots 7/8 do a barrel roll left/right, slot 9 holds the current throttle.
* **Cars and tanks:** the vehicle turns toward where you look; slot 1 is brake, slots 2-4 drive slow/medium/fast, slot 5 is reverse, slots 6-9 coast. On a tank, left-click fires.

## Gameplay notes

* **Jets:** to take off, go full throttle, pass the takeoff speed shown on the HUD, then look up. Land slow and shallow. Stalling drops the nose. Hitting blocks fast is a crash.
* **Cars and tanks:** climb 1-block steps, fall off ledges, stop at walls, and hurt mobs and players they hit at speed. They sink and drive along the bottom in water, and so does the driver.
* **Tank gun:** shells fly up to 200 blocks, explode on impact, and damage nearby entities and vehicles. No blocks are ever broken.
* **Vehicle health:** jets have 80, cars 60, tanks 300. A shell does 100 and hard crashes into walls do some. At 0 the vehicle explodes.

## Settings (ops)

```
/data modify storage jets:cfg allow_trigger set value 0b   # only ops can spawn vehicles
/data modify storage jets:cfg crash_damage set value 4     # damage to the driver when a vehicle is destroyed (default 10)
/data modify storage jets:cfg shell_damage set value 10    # tank shell damage to entities (default 16)
```

Uninstall: `/function jets:uninstall`, delete the zip, `/reload`.

## Development

```
python3 tools/build.py      # models/*.json -> build/VanillaVehicles + dist/VanillaVehicles.zip
python3 tools/check.py      # static checks: function references, macros, objectives, text JSON
python3 tools/jetlib.py models/<id>.json previews/<id>.png [roll] [turret_yaw]   # validate + render a model
```

* `models/` holds one JSON file per vehicle. The schema is documented at the top of `tools/jetlib.py`.
* `docs/factcheck.md` and `docs/research.md` record the Minecraft behaviour the engine relies on.
* Not yet tested in-game. The open questions are listed in `docs/research.md`: how smooth riding a teleported vehicle feels on 1.21.2+, whether key input registers while seated, and the exact seat height.
