# Target lock

**Language:** English · [Русский](../ru/targeting.md)

[Home](README.md) · [Vehicle jump](vehicle-jump.md) · [Takedown](takedown.md) · [Game UI](ui.md) · [Mod system](mod-system.md)

Reviewed: public snapshot 2026-12-15. Basis: static analysis of the USA game executable, mod code tests and observations in PPSSPP (City02, Freeway01); not tested on PSP. [S-FREESHOOT47](sources.md#s-freeshoot47), [S-TGTRANGE](sources.md#s-tgtrange), [S-TGTRANGE-MOD](sources.md#s-tgtrange-mod), [S-GLPSP65](sources.md#s-glpsp65), [S-VXFREEAIM](sources.md#s-vxfreeaim), [S-VXJUSTICE](sources.md#s-vxjustice).

Compatibility: the first Pursuit Force, USA UCUS98640, ELF SHA256 `a21871faf40b3b47fa4c1d1c6c25fb1b6f10df2be9b6e18488d9facd9fb5890e`, VA addresses from 0.

Reference for the player target lock, weapon range and shooting on foot, and for what the bundled mods game-limits and vehicle-exit change in them.

## Target lock

One mechanism works for the player on foot and in a vehicle. Static analysis, partly confirmed in PPSSPP.

| Step | Where | What it does |
|---|---|---|
| Input | EAA68 | R held: bit `0x4` in `Character+0x180` (lock and fire), R pressed: `0x1`; L held: `0x2`, L pressed: `0x80` (switch target). A weapon slot `Character+0x1F4` is required |
| Enable | EB9F4 | with bits 1, 2, 4 sets `0x4000` in `Character+0x140`; clears it if there is no selected target |
| List | EC4A8 | rebuilds `Player+0xD0` (Player `*0x21C5F0`): up to 32 entries by distance, entries from `+0x30`, 32 bytes each, id `+0x40`, kind `+0x44` (1 character, 2 vehicle) |
| Switch | EC6C4 | an L press moves the selected index `+4` in a cycle, the choice is kept by id |
| Character target | E992C, 22D70 | the selected entry becomes the target `Character+0x1B4` (kind `+0x1C0`); without a choice, on foot the nearest hostile character is taken |

## Which vehicles the game offers

A vehicle gets into the list only after the checks 2342C (called from EBED0) and EB73C:

| Check | Meaning | `shoot-any-vehicle` |
|---|---|---|
| 23480, mode slot +0x80 (script +0x98) | the mission script forbids the target by the flags of the spawn record `+0x9C` | removed |
| 235F4, 23C14 | the driver must be an AI of faction 3 (gangs) | removed |
| EB7AC, 23BB8 in EB73C | a driver of faction 2 (traffic) is not added | removed |
| health, own vehicle, jump target, landing point, range, cone | physical conditions | kept |
| EBF6C in EBED0, F847C | the vehicle has a driver; empty ones are not offered | removed |
| 23490 | vehicles are not offered at all to the player on foot | kept |

Faction: `*(0x216038 + 272 * type + 0x20)`. In PPSSPP on City02: story types 0..18 have faction 3, police 1, traffic drivers (types 20..54) faction 2. So without a mod only vehicles with a gang member at the wheel can be locked.

Damage to a vehicle (F87C8) is multiplied by the factor `+0x68`, set by mission scripts. Mods do not change it, so phase invulnerability is kept.

## Range and zone shape

Static analysis and measurements in PPSSPP on City02. [S-TGTRANGE](sources.md#s-tgtrange).

There is no separate lock-on range. The lock, the bullet flight and some AI decisions use one number: the range of the weapon mode, returned by 132D0C.

| What | Where | Value |
|---|---|---|
| Weapon instance | `*0x21CB98 + 320 * Character+0x1F4` (135F08) | 24 instances for all characters; slot < 0: no weapon, range 0 |
| Description | `inst+0xFC`, table `*0x21663C` of 96 bytes each, count `*0x216640` | name `+0x10`, kind `+0x34`, modes `+0x50` and `+0x54` (the second with bit `0x200` in `inst+0xD4`); each mission has its own table |
| Range | `mode+4`, float | with bit `0x20000` in `inst+0xD4` it is multiplied by 0.6 |
| Other mode fields | E410C, F87C8, 41AA8, E41D8 | `+8` projectile type, `+0x10` damage, `+0x1C` pause between shots, `+0x28` bullet speed; `+0` is not read in the analyzed lock and bullet code, its purpose is unknown |

Values in City02 (PPSSPP): player Handgun 50, AP_SMG 45, SemiShotgun 40, HeliGun 200.

Zone shape. The game compares the square of the full 3D distance from the player `Character+0x30` to the target (`vdot.t`), so height is not limited separately.

| Target | Where | Conditions |
|---|---|---|
| Vehicle | EBED0 → 2342C (23624..23650) | distance less than the range; on foot also a cone: the direction from the camera to the vehicle with a dot product with the camera direction `> 0.707` (EBFD4), camera `*0x216910`, forward `+0x60`, position `+0x80` |
| Character | EBC6C → 280C4 | the same distance; on foot against a character on foot also the line of sight 16D5B4 and the same cone |

From a vehicle there is no cone: the zone is a sphere in all directions. On foot a 45° cone from the camera is added to the sphere (vehicles are not offered on foot at all, see above). There are no separate radius rules for helicopters, vehicles and enemies on foot. The list entry `+0x48` stores the squared distance.

The bullet is limited by the same number: normal bullets (types 0, 1, 3, 16; E410C → E41D8) accumulate the traveled path in `shot+0x88` and die at E450C..E4520 when the path exceeds `mode+4`. Rockets and grenades (types 4, 5, 8, 10, 11) die by time (E6A4C). So raising only the lock radius would give targets that the player's bullets do not reach. 132D0C is also read by beam weapons (132D78) and the AI (vehicles 5F840 and six more similar functions, characters D530, 11F50, 14510, 15A3C, 162B4); the weapon description is shared by everyone who holds the same weapon.

Two more native damage checks compare the bullet path `shot+0x88` with the native weapon range `mode+4`: `E8C24` in `E8AEC` (bullet against a vehicle) and `E9054` in `E8FFC` (bullet and hit without a projectile against a character). Against a character in another vehicle the game fires without a projectile: `41AA8` builds the shot on the stack and calls `E8FFC` in `42264`, the path equals the distance to the target, and the shooter field `+0x90` stays stack garbage. [S-GLPSP65](sources.md#s-glpsp65).

PPSSPP, City02, two runs of 33 and 50 measurements: for targets in the list the root of `+0x48` is at most 49.69, vehicles outside the list are farther than 52.5 (one at 49.78 by the measurement of a script that reads positions after the rebuild frame and differs from the game by about 0.5). The boundary matches the handgun range 50. The game does not draw the zone.

## game-limits mod: shooting and range

Settings fields (MOD SETTINGS, `mod.ini` schema 4): `shoot-any-vehicle`, `target-range`, `range-pct`, `show-target-zone`, `instant-kill`. All are off by default, `range-pct` is 100. Code words are switched between frames with a check of the neighboring words; turning off restores the original words.

### Shooting at any vehicle (`shoot-any-vehicle`)

Four code words: 23480 and 235F4 to `ori v0,zero,1`, EB7AC to `move v0,zero`, the EBF6C branch to `nop`. No hooks. The checks marked in the table above are removed; the physical conditions are kept.

PPSSPP: without the mod the list is empty (the script allowed, the faction forbade); with the mod traffic vehicles are locked, L switches targets, the health of the selected vehicles decreases under fire; the mod is active after a restart and in Freeway01; turning it off restores the original words and the behavior without the mod. The game gives a vehicle abandoned after a jump to a police officer; with the mod it is in the list and is selected with L. Not tested: an empty vehicle near the player in a vehicle (the game immediately takes an abandoned one with a police officer, and on foot vehicles are not offered at all), a target with a script flag, the other missions, on foot.

### Lock-on range (`target-range`, `range-pct`)

`range-pct` 25..400 (100 = native game) multiplies the lock-on range and the bullet flight of the player only. The 132D0C calls at EBCB8 and EBF34 go to a stub that returns the native range × k; the pair E450C/E4510 becomes a stub call and a nop: the bullet path is compared with range × k if `shot+0x90` equals the player shooter word. Weapon data, AI and enemy bullets do not change. [S-TGTRANGE-MOD](sources.md#s-tgtrange-mod).

The damage checks `E8C24` and `E9054` for a player shot also get the range multiplied by the percentage (at least 1). For a hit without a projectile, `42264` has a bridge that writes the shooter word the same way as `E5870`. Not covered: rockets, grenades and a hit against a character in the own vehicle (`DFDC4`).

PPSSPP: at 100 % the list boundary is as without the mod (up to 49.2 m in the list, from 53.8 m outside); at 300 % the list has targets up to 150 m, the player's bullets fly up to 147 m. Observation: at 108..126 m the bullets passed 11..25 m from the target; probably the bullet gets the carrier speed, and there is no lead. The game unloads vehicles beyond about 135 m. Damage at long range after the damage check fix was not tested in the emulator.

`show-target-zone` draws the lock zone under the HUD ([Game UI](ui.md)): from a vehicle a circle with the range radius around the player, on foot a ±45° sector from the camera.

### One-shot kill (`instant-kill`)

Through the same damage check bridges the mod leaves the target with health 0.01 before the native damage of the player shot. Level: static analysis and mod code tests; not tested in the emulator. [S-GLPSP65](sources.md#s-glpsp65).

## Shooting on foot in the game

Static analysis. The character tick 263E8 calls 42534 (the "fire in this frame" decision by weapon type, bits `+0x180` and flags `+0x140`) and passes the result to the state update. ON_FOOT (state 1, update 359CC) calls 36A98: with the weapon raised (`+0x1A8 > 0`) the aim 28E54 turns the direction to the target and chooses the upper body pose 23E10, then the shot 41AA8 (ammo, sound, projectile E5870) and the recoil animation 207B4. ON_FOOT_AIM (state 2) is a separate pose triggered by message 25; player input does not enable it.

| Step | Where | What it does |
|---|---|---|
| Walk | 32A74 → 263E8 | every frame for all actors of the table `0x217FF0`; 263E8 calls 42534 first |
| Player input | EC8F4 → EA514 → EB9F4 | only for the player pool `*0x21C5F0`: the R bits in `Character+0x180` set `0x4000` in `+0x140` and reset the timer |
| Lowering | EBB18, EBBE0 | 3.0 after R is released the bit `0x4000` is cleared; if the selected target list index is `-1`, it is cleared at once (EBBE0) |
| Fire decision | 42534, check 42BB8 | a handgun-type weapon fires only with a target `Character+0x1B4 >= 0`, the weapon raised, bits `0x100` and `0x40000000` in `+0x140` and `0x2000` cleared |
| Direction | 28E54, 23E10 | with a target the aim direction `+0xD0` turns to the point `+0xC0`; without a target it does not change; the arm pose follows `+0xD0` |
| Shot | 41AA8, E5870, E41D8 | ammo, sound, effects; the bullet flies from the weapon matrix |

Traffic drivers also have the bit `0x40000000`, it does not mark the player. Camera: pointer `0x216910`, position `+0xA0`, look-at point `+0xB0`, forward vector `+0x60`. Result: without a mod, on foot you can shoot only at a locked target, because EBBE0 lowers the weapon and 42BB8 forbids firing.

## vehicle-exit mod: shooting on foot without a target

[S-VXFREEAIM](sources.md#s-vxfreeaim).

The words are set between frames with a check of the neighboring words and an error latch, and only while the player who left the vehicle is on foot with the mod on. In a vehicle, in a menu, in pause, in the tutorial box and after a world change the words are original.

| Word | Native | With the mod | Why |
|---|---|---|---|
| EBBE0 | `bne a0,s1,EBBF8` | `b EBBF8` | EB9F4 works only for the player, a simple branch is safe |
| 42BB8 | `bltz a3,42C00` | `jal` to the mod bridge | 42534 is shared by all actors, an actor check is needed |

Bridge: the delay slot 42BBC stays native; with a target, or if `s6` equals the player actor that the mod recorded before setting the words, it returns to 42BC0, otherwise to 42C00, that is the native "do not fire". The bridge uses only `$t8` and `$t9`, which 42534 does not read. The bridge address must be aligned and lie in the same 256 MB segment as the word 42BB8, otherwise the word is not set.

Direction without a target: while the words are set, there is no target, and R is pressed or the weapon is raised (`+0x1A8 > 0`), the mod writes the horizontal camera direction (look-at point minus position, normalized, `y = 0`) to `+0xD0`. Raising, cooldown, ammo, reload, sound and the bullet stay native. With a target the native lock works, and the mod does not touch `+0xD0`.

PPSSPP (City02): R without a target raises the weapon, ammo goes 18 → 0, reload happens, firing continues, `+0xD0` matches the camera in all 20 measurements. R with the stick: the player and the camera turn, `+0xD0` follows the camera. After release the native timer lowers the weapon. The bridge sends other actors without a target to 42C00; the AI spends no ammo without a target. Where the bullets hit was not measured.

After the exit the mod waits up to 45 frames for the abandoned vehicle to get into the native jump slots ([vehicle jump](vehicle-jump.md)); while the check runs, the on-foot boarding slot `0x54C` is held at -1. Any vehicle in a slot ends the check earlier. A window longer than 45 frames delays boarding on foot: on a map without a native on-foot radius Triangle does not find a vehicle for a few more seconds after the exit.

## Triangle in a vehicle: exit or Justice heal

[S-VXJUSTICE](sources.md#s-vxjustice).

### Native heal

Triangle button, logical 11. Function `0xE9404`, called by `0xEA514` (at address `0xEA600`). Trigger conditions:

- hero health `hero+0x120 > 0`;
- bit `0x10` in `hero+0x180`, set by `0xEAA68` from `byte_217EB8[11] & 1` (press in this frame);
- the meter is full: `0x46288` isFull, that is `!(value < max)` for the floats `0x217CE8` (value) and `0x217CEC` (maximum, 100).

The heal sets the hero HP to 1.0. If the hero is in or on a vehicle, the vehicle also gets HP 1.0. The meter is reset to zero. How the meter works: [Game UI](ui.md#justice).

### What vehicle-exit does

In a vehicle the mod takes Triangle for the exit and clears the bit of button 11 for the duration of the `0xE9404` call. The mod does not take Triangle if the hero is in a vehicle, no transition is running and the meter is full (`max > 0` and `!(value < max)`). The game gets the press: heal, no exit. Once per press, code 6 is written to the mod log (`feature:vehicle-exit`): `Triangle left to the game: Justice bar full (V of M), native heal, no Exit`.

- A meter of 0 out of 0 (a mission without Justice) does not count as full, the exit works.
- There is no race. A press with a full meter resets the edge detector. In the next frame the meter is already spent, Triangle is still held, but this is not a new edge, and the exit is not set.
- On foot nothing changes.

PPSSPP, City02: for the test the meter was filled by one debugger write of 100.0 to `0x217CE8` (this is test setup, not a check of meter filling). Triangle on a standing vehicle: meter 100 → 0, vehicle HP 0.999 → 1.0, no exit, the log line is present. With a meter that is not full, Triangle gives an exit. On foot, Triangle near a vehicle boards it.

After the meter fills, the game shows the tutorial box "FULL JUSTICE … Press START". It stops the player update, so automatic tests close it with the START button.
