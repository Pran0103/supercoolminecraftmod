# Fact-check: vehicle data pack, Java 1.21 – 1.21.11

1. **Pack formats: CONFIRMED.** 1.21/1.21.1=48, 1.21.2/1.21.3=57, 1.21.4=61, 1.21.5=71, 1.21.6=80, 1.21.7/1.21.8=81, 1.21.9/1.21.10=88 (88.0), 1.21.11=94 (94.1).
   Sources: misode/mcmeta `version.json` per tag (https://raw.githubusercontent.com/misode/mcmeta/1.21.11-data/version.json) and https://minecraft.wiki/w/Pack_format
   Rules since 25w31a/1.21.9 (https://minecraft.wiki/w/Java_Edition_25w31a, https://minecraft.wiki/w/Pack.mcmeta):
   - `min_format` and `max_format` are required. Each takes an int or `[major, minor]`. An int in `min_format` means minor 0. An int in `max_format` means any minor.
   - If the pack supports any data format below 82, `pack_format` and `supported_formats` are both required. Otherwise `supported_formats` must be left out.
   - Pre-1.21.9 versions ignore min/max_format and read pack_format plus supported_formats. Keep pack_format inside the supported_formats range, and keep supported_formats matching the min/max majors.
   - Working file:
   ```json
   {"pack":{"description":"Jets","pack_format":48,"supported_formats":[48,94],"min_format":48,"max_format":94}}
   ```
2. **Overlays: CONFIRMED, with one gotcha.** Each entry has `directory` (allowed chars a-z 0-9 _ - .) plus range fields. Since 1.21.9, `min_format` and `max_format` are required in every entry. If ANY overlay range includes a format below 82, then `formats` (an int, `[a,b]` or `{"min_inclusive":a,"max_inclusive":b}`) is required in ALL entries. If none does, `formats` must be left out. Entries are applied in list order. Source: https://minecraft.wiki/w/Pack.mcmeta
   Overlay for 1.21.2 and later:
   ```json
   "overlays":{"entries":[{"formats":[57,94],"min_format":57,"max_format":94,"directory":"ov_1_21_2"}]}
   ```
   (This goes inside the root object next to `"pack"`.)
3. **Player `input` sub-predicate: CONFIRMED, added in 24w36a (1.21.2).** On 1.21/1.21.1 it does not exist, so it must go in the 1.21.2+ overlay. Fields are optional booleans: forward, backward, left, right, jump, sneak, sprint.
   ```json
   {"condition":"minecraft:entity_properties","entity":"this","predicate":{"type_specific":{"type":"minecraft:player","input":{"forward":true}}}}
   ```
   Sources: https://minecraft.wiki/w/Java_Edition_24w36a, https://minecraft.wiki/w/Template:Nbt_inherit/conditions/entity/template
   - While riding: very likely works but UNCERTAIN, not tested in-game. Since 1.21.2 all movement input travels in the PlayerInput packet (https://javadocs.packetevents.com/com/github/retrooper/packetevents/wrapper/play/client/WrapperPlayClientSteerVehicle.html), and input-library packs such as https://github.com/mulverinex/player_input rely on it.
   - Caveat: sneak while riding also dismounts the player (see 12).
4. **`SelectedItemSlot`: CONFIRMED.** It is still a current Int tag (0-8). The 1.21.x player data history lists changes in 1.21.5 (equipment, respawn) and 1.21.9 (yaw/pitch), but no rename of this tag. `SelectedItem` is readable by `/data` but not saved. Source: https://minecraft.wiki/w/Player
5. **Folder names: CONFIRMED.** Since 1.21 (24w21a) they are `function`, `predicate`, `advancement`, `loot_table`, `item_modifier`, `recipe`, `structure`, `tags/function`. `tags/block` is also singular in 1.21: the vanilla 1.21 data has `data/minecraft/tags/block/air.json`. Sources: https://minecraft.wiki/w/Java_Edition_24w21a, mcmeta 1.21-data.
6. **`transformation` as 16 floats: CONFIRMED.** "a list of float numbers with 16 elements, describing a row-major" affine matrix. Only the decomposed form is saved. It is applied after the normal entity orientation, with the entity position as origin. Source: https://minecraft.wiki/w/Template:Nbt_inherit/display_entity/template
7. **Rotation with billboard `fixed` (the default): CONFIRMED.** Yaw/pitch apply because transformation is applied "after normal entity orientation".
   - `teleport_duration` interpolates BOTH position and rotation changes (23w31a), clamped to 0..59.
   - Caveats: interpolation is not applied while the display is itself riding something ("behavior while riding remains unchanged"). The wiki also advises teleport/interpolation durations of at least 1 on 1.21.5+ to avoid desync.
   - Sources: https://minecraft.wiki/w/Java_Edition_23w31a, https://minecraft.wiki/w/Display
8. **`/tp` of a vehicle with a player passenger: UNCERTAIN / buggy.**
   - Since 1.21.2, teleporting a PASSENGER dismounts it (MC-64265 fixed in 1.21.2, https://minecraft.wiki/w/Java_Edition_1.21.2). NEVER tp the player. Only tp the vehicle.
   - Teleporting the vehicle keeps the passenger mounted on the server. However, MC-260534 ("Entities cannot be teleported with a passenger") and its duplicate MC-273414 report this as flaky with player riders.
   - MC-277700 (1.21.2+): the client player "snaps back" when the mount is teleported.
   - Related, 1.21.4: MC-279782, a player is not teleported if dismounted in the same tick.
   - Sources: https://mojira.dev/MC-260534, https://bugs-legacy.mojang.com/browse/MC-277700
   - Recommendation: teleport the vehicle every tick in small steps, and test in-game on 1.21.1, 1.21.4 and 1.21.11.
9. **Macro numbers: CONFIRMED.** Numbers are inserted as plain text without the type suffix (since 1.20.2-pre1), rounded to at most 15 fraction digits. So a double gives `1.234`, not `1.234d`. Source: https://minecraft.wiki/w/Function_(Java_Edition)
   - Scientific notation: not stated on the wiki. The formatter is a DecimalFormat (this is from my memory of the code, not checked), so `0.0005` gives `0.0005`, and values below 1e-15 become `0`.
   - Watch for `-0` from negative values that round to zero.
10. **`%=`: CONFIRMED.** The wiki calls it the "positive remainder" (floor modulo), so the result is non-negative when the divisor is positive. A divisor of 0 makes the command fail. Source: https://minecraft.wiki/w/Commands/scoreboard
11. **Interaction entity: CONFIRMED.**
    - Right-click fires `player_interacted_with_entity` (left-click fires `player_hurt_entity`). Source: https://minecraft.wiki/w/Interaction
    - `conditions.entity` takes an entity predicate (or a list of loot conditions). Its `nbt` string field is still valid through 1.21.11 (the predicate format only changes in 26.2): `"entity":{"nbt":"{Tags:[\"jet_seat\"]}"}`. Not tested in-game. Source: https://minecraft.wiki/w/Predicate
    - `execute on target` from the interaction entity gives the last player who right-clicked. `on attacker` gives the last left-clicker, and it is never forgotten. Source: https://minecraft.wiki/w/Commands/execute
12. **Sneak dismount: CONFIRMED in practice, but the wiki wording is generic.** It says players "use the dismount control" (sneak) with no exception for non-living vehicles, so a player on an item_display dismounts on sneak in all of 1.21.x. Source: https://minecraft.wiki/w/Riding
    - No 1.21.x change found.
    - Nothing data-driven prevents it. Remount the player with `ride` if needed, but avoid dismount+tp in the same tick (MC-279782).
13. **`#minecraft:replaceable`: CONFIRMED.** It exists and contains air, cave_air, void_air, water, lava, short_grass, fern, dead_bush, seagrass, tall_seagrass, fire, soul_fire, snow, vine, glow_lichen, light, tall_grass, large_fern, structure_void, bubble_column, warped_roots, nether_sprouts, crimson_roots, hanging_roots. 1.21.11 adds bush, short_dry_grass, tall_dry_grass, resin_clump, leaf_litter.
    - It includes water and lava, so use `#minecraft:air` (air, void_air, cave_air) for "empty space" checks.
    - Source: https://raw.githubusercontent.com/misode/mcmeta/1.21.11-data/data/minecraft/tags/block/replaceable.json
14. **`minecraft:fly_into_wall`: CONFIRMED.** It is a valid damage type in 1.21.11 (message_id flyIntoWall, scaling when_caused_by_living_non_player, exhaustion 0). Usage: `damage @s 5 minecraft:fly_into_wall`. Source: https://raw.githubusercontent.com/misode/mcmeta/1.21.11-data/data/minecraft/damage_type/fly_into_wall.json
15. **Text components on 1.21.5+: CONFIRMED.**
    - Since 1.21.5, commands parse text components as SNBT. SNBT allows quoted keys, so `{"text":"x","color":"gold"}` and `{"score":{"name":"@s","objective":"obj"}}` still parse. (The quoted-keys point is from my knowledge of SNBT; the wiki page does not state it.)
    - Gotcha: since 1.21.5, `hoverEvent` is `hover_event` and `clickEvent` is `click_event`, and event inner fields were renamed too (e.g. open_url `value` became `url`, show_text `contents` became `text`). Avoid hover/click events, or put them in overlays.
    - Source: https://minecraft.wiki/w/Text_component_format
16. **Seat height: UNCERTAIN, from my memory of the code, not verified.**
    - Since 1.20.5, the player's vehicle attachment is about (0, 0.6, 0), and a zero-size vehicle's passenger attachment is at its origin. So the seated player's feet are about 0.6 blocks BELOW the item_display position, and the eyes (1.62 above the feet) are about +1.02 above the vehicle position.
    - Verify in-game, e.g. `/execute as @p at @s anchored eyes run summon marker ^ ^ ^` and compare with the vehicle's Y.
