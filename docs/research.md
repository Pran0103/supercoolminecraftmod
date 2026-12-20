# Vanilla vehicle research (data packs, no client mods) — target 1.21–1.21.11

Gathered 2026-12-20. Items marked **[verified]** were read from a primary source (Mojira, changelog, pack source code). Items marked **[community/unverified]** are common practice I could not confirm with a live source in this session. Test those in game before relying on them.

## 1. Existing vanilla vehicle packs

| Pack | Link | Versions | Build | Movement / input |
|---|---|---|---|---|
| Solar's Block Display Vehicles | https://modrinth.com/project/PUegSlAR · https://www.planetminecraft.com/data-pack/solar-s-block-display-vehicles/ | 1.20.1–1.21 | Any block_display model gets converted (`sbdv:make_car`). Model faces +X, with its origin at the driver seat and at ground level | You ride it "like a horse", so it most likely uses a hidden horse as the driven mount. Comments report parts lagging behind a fast horse and shaking. Trains run on buried minecart rails |
| BubbleVehicles (bbfh-dev) | https://modrinth.com/project/NKWnJrQQ · https://github.com/bbfh-dev/bubblevehicles | 1.16–1.20.4 | No resource pack. It has cars, bikes, helicopters, a **tank**, a tractor and an F1 car. Its `vehicle_entity` tag lists interaction, block/item/text_display, armor_stand and **llama** | **[verified, from source]** WASD comes from the CloudWolf trick: read the player's `Motion`, take `atan2(Motion x,z) + Rotation[0]`, and bucket the angle into forward/back/strafe. Seats use `ride … mount` plus interaction entities. The menu opens on sneak + right-click on the seat |
| Tank Data Pack (Dominexis) | https://www.planetminecraft.com/data-pack/tank-data-pack/ | 1.19.3 only, broken on newer versions | Needs Dom's Nexus, a Database library and a resource pack. A Paper "empty teams removed" bug breaks its control | Has a cannon and a turret. No technical write-up |
| Custom Vehicle Creator | https://www.planetminecraft.com/data-pack/custom-vehicle-creator-datapack/ | 2024 | Display entities | – |
| GoKarts | https://www.planetminecraft.com/data-pack/gokarts/ | – | – | – |
| Car Traffic Generator | https://modrinth.com/project/sttRLTaT | ≤1.21.4 | AI cars that despawn beyond a 100-block radius | – |
| WASD detection libs | https://modrinth.com/datapack/wasd-detection · https://github.com/miestrode/dwasd · https://modrinth.com/datapack/player_input | – | Pre-1.21.2 these used motion/rotation tricks. Use the native predicate instead (§3) | |

None of the packs I found documents a well-tested 1.21.2+ "ride item_display root, teleport every tick" design. There is no off-the-shelf engine to copy, so ours will be new ground.

## 2. Ground physics in commands [community/unverified patterns, standard practice]
- **Gravity / ground snap:** each tick, check the block under each wheel probe, e.g. `execute positioned ^0.9 ^ ^1.4 if block ~ ~-0.05 ~ #our:passable`. If every probe is in the air, add to a `vy` score and tp down by vy. Clamp at about 1.5 blocks per tick.
- **Steps, slabs and stairs:** probe a column at the front bumper: `^ ^ ^L` at y+0, y+0.5 and y+1.0.
  - If y+0 is solid and y+1 is passable (and the roof clearance check passes), lift by 0.5 or 1.0. Use 0.5 when `#minecraft:slabs[type=bottom]` or `#minecraft:stairs` is in front.
  - If y+1 is solid too, it's a **wall**: set speed to 0 (or bounce with speed *= -0.3) and cancel that tick's move.
  - Use a block tag `#our:passable` (air, cave_air, short_grass, flowers, snow layers, `#minecraft:replaceable`) so cars don't stop on grass.
- **Collision method:** test the *destination* before you teleport. Compute the next position with `positioned ^ ^ ^speed`, run the probes there, and teleport only if it's clear. 3–4 probes (front-left, front-right, front centre) are enough for a car. A tank needs about 6.
- **Pitch on slopes:** compare the front and rear ground heights and set `Rotation[1]` from `atan(dh/len)`, or approximate it in 5° steps. Set it on the root with tp's pitch argument.
- **Water:** `execute if block ~ ~ ~ water` means you're in water. Apply drag (speed *= 0.5), stop steering and let it float or sink. Tanks can ford: keep them driving if the water is ≤1 block deep.

## 3. Driver input in 1.21.2+ [verified that the predicate exists]
- 1.21.2 (24w36a) added `type_specific: {type:"player", input:{forward, backward, left, right, jump, sneak, sprint}}`, with each field an optional boolean. See the Yarn docs, https://maven.fabricmc.net/docs/yarn-1.21.4+build.8/net/minecraft/predicate/entity/InputPredicate.html, and https://minecraft.wiki/w/Predicate. Inline usage: `execute as @a[predicate=…]` or `if predicate {condition:"entity_properties",entity:"this",predicate:{type_specific:{type:"player",input:{forward:true}}}}`.
- The input is the raw key state from the client's input packet, not movement. It reports keys even when the player isn't moving, so it should work while riding a non-living item_display. **[community/unverified: test it on day one]**
- Watch out: **sneak dismounts** a non-steerable vehicle. Treat sneak as "exit", or re-`ride` if you want to forbid exiting. Jump and sprint are free for boost, fire or brake.
- In 26.x the wiki notes the entity predicate format was reworked again, so keep predicate JSON in one place.
- Older techniques: the CloudWolf Motion-angle trick above (fails while riding), a ridden horse/llama/pig read via its Motion (Solar's), `carrot_on_a_stick` with `minecraft.used:minecraft.carrot_on_a_stick` for right-click, and from 1.21.2 any item with a `consumable` component plus the `using_item` advancement.

## 4. Teleporting a ridden vehicle — Mojira status [verified]
- **MC-260534** (https://mojira.dev/MC-260534): /tp did not move an entity that had a passenger, through 1.21. Resolved Nov 2024. Its duplicate **MC-273414** notes that 1.21 made `/tp` carry ridden entities with their players.
- 1.21.2 changelog: fixed MC-64265 (teleporting a passenger now dismounts it) and MC-131215 (entities in boats couldn't be teleported). Consequence: **never tp the player or any passenger**. Only tp the root (or unridden parts).
- **MC-277700** (https://mojira.dev/MC-277700): the player "snaps back" when riding an item_display/armor_stand that is teleported. Seen from 1.21.2-rc1, not in 1.19.4–1.21.1. Closed as *awaiting response*, with no repro. The reporter's workarounds: re-order commands, or kill and replace the mount before the tp.
- **MC-278398** (https://mojira.dev/MC-278398), **open and confirmed** for 1.21.3–1.21.4+: if a ridden entity's position is changed with `/data` or `execute store … Pos` **and** then `/tp`, the server-side rider position desyncs. **Rule: move the root with `/tp` only, never by writing Pos/Motion via /data.**
- **MC-277629:** a text_display rider removes the mount's entity collision (dupe of MC-110748). This doesn't matter for us.
- **Smoothing [community/unverified]:** set `teleport_duration` (0–59) to 1–3 on the root and the parts, so the client interpolates between the per-tick tps. Pick one value for all entities so the parts don't drift. 1.21.2 also fixed display yaw wrap interpolation at ±180 (MC-270742, MC-276459).
- **Alternative that avoids per-part tp:** stack the block_display parts as **Passengers** of the root and place them with `transformation` offsets. They then move with the root for free (Solar's lag shows mob-mount approaches drift). Rotate them with `/rotate` (1.21.2+) or `transformation.left_rotation` and `interpolation_duration`. Test both approaches. Passengers can't be tp'd without dismounting.

## 5. Turret and gun [patterns standard; damage/explosion details per wiki]
- **Turret yaw:** players riding a non-living entity keep free head rotation. Copy the driver's `Rotation[0]` (clamp pitch to −10…+20) into the turret and barrel parts each tick. Lag it toward the target with a max deg/tick for "heavy turret" feel. The hull yaw comes from A/D.
- **Fire button:** use the `jump` input bit, or right-click with a carrot_on_a_stick or consumable item (scoreboard `used:` or a `using_item` advancement). Left-click on an interaction entity (`on attacker`) is awkward while seated, so avoid it. Add a reload cooldown score.
- **Shell (hitscan) raycast:** `execute positioned <muzzle> rotated <barrel yaw pitch> run function tank:ray`. In ray, step `^ ^ ^0.5`, decrement a step counter (max about 200 = 100 blocks) and stop if `!block ~ ~ ~ #our:passable`. Also stop if `entity @e[dx=0,…]` / `@e[distance=..1.2,tag=!this_vehicle]` hits something, then recurse with `positioned ^ ^ ^0.5`. Spawn a particle trail every few steps. For a visible slow shell, move an item_display projectile N blocks per tick and run a short raycast between its old and new positions.
- **Damage without breaking blocks:** use `/damage @e[distance=..4] 20 minecraft:explosion by @p[tag=driver]`, plus `particle explosion_emitter`, `playsound entity.generic.explode` and knockback via a `summon wind_charge`. Wind charges do knockback only and break no blocks. Avoid real TNT/fireballs unless you accept terrain damage. Fireball ExplosionPower honours `mobGriefing`, which is a global switch. Reference lib: https://modrinth.com/datapack/fake-explosion-lib. Ray-hit math lib: https://github.com/K-bai/Minecraft-Ray-Collision-Detector.

## 6. Steering and wheel animation
- I found no public pack documenting Ackermann-style steering.
- Practical model: `yaw += steer_rate * speed/maxspeed`, so the car can't turn while stopped and the direction inverts in reverse. Tanks get pivot steering (turning at speed 0 is allowed).
- **Wheels:** a separate block_display per wheel. Spin it with `transformation.left_rotation` about the local X axis plus `interpolation_duration:1` and `start_interpolation:0` each tick (angle += speed/radius). Front wheels also get ±25° yaw while A/D is held.
- **Tank treads:** swap block textures or shift a sequence of thin displays.
