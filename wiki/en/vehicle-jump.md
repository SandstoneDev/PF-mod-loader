# Vehicle jump

**Language:** English · [Русский](../ru/vehicle-jump.md)

[Home](README.md) · [Target lock](targeting.md) · [Takedown](takedown.md) · [Missions](missions.md) · [Mod system](mod-system.md)

Reviewed: public snapshot 2026-12-15. Basis: static analysis of the USA game executable and observations in PPSSPP (City02, Freeway04, Snow06); the mechanic was not tested on PSP. [S-VEHJUMP](sources.md#s-vehjump), [S-JUMPANY](sources.md#s-jumpany), [S-GLPSP65](sources.md#s-glpsp65).

Compatibility: the first Pursuit Force, USA UCUS98640, ELF SHA256 `a21871faf40b3b47fa4c1d1c6c25fb1b6f10df2be9b6e18488d9facd9fb5890e`, VA addresses from 0.

Reference for the native jump of the hero and enemies from vehicle to vehicle: target choice, landing points, states, trajectory, failures. Level labels: static analysis, PPSSPP. Where the text says "hypothesis", it is not tested.

## Summary

- The game does not look for "the nearest vehicles": around the hero there are 8 sectors of 45°, each holds at most one vehicle. A new target must pass strict thresholds, an already taken one is kept by soft ones. Static analysis.
- The range comes from the game mode. Only a story mission gives one (3.8 m for a new target); the Default (free roam), Race and TimeTrial modes answer 0, and there are no jumps there at all. Static analysis.
- The seat is chosen from the landing points of the vehicle class. Static analysis, PPSSPP.
- The flight is an interpolation between the start and the current seat point on the target. A miss is impossible; the arc exists only in the animation. Static analysis, PPSSPP.
- During the flight the jumper is invulnerable and cannot be targeted. A target that explodes during the flight kills him on landing. Static analysis; the invulnerability flags are visible in PPSSPP.

## Player target list

Player object `Player = *(0x21C5F0)`. The list is filled by `2752C` every frame (from the player update `EA514` through `E9AE0`).

| Player field | What |
|---|---|
| `+0x500 + 4·k` | vehicle in sector k = 0..7 (-1 none); sector: direction to the vehicle relative to the hero's "forward", step 45° (`23D24`) |
| `+0x520 + k` | "eligible": bit `0x20` of the vehicle flags `+0x58`, the mission script answer at spawn |
| `+0x528 + 4·k` | squared distance to the vehicle center |
| `+0x548` | selected slot |
| `+0x54C` | vehicle for boarding on foot through a door (slow, closer than 5 m), not a jump |

Check of one vehicle: `27B78`. Static analysis, constants read in the code.

| Condition | New target | Keeping a taken one |
|---|---|---|
| Range² from the game mode (mission default) | 14.44 (3.8 m) | 16.81 (4.1 m) |
| From a vehicle: landing point in the axes of the own vehicle, `x² + z²/4` less than range² | R to the side, 2R forward and back | same |
| Vehicle speed difference | less than 18 m/s | less than 22 m/s |
| Own speed | more than 4 m/s | more than 4 m/s |
| Heading match (dot product of the axes) | more than 0.95 | more than 0.90 |
| Target | not a helicopter (type 5), health `+0x64` more than 0, not exploded | same |

Boats (type 10) get range 36.0 and 40.96 (6 and 6.4 m). Bikes, helicopters and boats are not checked for heading. For trucks, buses and boats the rough circle to the center is wider (×6 instead of ×4). On foot: distance to the vehicle center less than R, vehicle speed within 4..18 m/s.

Choice among eligible slots (`249A4`): first the mission script priority, then a vehicle with a police driver, then with a gang driver, then the nearest one.

The game computes the side of a vehicle in `F8504(vehicle)`: it walks 12 seats (`+0x20`, 2 bytes each) and answers 1 for the player's own vehicle, 2 for a living police officer, 3 for a living gang member, 4 for a living character of faction 2 (in the choice order of `249A4` this is a civilian), 0 with no one alive. The first living non-gang occupant found answers, so a gang vehicle with a civilian in a seat before the gang member gives 4.

Vehicles exist only near the player. The spawn manager `1065C0..106910` keeps a spawn record while the horizontal distance to it is less than 150 m (`1065F4`, 22500); for helicopters (type 5) and type 14 the threshold is 500 m (`1065E0`), the near zone is 50 m (`106604`). Jump targets are taken only from the table of loaded vehicles (`0x215F38`, up to 64). Static analysis.

Button: bit `0x8` of the control word `+0x180` (Circle, press frame) while the HUD jump icon is visible (`Player+0x28`). Then the actor target `+0x134` = vehicle, `+0x138` = landing point.

## Range by game mode

The range is a virtual method of the mode object `*0x1E04E0` (slot `+0xA8`). Static analysis.

| Mode | Range² |
|---|---|
| Main (story mission) with a script | script slot `+0xB0`; default `60BC4` (14.44 / 16.81, boats 36 / 40.96). City02 uses the default value |
| Default (free roam), Race, TimeTrial, base | 0.0 |

So in free roam (the maps loaded by a mod also run in this mode) there is no jump, neither from a vehicle nor from the ground. A mod that needs the jump in free roam needs its own range.

## Vehicle seats and landing points

Vehicle class `*(0x216458[type])`: seats of 208 bytes, connections of 48 bytes. Vehicle types (from the table `0x1E12C8` and the model registry): 0 sports car, 1 bike, 2 truck, 3 jeep, 5 helicopter, 6 saloon, 7 SUV, 8 bus, 10 boat, 11..16 special mission vehicles.

Seat flags `+0x60` used by the jump. Static analysis.

| Flag | Role |
|---|---|
| `0x10` | jump point: the jump starts here; each seat has its own (the first connection to a seat with `0x10`) |
| `0x200000` | landing point for the hero and the police |
| `0x400000` | landing point for the gang |
| `0x40000` | platform on the body: after landing, PLATFORM |
| `0x80000` | several point variants on the platform |
| `0x100000` | at the landing point: a different set of jump clips |
| `0x40`, `0x80` | seat on the front or rear of the body: on landing the vehicle gets a push (hypothesis: suspension) |
| `0x2` | an attack on the driver builds up in this seat, then SHAKEOFF |

Example, saloon (type 6) in PPSSPP, City02: driver 0, passenger 1, gunners 2 and 3, hood 4 (`0x0600304E`), trunk 5 (`0x0600308E`), jump points 7..12 at the same places as 0..5, landing points 13 (front) and 14 (rear) with `0x600000`, doors 15..18. The saloon has no `0x40000` platforms; vans have them (Freeway04, seat `0x0604200A`).

Classes are built by code at every mission load (`58C30 → 31B10 → 1197C8`), there are no seat files. Type 4 is empty. Seat names are `VP_*` strings next to the class name, seat number = (offset of the name record - 0xA0) / 0xD0. Landing points by class (static):

| Type | Class | Landing points |
|---|---|---|
| 0 | Sports Car | P3, P4, BOSS_2 |
| 1 | Bike | P1, P2 |
| 2 | Truck | P3, P4, platform |
| 3 | Jeep | P3, P4 |
| 5 | Heli | GUN, BOSS |
| 6 | Saloon Car | P5, P6 (seats 13, 14) |
| 7 | SUV | P5, P6 |
| 8 | Bus | platform, platform edge |
| 9 | Limo | none, 0 connections |
| 10 | Boat | P3, P4 |
| 11 | ConsBus | none |
| 12 | MilitaryBossBoat | none |
| 13 | YakuzaBossTruck | none |
| 14 | boss helicopter | none |
| 15 | RescueJeep | RESCUE_LAND |
| 16 | SecurityTruck | P3, P4, platform |

A jump onto the five boss classes (types 9, 11, 12, 13, 14) is impossible by the class data; removing the script veto does not help. Connection clips come from the animation group of the type (`3DB2C → 20530(type) → 0x215E38[0x1DFCD0[type]]`), and the Limo group has no landing clips.

The script veto on seats (script slot `+0xA8`) is overridden by 16 missions, but only three forbid seats: Freeway06 (`A64D4`, all seats of the critical vehicle), Coastal03 (`788C4`, one vehicle until phase 9), Snow06 (`B99E8`, one seat). The others answer 1. Elite01 has no script: no jumps. [S-JUMPANY](sources.md#s-jumpany).

Point choice (`22F34`): the jumper position in the axes of the target vehicle, the nearest landing point of his side; a point fits if it and the seat its connection leads to are free and the mission script has not taken the seat. Otherwise the second nearest.

## State order

States: 7 DRIVING_CAR, 10 VEHICLE_MOVE, 11 VEHICLE_JUMP, 12 VEHICLE_JUMP_WAIT. Clip time is in frames at 30 fps; the game logic runs at this step.

Hero jump in PPSSPP, City02, frames from the Circle press:

| Frame | What |
|---|---|
| 0 | VEHICLE_MOVE: from the own seat to the jump point |
| 16 | VEHICLE_JUMP: takeoff |
| 38 | landing on the target landing point |
| 39..60 | VEHICLE_MOVE from the landing point to a body seat (trunk), DRIVING_CAR |
| 61..92 | VEHICLE_MOVE to the wheel, DRIVING_CAR at the wheel |

If the target driver is a civilian, a police officer or dead, the hero moves to the wheel by himself, and the seat capture clip throws the driver out. If the driver is a living gang member, the hero stays on the body, builds up an attack and enters SHAKEOFF (static analysis, not observed in PPSSPP).

VEHICLE_JUMP phases `+0x148`: 1 failure (back to the own seat), 2 run-up on foot (OnFoot clip 104), 3 first flight frame, 4 flight. The flight clip is from the Male1_Jump group, number `+0x130`: jump side 0..3 in 90° steps, plus 4 if the target seat faces against the hero, plus 8 for points with `0x100000`.

VEHICLE_JUMP_WAIT (12) is enabled only by the mission script (`7A2BC`): the AI waits on the jump point until the target is ready, or returns to its seat (message 23).

## Trajectory

Static analysis of `3C2B0`, tested in PPSSPP frame by frame.

- Fraction `s = (t - dt) / L`, clamped to 0..1; `t` is the jump clip time, `L` its length, `dt` the frame step.
- The start `+0x70` in the first flight frame equals the hero position; after that it moves by `v·dt` every frame, where `v` changes smoothly from the own vehicle speed to the target speed with weight `1 - (1 - s)²`.
- The seat point on the target is recomputed every frame from the current target matrix.
- Hero position = `start + (point - start)·s`, on all three axes. The arc height exists only in the animation.

PPSSPP, jump onto a saloon at 34 m/s: clip length 22 frames (0.73 s), the start moved by 1.03..1.13 m per frame, the position in each of the 21 flight frames matched the formula.

Player camera: smooth transition of 0.25 s at takeoff and at landing, 0.6 s to the jump point. There is no slow motion.

## Failure, explosion, invulnerability

- There is no miss: at the end `s = 1`, the hero is at the target seat point.
- During the flight the flags "can be hurt" (`+0x140 & 0x80000000`) and "can be targeted" (`+0x144 & 0x40000`) are cleared. PPSSPP: in flight `+0x140 = 0x02040000`.
- Vehicle bit `+0x58 & 0x8` means "exploded": it is set at spawn without health and in the vehicle update by a 7 s timer (3.5 s for helicopters), together with the explosion call; hypothesis: a burning timer. If the target exploded during the flight, the hero dies on landing. Such vehicles do not get into the target list.
- A target that became inactive is not checked during the flight.
- Full Justice meter and a target with only gang members: shooting is possible during the flight.

## Enemies and boarding

An enemy jumps through the same chain, only the target source differs. Static analysis; a live jump of a gang member onto a van was observed in PPSSPP in Freeway04.

- The target is set by the AI brain `*(0x216060) + 416·actor+0x18C`: byte `+0xAE` order, `+0xA4` vehicle, `+0xA0` seat. The brain in a vehicle (`17D18`, `17F78`) moves the order to `+0x134/+0x138` and sets the jump bit `+0xC4 = 8`.
- The decision is made by the AI combat in a vehicle `DBF8`: check `7270` (the same conditions as for the hero, but with the soft keeping thresholds: 4.1 m, 22 m/s, 0.90), a threshold from the AI record `+0xD0` against a random number.
- Mission scripts give the same order themselves (`9B738`, `7D078`, `7A2BC`).
- A gang member lands on `0x400000` points; on the saloon they are shared with the hero.
- After landing: the `0x40000` platform gives PLATFORM, a seat with `0x2` builds up an attack on the driver and gives SHAKEOFF. In Freeway04 the script killed the van driver and moved the gang member to the wheel, without a fight.
- Your own AI can be sent into a jump by writing three brain fields. The script veto on landing points applies.

## What mods change

Settings of the bundled mods game-limits and vehicle-exit (`mod.ini` fields, MOD SETTINGS page). Range, landing points and trajectory stay native unless stated otherwise.

### game-limits

- `jump-any-vehicle` removes two script vetoes: "can jump from the own vehicle" and "vehicle is eligible" (bit `+0x520 + k`). The `27B78` thresholds stay native.
- `jump-range` and `jump-zone-pct` (25..4000 %, default 100). If the mode answers range 0 (free roam, Race, TimeTrial), the script value `60BC4` is taken, then multiplied by the percentage. The calls to `569F8` at `27CC0` (new target) and `27D04` (taken one) go to a mod stub that returns the native range² multiplied by the square of the fraction. Five `27B78` thresholds are removed: new target heading `27CC8` (0.95) and keeping heading `27D0C` (0.90), speed difference `27CDC` (18 m/s) and `27D20` (22 m/s), own speed `27FE8` (4 m/s). The rough circle, the free landing point and the script veto stay native. The 4000 % limit was chosen from the spawn: 152 m to the side, 304 m forward, and there are no ground vehicles beyond 150 m. The flight to a far target stays an interpolation over 22 frames, at 150 m this is about 200 m/s; there are apparently no collisions with the world during the flight (hypothesis).
- The zone and the removed thresholds apply only to the hero: the mod compares the jumper (`$s2` in `27B78`) with the hero, other jumpers keep the native values. Reason: if they are widened for everyone, an enemy jumps onto the hero's vehicle earlier than the script expects. In Snow06 the script holds `script+0x7C = -1` at this time (`B79D4`, `BA584`), and the veto `B99E8` does not check -1 and reads the record tag15[-1] through `102B28`: the game crashes. In the native game `B99E8` is called constantly (`5699C` from `22F34`) without a crash. With the hero-only limit Snow06 passes in PPSSPP without a crash.
- `show-jump-zone` draws the jump zone under the HUD ([Game UI](ui.md)).
- `jump-no-traffic` checks the `27B78` answer at three calls in `2752C` (`276E8`, `279A8`, `27A34`): a vehicle without a script choice, not a chase target and with side 0 or 4 counts as traffic, and the sector goes to the next vehicle.

Level: static analysis and mod code tests; a jump beyond 400 % and `jump-no-traffic` were not tested in the emulator. [S-GLPSP65](sources.md#s-glpsp65).

### vehicle-exit

- Jump from the ground: after leaving a vehicle, a vehicle of any speed goes into the slots, the range is native (3.8 m from the vehicle center). After the exit the mod waits up to 45 frames for the abandoned vehicle to get into the slots.
- `jump-helicopter` removes the type 5 ban in `27B78` (location `27C88`). A jump onto a helicopter works in PPSSPP (states 7 → 10 → 11 → 13, landing on GUN_LAND).
- `jump-any-seat` removes the script veto on seats (`231C0`, `2320C`).
- `boss-landing` gives the limo (type 9) the saloon class and clip group for the duration of the mission: at the end of CharactersInit the mod writes `0x216458[9] = 0x216458[6]` and sets the type 9 word in the group table `0x1DFCF4` = the type 6 word (`0x1DFCE8`); before unloading and at the start of each CharactersInit it restores the native ones. The seat numbers P1..P6 and BOSS of Saloon and Limo match; the limo passengers then sit at the saloon seat coordinates (hypothesis). In City07 the script forbids the limo target, so `jump-any-vehicle` from game-limits is also needed. Landing on the limo was not tested in the emulator.

Exit from a helicopter. The native game does not let the player out of the gunner seat: Triangle and Circle do nothing. A native exit by jumping through GUN_JUMP exists (seat 3 VP_HELI_GUN has a connection to GUN_JUMP), but the jump target is written only with `+0x140 & 0x80000`, and entering state 13 does not set this bit. If the bit is set, the target is written (`+0x134`, `+0x138`, connection GUN → GUN_JUMP in `+0x13C`), but `2E124` sends a VEHICLE_MOVE transition (`+0x214 = 3`), and the VEHICLE_WEAPON state in the transition table `0x1DF5F0` has only "+PLATFORM": the jump out does not start. The mod cannot catch the native request (message 3 from `2E124`): in one call of the character update `263E8` it is written by `266AC`/`2E124` and cleared by `26904`.

So vehicle-exit itself lets the hero out of a helicopter he jumped into (the mod does not touch the native gunner at the start of a mission). When the hero jumps into a helicopter, it sets bit `0x80000` in `+0x140`. On Circle with a fresh target it writes `+0x210 = 10` and `+0x214 = 0x1E` (PREVIOUS_STATE) in advance, as well as `+0x218 = 0` and bit `0x2000` in `+0x58` of the target; the native `2E2A8` then does not write its own request. PPSSPP, City02: states 13 → 10 → 11 → 10 → 7, landing in the target vehicle. Snow03 and Freeway06 start with the player as a gunner in a helicopter; in Snow03 the mod does not interfere. Not tested: Circle without a target, the exit clip number, Freeway06. While the modal hint "Hold R to FIRE" is open, the world is paused, and the first START only closes it. [S-JUMPANY](sources.md#s-jumpany).

## Tested in PPSSPP

City02, mission started by autostart, strict memory checks, only input, breakpoints and memory reads:

- jump onto a civilian saloon and back onto the own vehicle: states, frames, seats;
- the trajectory formula over 21 flight frames;
- saloon seats and connections;
- after leaving the vehicle, the own vehicle at 1.66 m and immediately in a slot.

Not observed: SHAKEOFF after a hero jump, a jump onto an exploded target.

## Open questions

- Where the start of a jump on foot (from the ground) comes from: the start record was found only for a jump from a vehicle.
- Who throws whom off in SHAKEOFF after a jump onto a gang vehicle.
- What the landing pushes do to the vehicle (`105BD0`, `F8EC8`, `F8EA4`).
- Which vehicles have body kind 4 (method table `0x1E84C0`, all speeds 0); vehicle-exit does not accept them.
- Why on PSP after an exit the vehicle sometimes does not get into the slots within 45 frames (in PPSSPP it does immediately).
