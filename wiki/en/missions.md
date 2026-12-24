# Missions and scripts

**Language:** English · [Русский](../ru/missions.md)

[Home](README.md) · [Engine map](engine-map.md) · [INP](inp.md) · [Formats](formats.md) · [Vehicle jump](vehicle-jump.md)

Compatibility: addresses, offsets and counters in this article (except the first sections about the registry and MSP) refer to USA UCUS98640 1.00, game ELF SHA256 `a21871faf40b3b47fa4c1d1c6c25fb1b6f10df2be9b6e18488d9facd9fb5890e`, ELF VA from 0 (in PPSSPP add `0x08804000`). The first sections (registry, MSP) rely on the EU corpus UCES00019 (ELF `2e327359…`); EU addresses below are always labelled "EU" and are mapped to USA as a function match, not as proof.

Reviewed: public snapshot 2026-12-15 (static analysis, memory reads and breakpoints in PPSSPP on City02 and Freeway01; not tested on PSP). Levels: **ST** static, **EM** PPSSPP, **HYP** hypothesis, **0.04** function name from the prototype with symbols (code matched, meaning by name not verified). Sources: [S-MISSIONS](sources.md#s-missions), [S-SCRIPTS](sources.md#s-scripts), [S-MISSAPI](sources.md#s-missapi), [S-MISSAPI2](sources.md#s-missapi2), [S-MISSDATA](sources.md#s-missdata), [S-ENGINV](sources.md#s-enginv), [S-EUUSA](sources.md#s-euusa).

## What a mission is made of

`Missions.inp` sets the registry and parameters. Resource INP lists the required models and effects. Mission/Race/TimeTrial STF contains the resources of the matching mode. MSP contains placement tags and event data. Native `MissionCode_*` implements part of the behaviour.

The EU registry has 31 consecutive Mission records. The order of repeated pairs sets the ID; do not turn such a list into a dict. This is an observation of a specific corpus, not a limit of any modified version.

## What mission data contains

Level: ST, USA census (31 levels, 78 STF). [S-MISSDATA](sources.md#s-missdata).

**Levels and bundles.** Each level is a folder `Data/missionspp/<Level>/`. It holds the geometry `land.pspchunk` (stored in the PAK separately from the STF) and up to three STF: `Mission.stf` (31 levels: City01..07, Coastal01..06, Desert01..05, Elite01, Freeway01..06, Snow01..06), `Race.stf` (16), `TimeTrial.stf` (31). The STF format is described in [STF](stf.md). The common part of each bundle (38 files from `CommonMissionStuff.dat`: common INP, sound, vehicle animations, takedown cameras, 8 common effects) repeats in all 78 STF.

**What is specific to Mission.stf.** One `.msp` (spawns, triggers, AI, routes), its own `Resource.inp`, `Cutscene.inp`, `.psppve` vehicles of the level (2..15), `.chpsp` characters (4..12), animations, `.pspppprt` effects (19..45), engine sounds, `.pob` destructible objects (0..4), `LIGHTS.PLT`, and for some levels `LAND.PSPPVS`. Ranges are given over 31 levels. Snow06 has the only `.asp` (spline).

**INP files that a mission reads.**

| File | Where it is | What it sets | USA consumer |
|---|---|---|---|
| `Missions.inp` | `StaticData.stf`, ALL.PAK | list of `Mission` ×31 (order = mission ID), `DefaultMission` | `GameData::LoadMissionsFromIniFile 050128` |
| `GameData.inp` | same | `Mission_Directory`, `Generate_Traffic`, `Attract_Mode`, `Game_Mode` | `GameData::LoadFromIniFile 04FF54` |
| `Race.inp`, `TimeTrial.inp` in the root | same | list of tracks (`Route`) for the Race and TimeTrial modes | `050268`, `Mission_Handler::Initialise 0BC0B8` |
| `Resource.inp` in Mission.stf | one per level, all different | what to load: sections `Vehicles`, `CivilianVehicles`, `Characters`, `CivilianCharacters`, `Objects`, `Effects`, `AnimGroups`, `ExtraWeapons`; values are short resource names | `0BC0B8`, sections are read by `Character_Handler::PreLoad 032034`, `Vehicle_Handler::PreLoadVehiclesFromSection 102C98`, `Object_Handler::PreLoad 0BF11C`, `GameEffect::PreLoad 04B8FC` |
| `Race.inp`, `TimeTrial.inp` in a level | in Race.stf and TimeTrial.stf | resource list with the same schema as `Resource.inp` | same |
| `Cutscene.inp` | Mission.stf and Race.stf, 64 copies, 25 distinct trees | cutscene staging: actors, camera, shots | `CutScene_Handler::Load 136B88`, `CutScene::Create 13799C` |

Trap: the name `Race.inp` means two different things (the track list in the root and the resource list in a level). An effect that is not in the `Effects` section of its own `Resource.inp` does not start ([particles](particles.md)).

The keys `DefaultMode`, `DefaultVehicle`, `DisableGlobalAccel` exist in the `Missions.inp` file, but the strings of these keys are not in the USA ELF: the code does not read them [ST by string search]. Changing them and expecting an effect is useless.

Unknown: what the `DisableGlobalAccel` list of 32 level names does; why the root `Race.inp` contains 15 routes with 16 `Race.stf`, and the root `TimeTrial.inp` has one with 31 `TimeTrial.stf`.

## MSP

The header contains `MSP\0`, version 1, tag count and reserved. Then come tag records of 16 bytes: data offset, data size, tag ID, tag version. The internal structure depends on the tag.

Several placement tags have a count/offset sub-header and fixed records. This layout must not be applied to all tags: the exceptions are tag71 and tag36. The tool's mission editor gives a convenient view of selected data, but not a full scripting language. Reading MSP: `pflib/msp.py`.

USA tags. Level: ST, census of 31 USA `Mission.stf`. [S-ENGINV](sources.md#s-enginv), [S-MISSAPI](sources.md#s-missapi).

| Tag | Purpose | In how many of 31 Mission.stf |
|---|---|---|
| 15 | vehicles, record 160 bytes, pool `*0x215D98` | 31 |
| 17 | characters, record 80 bytes, pool `*0x215DF0` | 31 |
| 36 | AI templates, record 272 (0x110) bytes, pool `*0x216038` | 31 |
| 71 | road network and splines | 31 |
| 75 | mission splines: progress of the player, AI and tag84 thresholds is counted along them (see [Mission spline](#mission-spline-tag-75)) | 31 |
| 77 | mission markers | 31 |
| 84 | triggers, record 40 bytes | 26 |
| 34 | not decoded | 25 |
| 85 | not decoded | 19 |
| 74 | not decoded | 18 |
| 52 | effects | 13 |
| 76 | not decoded | 10 |
| 87 | takedown points | 10 |
| 23, 73 | not decoded (tag73 in ally convoys is linked to the tag71 spline) | 6 each |
| 18 | objects (`.pob`), record 80 bytes | 4 |

Required minimum in this corpus: tags 15, 17, 36, 71, 75, 77 are present in all 31 levels. Record counts in pools are record counts in the file, including reserve: tag17 from 207 to 268, tag36 from 227 to 287 (up to 30 live at once, see the [engine map](engine-map.md#subsystems-and-levers-for-mods)). Do not carry EU layouts and counters over to USA.

## Known tag84 discrepancy

In `pflib/msp.py` (`list_triggers`) the field +0x00 is named `action`. Analysis of Trigger_Handler (EU and then USA) shows otherwise: +0x00 is a threshold compared with the source progress, and the action type is at +0x10. The record layout and the check order are below. This is a static conclusion. When working with tag84, keep raw offsets and values; do not change a field based on the wrong name in the interface.

## tag84 triggers: record and actions

Level: ST, USA `Trigger_Handler::Update F72E4`; progress is the mission spline point number, ST; for the player EM. Function names 0.04. [S-MISSAPI](sources.md#s-missapi), [S-MISSAPI2](sources.md#s-missapi2), EU basis [S-SCRIPTS](sources.md#s-scripts).

Functions: `Trigger_Handler::Reset F71FC` (clears the fired flag on all records), `LoadTriggers F7240` (tag 84 version 1; records `*0x21C4E8`, count `*0x21C4EC`), `DestroyTriggers F72C4`, `Update F72E4` (every frame, after the mode update).

Record of 40 bytes:

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u32 | threshold; fires when the source progress is not less than the threshold (unsigned comparison) |
| +0x04 | u32 | target, index of a tag17 record |
| +0x08 | u32 | source, index of a tag17 record |
| +0x0C | u32 | not read (0 in data) |
| +0x10 | u32 | action; the code reacts only to 3 and 8 |
| +0x14 | float or u32 | action 3: value written into the target AI template at +0xF4. Action 8: helicopter substate |
| +0x18 | u8 or float | action 3: byte written into the template at +0x100 (the low byte is read). Action 8: float |
| +0x1C | u8 | action 8: message byte |
| +0x20 | u32 | action 8: message number (12..48 or -1 in data) |
| +0x24 | u8 | already fired; set to 1 before the action runs |

The high bytes of fields +0x18 and +0x1C contain garbage in the data; the code takes the byte it needs.

How the check works. Records that already fired are skipped. The source progress is taken like this: if the source character is controlled by AI (+0x34 of the tag17 record equals 1), it is a field of the live AI state record (array `*0x216060`, stride 0x1A0: +0x20 for DRIVE and GUARD, +0x58 for FLY), and if there is no live record, a field of the tag36 template (+0xE0 or +0xF0). If the source is not under AI, the progress is `Player_Handler::GetPlayerCurrentMissionPoint`, and +0x38 of the tag17 record is read as the player number. Negative progress or progress below the threshold changes nothing; otherwise the trigger is marked as fired and runs the action:

- action 3 writes +0x14 into the target template at +0xF4 and +0x18 at +0x100, but only if the template is currently in the DRIVE state (3);
- action 8 builds a message and calls `AI_Main::Fly_Message 11C6C` if the target has a live AI in the FLY state (8);
- any other value of +0x10 (0..2, 4..7, above 8) only disables the trigger.

Progress for all sources is measured on one scale: the number of the passed point of the active mission spline (tag 75), not a point of the AI's own route [ST]. For the player it is `player+0x24`, for live AI the fields `+0x20` (DRIVE, GUARD) and `+0x58` (FLY), for a template, while the record is not promoted, `+0xE0` and `+0xF0`. The scale is shared, so a threshold in the data can be compared with the player's position: one point every ~10.7 m. Triggers are checked in the frame before the player point is updated, so they use the previous frame's value [EM by frame order].

The value of +0x10 matches the AI state number of the target: 3 is a command to a driver, 8 is a message to a helicopter.

Helicopter substates for action 8 (field +0x14, 0.04 names by order and function sizes):

| +0x14 | Function | Name |
|---|---|---|
| 0 | `1070C` | Hover |
| 1 | `10714` | Chase |
| 2 | `10760` | ChaseAhead |
| 3 | `107AC` | Deploy |
| 4 | `107B4` | Flying |
| 5 | `107BC` | Pickup |

`Fly_Message` copies three fields from the record into the AI state (message number, byte, float) and, when the substate changes, calls the function from this table.

AI state numbers (table `0x1DEF28`, `AI_StateSystem::GetStateString 19C80`, 0.04 names): 0 UNKNOWN, 1 WAIT (named Sleep in the table), 2 PATROL, 3 DRIVE, 4 DEAD, 5 WAITDRIVE, 6 GUARD, 7 WAITFLY, 8 FLY, 9 TOVEHICLE, 10 ONFOOTWAIT, 11 ONFOOTATTACK, 12 a PATROL variant [HYP], 13 TRAFFIC_DRIVE, 14 FREE. Name strings in `19C80` exist only for 0..4, 13 (TRAFFIC_DRIVE) and 14 (FREE), so FREE = 14 [ST]. Numbers 5..12 are given by 0.04 and the state code.

USA census (all 31 `Mission.stf`, [S-MISSAPI](sources.md#s-missapi)): 259 triggers in 26 bundles (2 of them in Elite01, which has no script); Coastal01, Coastal02, Desert01, Snow01, Snow03 have no tag84. Action 3 occurs 238 times, action 8 21 times.

| Action | Source | Target | source = target | Count |
|---|---|---|---|---|
| 3 | AI DRIVE | AI DRIVE | yes | 194 |
| 3 | AI GUARD | AI GUARD | yes | 32 |
| 3 | AI DRIVE | AI DRIVE | no | 12 |
| 8 | AI DRIVE | AI FLY | no | 18 |
| 8 | player | AI FLY | no | 2 |
| 8 | AI FLY | AI FLY | yes | 1 |

A typical action 3 record: "when the vehicle reaches point N of the mission spline, set it a number in the range 110..146 at +0xF4 and byte 1 at +0x100". `+0xF4` is the driving speed: neutrals and friends pass it to the `CC7C` controller, and an enemy outside promotion with `+0x100 != 0` keeps it as a limit (`1BB0`). `+0x100` is a "hold the set speed" flag outside promotion [ST]. Units are mph according to the follow test below [EM]. The speed of an ally vehicle on the way is set by the engine controller (see [Allies](#allies-faction-1)). The 32 GUARD records change nothing while the template state stays GUARD (6), because action 3 writes only in the DRIVE state [ST by code; not tested in game]. Action 8 in data: ChaseAhead 15 times, Flying 5, Hover 1.

### Mission spline (tag 75)

Level: ST; for the player EM. [S-MISSAPI2](sources.md#s-missapi2).

Tag 75 version 1 is loaded by `55D8` inside `Mission_Handler::Initialise BC0B8` [EM by order]. It is an array of 12-byte records: `+0` id (bits 0..29) and flags (bits 30..31), `+4` point count, `+8` first point number. Array pointer `0x1DEEC8`, record count `0x1DEECC`, active spline index `0x1DEED8`. On load the record with id 0 and zero flags becomes active (`AI_Handler::FindMissionSpline 6694`); if there is none, record 0. A point is 24 bytes: X, Z, direction in X and Z, two more numbers are not read by this code.

The point number is found by the nearest point in the XZ plane; if the position has not yet passed the point along its direction, the previous one is taken (`18E30`). After that the number changes by at most 1 per frame, and after the last point comes 0 (`18E9C`). In the USA data the spline with id 0 contains 916..2445 points over 9.7..26.4 km, step ~10.7 m.

| Who | Field | Who writes |
|---|---|---|
| player | `player+0x24` (player is 0x600 bytes in `*0x21C5F0`) | `Player::UpdatePlayerPosition EA67C` every frame; full recalculation `ECAD0` → `EA7DC` |
| live AI | `+0x20` DRIVE, GUARD, DEAD; `+0x58` FLY | driving, guard and flight code (`AI_Main::Fly_Update 119CC`); recalculation `73E8` |
| tag36 template outside promotion | `+0xE0` DRIVE, GUARD; `+0xD0` DEAD; `+0xF0` FLY | AI code outside promotion; recalculation `7314` |

In PPSSPP `player+0x24` matched the number computed from the spline in memory (City02 and Freeway01) [EM].

A mission can change the active spline: six mission functions (among them City06 `6B720`) write a record index into `0x1DEED8`, then call `ECAD0(0)` and `AI_Handler::RecalculateAIMissionPoints 670C`. tag84 thresholds are compared with the progress on the spline that is active at the moment of the check. City06 has no record with id 0, and in Freeway05 the id 0 record is shorter than the thresholds of six of its triggers: both missions switch the spline themselves [ST].

## Can a new mission be written

Do not assume that replacing MSP or INP is enough for arbitrary new logic. Five of 31 Mission.stf have no tag84, and the native factory and state machines run part of the script. A missing tag84 does not mean there is no script. For new behaviour, first describe which part is data-driven, which part is native and which dependencies must be added.

Practical first step: change one supported position of an existing placement, keep the other fields and resources, and check loading, behaviour and the return to the original variant. A universal procedure for creating a new mission remains an open task. More about extending: [Mission data and code](#mission-data-and-code-how-to-extend).

## Road network and live entities

`pflib/msp.py` does not decode tag71 into nodes and edges. The general summary gives count/active values for it that look like offsets; they must not be used as an array size. The static road network is not the active route of the selected AI. [S-WORLDRE](sources.md#s-worldre).

Placement lists contain pool slots, including reserve records at the origin, and are not a list of live entities. A filter by the origin does not replace an activity check in the game. For links and trigger target keep the original index in the file: compacting a filtered list can break the correspondence. The trigger icon in the editor is placed at the position of the referenced character, not in a reconstructed trigger volume. Linking a record to a live vehicle or character needs a separate check of the consumer and the lifetime.

## Game mode and script

Level: ST; mode classes in City02 EM. [S-MISSAPI](sources.md#s-missapi).

### Game mode

The engine keeps a mode object `*0x1E04E0` (0x18 bytes, allocated on the heap). In it: +0x10 vptr, +0x14 pointer to the mission script (for Main) or a "control handed over" flag (for Default; in mode 3 it equals 1, it is not a pointer).

| Class | vtable | Constructor | When it is created (`*0x216078`) |
|---|---|---|---|
| GameMode (base, stubs) | `1E44E0` | none (destructor `55C7C` sets the base vptr) | not created by itself |
| GameMode_Main | `1E4730` | `57868` | 0 (Mission) |
| GameMode_Race | `1E4858` | `58460` | 1 |
| GameMode_TimeTrial | `1E49A8` | `588B8` | 2 |
| GameMode_Default | `1E4608` | `55C68` | outside the range 0..2 (mode 3, used by custom maps, ends up here) |

Tested in PPSSPP on City02 by memory reads: the mode object is Main, the script is at `+0x14` with vtable `1E4FB8`; in mode 3 (Default) the field `+0x14` equals 1 [EM].

The object is created by `55D30` from the state entry `F5BAC`. The same place sets the traffic byte `0x2160BD` (off unless cheat 17 is on), its mirror `0x1E2814` by cheat 12 and the callback `0x1DFD98 = 56618`.

Engine questions to the mode go through the `GameMode_Handler` wrappers (`55F20..56D24`): a wrapper reads `*0x1E04E0` and calls the mode slot; if there is no mode, it returns 0. Main forwards the question to the script. If there is no script (`+0x14 = 0`), Main answers 0, except "may shoot at the vehicle" (1), the phase count (1) and the animation event (-1); jump range 0.0 [ST]. Consequence for Elite01 in Mission mode: you cannot jump or aim, and the mission has no end, because only the script writes the result [ST, not tested in game]. tag84 triggers do not depend on the script and work in Elite01 [ST]. The wrappers `56B98`, `56BD0`, `56C08`, `56C7C`, `56CB4`, `56CEC` do not check that a mode exists; they must not be called outside the game [ST].

Answers of the base class and Default (when there is no script): `IsMissionCritical`, `IsOnRangeMarker` and one new vehicle question give 0; `PlayerCanTarget`, `PlayerCanJumpFrom`, `PlayerCanJumpTo`, `PlayerCanJumpToPosition`, `IsPlayerAllowedToShootVehicle` give 1; `GetJumpRange` 0.0; phase count 1; animation events -1. The jump radius 0.0 is passed on by `569F8` as the squared radius without replacement, so in mode 3, Race and TimeTrial the jump zone onto a vehicle is empty [ST]. Vehicle jump in detail: [vehicle jump](vehicle-jump.md).

### Script factory

`57868` (which is also the Main constructor) takes the mission number from the profile (`profile+0x14`, `profile = *0x1E04A4`), checks that it is below 30, and through the jump table `0x1D5B90` creates one of 30 `MissionCode_<Name>` classes: an object from the heap (`Heap::AllocAlign`, alignment 16), vtable at offset +0x44 of the object, pointer in `mode+0x14`. At the end the result byte `0x1E04AD` is cleared. For mission 30 (Elite01) and above no script is created, `mode+0x14 = 0`. Mission 30 cannot be selected from the career: no career case builds the name Elite01 [EM].

Differences from other versions (a match, not proof):

- In EU UCES00019 the factory `5B750` (USA pair `57868`, similarity 0.94) checks that the number is below 31 and for 30 creates `MissionCode_Default` (object 0x44 bytes); EU table `1CE5E0` (USA `1D5B90`). In USA the factory has no such class [ST on both ELFs].
- In EU the vptr is at +0x40 of the object, in USA at +0x44, and USA mission classes are 4 bytes or more larger (Freeway01: EU 0x9C, USA 0xA0; Snow03: EU 0x390, USA 0x3A0). Field offsets of specific missions do not carry over from EU to USA.
- In the 0.04 prototype: 21 concrete classes plus `MissionCode_Default`, `MissionCode_Elite01`, `MissionCode_POC`, vtable 224 bytes (27 slots). In USA there are 30 classes, vtable 0x150 bytes (41 slots plus an empty zero record).

USA classes (object, vtable, `Update`, number of tag84 triggers in the bundle). For four classes the EU vtables are matched with USA through a data table: Freeway01 `1E2040` → `1E6608`, Freeway02 `1E21A8` → `1E6758`, City01 `1E0588` → `1E4E68`, Snow03 `1E2B80` → `1E7088`.

| ID | Mission | Object | vtable | Update | tag84 |
|---|---|---|---|---|---|
| 0 | Freeway01 | 0xA0 | `1E6608` | `0964F0` | 2 |
| 1 | Freeway02 | 0xA0 | `1E6758` | `097580` | 27 |
| 2 | Freeway03 | 0x140 | `1E68A8` | `09AB90` | 2 |
| 3 | Freeway04 | 0x520 | `1E69F8` | `0A03D4` | 1 |
| 4 | Freeway05 | 0xE4 | `1E6B48` | `0A3CB4` | 6 |
| 5 | Freeway06 | 0x2E0 | `1E6C98` | `0A8044` | 7 |
| 6 | City01 | 0x84 | `1E4E68` | `06284C` | 49 |
| 7 | City02 | 0x90 | `1E4FB8` | `063D88` | 26 |
| 8 | City03 | 0xE8 | `1E5108` | `067788` | 1 |
| 9 | City04 | 0x80 | `1E5258` | `068538` | 2 |
| 10 | City05 | 0x100 | `1E53A8` | `06A548` | 1 |
| 11 | City06 | 0x108 | `1E54F8` | `06E858` | 24 |
| 12 | City07 | 0x9C | `1E5648` | `070664` | 18 |
| 13 | Desert01 | 0x2C0 | `1E5F78` | `087604` | 0 |
| 14 | Desert02 | 0xE0 | `1E60C8` | `08C208` | 17 |
| 15 | Desert03 | 0x148 | `1E6218` | `08D460` | 1 |
| 16 | Desert04 | 0x1A0 | `1E6368` | `091780` | 1 |
| 17 | Desert05 | 0x130 | `1E64B8` | `0949FC` | 9 |
| 18 | Coastal01 | 0x170 | `1E5798` | `073CB0` | 0 |
| 19 | Coastal02 | 0xC8 | `1E58E8` | `074AAC` | 0 |
| 20 | Coastal03 | 0x1F0 | `1E5A38` | `07B190` | 1 |
| 21 | Coastal04 | 0xEC | `1E5B88` | `07E590` | 2 |
| 22 | Coastal05 | 0xC8 | `1E5CD8` | `0813D4` | 9 |
| 23 | Coastal06 | 0x2CC0 | `1E5E28` | `085A8C` | 13 |
| 24 | Snow01 | 0x88 | `1E6DE8` | `0A8F28` | 0 |
| 25 | Snow02 | 0x340 | `1E6F38` | `0AAE14` | 4 |
| 26 | Snow03 | 0x3A0 | `1E7088` | `0B096C` | 0 |
| 27 | Snow04 | 0x210 | `1E71D8` | `0B21F4` | 2 |
| 28 | Snow05 | 0xF0 | `1E7328` | `0B69E8` | 7 |
| 29 | Snow06 | 0x140 | `1E7478` | `0BBC38` | 25 |
| 30 | Elite01 | none | none | none | 2 |

The code of all missions is in `0x61960..0xBBD90`, 1244 functions; the `MissionCode` base class starts at `0x5F17C`. Almost every class has methods for the initial phase, the phases, `HasMissionFailed`/`MissionFailed`, `Initialise`, `Destroy` and `Update` (order and sizes match 0.04 `MissionCode_City04`).

## Script vtable slots

Level: ST; the meaning of slots is marked. [S-MISSAPI](sources.md#s-missapi), [S-MISSAPI2](sources.md#s-missapi2).

vtable layout: a slot record is 8 bytes, a pair (s16 this offset, filler) and a function pointer. The slot function is at `vt + slot + 4`, where `vt = *(object+0x44)`, and this equals the object plus the offset from the record. For the mode it works the same way through `*(mode+0x10)`. Record 0 equals (0, 0), there is no RTTI in retail. Consequence for a mod: the pointer of slot `+0x28` (Update) is at `vt+0x2C`.

Two numbering rows: "mode slot" (vtable `1E4730` Main) and "script slot". The jump veto is mode +0x90 and script +0x90; the jump radius is mode +0xA8 and script +0xB0; the chase vehicle is mode +0x118 and script +0x148.

In the "Base" column, addresses `1CCxxx` are 8-byte stubs of the base class (return a constant value); "each has its own" means that every mission has its own function (some of them also return a constant value).

| Script slot | Name | Mode slot, wrapper | Arguments | Base, overrides | Level |
|---|---|---|---|---|---|
| +0x08 | Update_End | called from the script `Update` in state 1; the mode slot +0xE0 leads to its own `60CE8` (HYP) | (int result, bool final) | `061584`, not overridden | ST, 0.04 |
| +0x10 | IsMissionFailed | none (own methods) | () | `1CC88C`; City05, City07, Desert04 | 0.04 |
| +0x18 | Initialise | +0x10, `560F0` | (int -1) | base `60020`, each has its own | ST, 0.04 |
| +0x20 | Destroy | +0x18, `5612C` | () | base `602FC`, each has its own | ST, 0.04 |
| +0x28 | Update | +0x30, `564A8` | () | each has its own; then `MissionCode::Update 60328` | ST, 0.04 |
| +0x30 | empty (PostPhysicsUpdate in 0.04) | no call found | () | `1CC894`, empty in all 30 | 0.04 |
| +0x38 | PostPhysicsUpdate | +0x38, `56508` | () | `060658`; City05, City07, Desert04, Snow06 | ST |
| +0x40 | PostCameraUpdate | +0x40, `56544` | () | `1CC89C`; City03 | HYP |
| +0x48 | Reset | +0x20, `56438` | (int 1) | base `060660`; 21 missions | ST |
| +0x50 | Draw | +0x50, `56580` | () | `06079C`; City03 | ST |
| +0x58 | DrawOSDsAndText | +0x58, `565BC` | () | `060820`, not overridden | ST, 0.04 |
| +0x60 | DrawEndOfFrame | +0x60, `56618` | () | `1CC8A4`, not overridden | ST, 0.04 |
| +0x68 | base of enemy message line numbers | its own `61274` (mode +0x100, wrapper `56C44`) | () | each has its own, value 31..61 | ST |
| +0x70 | IsMissionCritical | +0x68, `56754` | (Vehicle_Global*) | `1CC8AC`; 28 missions | ST, 0.04 |
| +0x78 | IsOnRangeMarker | +0x70, `567A4` | (Vehicle_Global*, bool*) | each has its own, returns the marker colour | 0.04 |
| +0x80 | character marker on the radar | +0x78, `56800` | (Character_Global*, bool* blink) → ABGR colour or 0 | `060BBC` (0); 13 missions | ST |
| +0x88 | PlayerCanJumpTo | +0x98, `5694C` | (Vehicle_Global*) | each has its own | ST, 0.04 |
| +0x90 | PlayerCanJumpFrom (veto on a jump from the own vehicle) | +0x90, `568FC` | (Vehicle_Global*) | `1CC8BC`; 25 missions | ST, 0.04 |
| +0x98 | PlayerCanTarget | +0x80, `5685C` | (Vehicle_Global*) | `1CC8C4`; 23 missions | ST, 0.04 |
| +0xA0 | whether a character may be aimed at | +0x88, `568AC` | (Character_Global*) → bool | `1CC8CC` (1); own logic in Coastal03, Snow06 | ST |
| +0xA8 | PlayerCanJumpToPosition | +0xA0, `5699C` | (int seat, ...) | `1CC8D4`; 16 missions | ST, 0.04 |
| +0xB0 | GetJumpRange | +0xA8, `569F8` | (...) float | `060BC4`; Freeway04, Coastal02, Coastal03, Snow04, Snow06 | ST |
| +0xB8 | balance-loss threshold of a passenger in an open seat of a vehicle | +0xB0, `56A70` | (Character_Global*) → float | `060C60`: enemy in a vehicle 0.7, otherwise 0.97; City06, Coastal03 | ST, "balance" HYP |
| +0xC0 | GetNumObjectiveStrings | loading screen `56168` | () | each has its own, value 1..3 | ST, 0.04 |
| +0xC8 | GetObjectiveStringIndex | same | (uint) | each has its own | ST, 0.04 |
| +0xD0 | GetTitleStringIndex | same | () | each has its own, string id 262..295 | ST, 0.04 |
| +0xD8 | IsPlayerAllowedToShootVehicle | +0xC0, `56AC0` | (Vehicle_Global*) | `1CC8DC`; 25 missions | ST, 0.04 |
| +0xE0 | GetDoNotShootVehicleString | `MissionCode::Update` | (uint) | `1CC8E4`; 22 missions, default 0xF1 | ST, 0.04 |
| +0xE8 | GetDoNotShootVehicleSpeech | `MissionCode::Update` | (uint) | `1CC8EC`; Freeway04, Freeway05, City01, City02 | 0.04 |
| +0xF0 | GetNumDoNotShootVehicleStrings | `MissionCode::Update` | () | `1CC8F4`; 22 missions | ST, 0.04 |
| +0xF8 | GetNumPhases | +0xD0 | () | each has its own, constant value | ST, 0.04 |
| +0x100 | GetPhaseStringIndex | +0xD8 | (u8) | each has its own | ST, 0.04 |
| +0x108 | GetPhaseTasksUsed | `5755C` (Main) | (u8) | each has its own | ST, 0.04 |
| +0x110 | effect for an animation event | +0xE8, `56B98` | (int) → effect id or -1 | `1CC8FC` (-1), not overridden | ST |
| +0x118 | label in an animation or cutscene | +0xF0, `56BD0` | (int) | `1CC904` (empty); 14 missions | ST |
| +0x120 | position of an animation event effect | +0xF8, `56C08` | (int, Matrix*) | `1CC90C` (empty), not overridden | ST |
| +0x128 | id for the results screen | `Update_End` → `ED218` (`*0x21C5F4+0x2C0`, Mission mode only) | () → id or -1 | each has its own; usually an id on success (`+0x0D = 1`), otherwise -1 | ST, meaning of id HYP |
| +0x130 | mission constant (-1 or 31..60) | none | () | `1CC914`; 7 missions; read only by their own functions | ST |
| +0x138 | veto on the Justice ram event for an enemy vehicle | +0x108, `56C7C` (`E17B0`) | (u32 live vehicle) → bool | `1CC91C` (0); 10 missions | ST |
| +0x140 | enemy vehicle counts as own for Justice | +0x110, `56CB4` (`E8AEC`) | (u32 live vehicle) → bool | `1CC924` (0); 7 missions | ST |
| +0x148 | chase vehicle | +0x118, `56CEC` (`BCB94`, `E5C2C`, `EB73C`) | (u32 live vehicle) → bool | `1CC92C` (0); Freeway01, Freeway05, Freeway06, Desert05, Coastal05 | ST, EM |

Mode-only slots: `GetPhaseMask` (+0xB8) reads the script field +0x16; `IsMissionEnding` (+0x120) returns "script state equals 1" and is checked in `F5E70` (while the mission end is running, the pause does not open on START); `TriggerCautionOSDMessage` (+0xC8, its own `60CCC`); "exit with result 3" (+0xE0, its own `60CE8`, "forced win"; there are no calls of this slot in the code [ST]); mode slots +0x28 and +0x48 are empty.

Chase vehicle (`+0x148`): tutorial box 15 ("Enemy chase vehicles are bullet proof…") is shown on it once, and in the player's target selection 25 m is added to its distance. In Freeway01 the flag is taken from bit 1 of field `+0x9C` of the tag15 record (bit 0 is the critical vehicle) [ST; tutorial box 15 and the record with `+0x9C = 3` EM].

The 27 slots of 0.04 kept their order. The new ones in USA are inserted after PostPhysicsUpdate (3 slots), before `IsMissionCritical`, after `IsOnRangeMarker`, after `PlayerCanTarget`, after `JumpToPosition` (2 slots) and at the end (+0x110..+0x148). A separate `IsCutscene` slot from 0.04 was not found in USA; slot +0x80 is the character marker on the radar [ST].

## Base class and script states

Level: ST; the meaning of some fields HYP. [S-MISSAPI](sources.md#s-missapi), [S-MISSAPI2](sources.md#s-missapi2). `Initialise 60020` and `Reset 60660` both set state 2 (`Initialise` the current and the previous one, `Reset` only the current one); `Initialise` adds HUD elements nine times through `OSD_List::AddOSD` and stores their ids in bytes +0x02..+0x0A.

| Offset | Type | Meaning |
|---|---|---|
| +0x00 | u8 | script state: 1 mission end, 2 start (set by `Initialise` and `Reset`), then phase numbers |
| +0x01 | u8 | previous state (written by `Update`) |
| +0x02..+0x0A | s8 ×9 | ids of the base set of HUD elements in the player list `player+0x550`: +0x02 player meters, +0x03 weapon, +0x04 minimap, +0x05 crosshair, +0x06 Justice meter, +0x07 jump element (`JumpOSD`), +0x08 `WrongWayOSD` (linked to +0x09), +0x09 messages (`CautionTextOSD`), +0x0A element `C66A8` (purpose unknown). In City02 and Freeway01 these are 1, 2, 3, 0, 4, 6, 7, 5, 8 [EM]. `Reset` passes +0x02 to the player (`ECBE4` writes `player+0x53`) |
| +0x0B, +0x0C | u8 | end flags: fade started, end started |
| +0x0D | u8 | success (1); read by slot +0x128 |
| +0x10 | int | equals -1 after Reset |
| +0x14 | u8 | value of `GameMode_Main::GetMissionScoringPhase 575EC` (0.04) |
| +0x16 | u16 | phase mask, answer of `GetPhaseMask`; set by the Reset argument. `Initialise` sets 1. Pool record promotion compares against this mask (section [Pool record promotion](#pool-record-promotion)) |
| +0x18..+0x40 | float and int | end timers (+0x30 = 1.0, +0x34 = 0.1, +0x28 = 6), meaning HYP |
| +0x24 | float | pause between enemy message lines (`61274`, 8..20 s) |
| +0x44 | ptr | vptr |
| +0x48.. | | fields of the specific mission (up to 0x2CC0 in Coastal06) |

The class `Update` chooses work by state: 1 mission end (`Update_End(-1, 0)`), 2 initial phase, then mission phases (in City04 states 3..6 are phases 1..4, Freeway01 has 11 states, each mission has its own set). Then the previous state +0x01 is updated and the base `MissionCode::Update 60328` is called.

Success (City04 example): the mission adds a results event through `Results_Handler::AddEvent` (`ED0F4`, works only when `0x216078 = 0`), sets the result byte `0x1E04AD`, the success flag `+0x0D` and the end state `+0x00 = 1`. Failure: two message lines through `CautionTextOSD::QueueMessage`, `0x1E04AD = 0`, `+0x00 = 1`. Result code: 0 failure, otherwise success. All nine readers of the byte check only "0 or not 0", so 1 and 3 are equal for the engine [ST]. Missions write 3 on a "reached the destination" win or after the final cutscene, 1 on a win by objectives. Freeway01 failure in PPSSPP: script state 1, `0x1E04AD = 0`, RESULTS screen with CASE FAILED [EM]. Later the results screen `EF610` writes the rating from `50ECC` into the same byte.

`Update_End 61584` in state 1 waits for message lines and speech, runs the fade and the music (area `0x216628..0x216634`), takes slot +0x128, calls `ED218` and then `SetNextState(0x21AD60)`; that state has Render `State_CSShowProgress::Render F6948` (0.04).

## Mission lifecycle

Level: ST; call order EM (breakpoints in City02). [S-MISSAPI](sources.md#s-missapi), [S-MISSAPI2](sources.md#s-missapi2).

| Step | Where | What happens |
|---|---|---|
| 1. Selection | frontend, `GameData::SetMissionFromDirectory 50860`, `GetMissionIndex 50724` | `profile+0x14` mission number, `0x216078` mode |
| 2. Mode creation | `F5BAC` (state entry), `55D30` | mode object and factory `57868`; the script is only allocated, vptr written |
| 3. Loading | `59394`, `Loading::CallInitialisationFunction 593DC`, `Loader_Game 58C30`, `55FA8` (path `\Mission.stf`) | subsystems; then the mode `560F0`, script slot `+0x18` (Initialise) [EM: before `BC0B8`, once] |
| 4. Data | `Mission_Handler::Initialise BC0B8` (last in Loader_Game) | Resource.inp, preload, landscape `4EF84`, MSP, tags 17, 15, 18, AI, triggers `F7240`, cutscene |
| 5. Start and restart | `F65DC` (state table) | `Trigger_Handler::Reset F71FC`, `Mission_Handler::Reset`, `Landscape::Reset`, `56438`, script Reset slot (state = 2), music. On a restart from the pause the mode and script objects are the same; the factory, `Initialise`, MSP and trigger loading are not repeated [EM] |
| 6. Frame | `F5C38` | order in the [engine map](engine-map.md#architecture); `564A8` → slot +0x28, `56508` → +0x38, `56544` → +0x40, `56D24` (IsMissionEnding) |
| 7. Drawing | `F5FBC` and HUD | `56580` slot +0x50, `565BC` slot +0x58, callback `56618` slot +0x60 ([game UI](ui.md)) |
| 8. End | script | result in `0x1E04AD`, `+0x00 = 1` |
| 9. Results | `Update_End 61584` | message lines, fade, speech, `ED218`, `SetNextState(0x21AD60)` |
| 10. Pause | `F5E70` | START with `IsMissionEnding == 0` leads to `SetNextState(0x21AD50)` (state name HYP) |
| 11. Unloading | `State_GameShutdown::Update F6AA4` | `5612C` Destroy slot, mode destructor `55F20`, `Mission_Handler::Shutdown BBEFC`, `4EA80` |

Important: the script `Initialise` runs before MSP loading; it creates only the HUD and models. Placing the player and the fields happens in `Reset`.

The frame order was checked with breakpoints in City02 over five frames [EM]: `F5C38` → `AI_Handler::Update 621C` → `564A8` (slot +0x28) → `BC054` → `Trigger_Handler::Update F72E4` → `Physics_Handler::Update 16D568` → `56508` (+0x38) → `Camera_Handler::Update 1DA94` → `56544` (+0x40) → `Player::UpdatePlayerPosition EA67C` → `56D24` (IsMissionEnding).

## Library of functions that scripts call

Level: ST for addresses and call counts; names 0.04, the meaning of some HYP. [S-MISSAPI](sources.md#s-missapi).

**How it was built.** We took the functions reachable by `jal` from the vtable slots of each mission and located outside the mission code (`0x61960..0xBBD90`). 248 functions in total. Ranked by the number of missions and the number of call sites.

**How many and what.** Of 248: 115 got a name from the 0.04 prototype symbols (some matched "by order", which is weaker), 133 have no name. 25 functions belong to the `MissionCode` base (9 of them named). All 30 missions call 15 functions, 20 or more missions call 35, 10 or more call 75, exactly one mission calls 81. The table below lists only functions whose meaning is known.

HUD pattern in mission code: the player HUD list `GetPlayerOSDList(0)`, element `GetOSD(list, id)`, message line `QueueMessage(element, string, ...)`.

| Group | VA, name | Missions / calls | Purpose | Level |
|---|---|---|---|---|
| HUD | `ECB04` Player_Handler::GetPlayerOSDList | 30 / 532 | player HUD list | 0.04 |
| HUD | `CC8CC` OSD_List::GetOSD | 30 / 1906 | HUD element by id | 0.04 |
| HUD | `C3B64` CautionTextOSD::QueueMessage | 30 / 531 | queue a message line or a hint with a portrait | 0.04 |
| HUD | `C3E94` CautionTextOSD::QueueEmpty | 18 / 31 | message line queue is empty | 0.04 |
| HUD | `CC69C` OSD_List::AddOSD | 30 / 126 | add an own HUD element | 0.04 |
| HUD | `CC908` ObjectiveCounterOSD, `D7B14` and `D7BFC` TimerOSD | 24 / 25; 15 / 15 and 28 | objective counter, mission timer | 0.04 |
| HUD | `608AC` SetCommonOSDsOnState | 30 / 59 | show or hide the common HUD | 0.04 |
| HUD | `5FEB8` (base) | 30 / 102 | load a `.pspptx` icon into a Material | HYP (by strings) |
| Player | `ECB90` GetPlayerCharacter | 29 / 119 | player character | 0.04 |
| Player | `ECCC4` GetPlayerGlobalVehicle, `ECD18` GetPlayerGlobalVehicleIndex | 22 / 31, 15 / 31 | player vehicle | 0.04 |
| Player | `ECA38` GetPlayerPosition | 12 / 13 | player position | 0.04 |
| Player | `ECA88` GetPlayerCurrentMissionPoint | 30 / 198 | player route point (`player+0x24`) | 0.04, ST |
| Player | `5F17C` HasPlayerReachedMissionPoint | 8 / 28 | comparison with the table `0x1DEED8` and `0x1DEEC8` | 0.04 |
| Player | `56654` SetPlayerToPlayerControl | 30 / 52 | give or take control (wrapper `60FE0`) | 0.04 |
| Entities | `32FCC` Character_Handler::GetCharacterGlobal | 26 / 225 | tag17 record (80 bytes) in `*0x215DF0` | 0.04, ST |
| Entities | `32FB4` GetCharacter | 23 / 117 | live character | 0.04 |
| Entities | `102B28` Vehicle_Global::GetHandlerIndex | 28 / 162 | index of the live vehicle of a pool record | 0.04 |
| Entities | `1050D0` Vehicle_Handler::IsGlobalPromoted, `32A10` for characters | 18 / 36, 7 / 13 | pool record is currently in the world | 0.04 |
| AI | `74EC` GetVehiclesHitPoints | 25 / 44 | health of a pool vehicle | 0.04 |
| AI | `75B0` IsCharacterDead | 15 / 18 | character is dead | 0.04 by order |
| AI | `7970` GetGlobalVehiclesMissionPoint | 26 / 85 | vehicle route point | 0.04 by order |
| AI | `6DAC`, `6E88` (AI driver of a vehicle) | 5, 18 / 11, 77 | AI driver | HYP |
| AI | `5F1F0` GetFrontVehicle, `5F358` GetBackVehicle | 22, 19 / 36, 45 | first and last vehicle of a convoy | 0.04 |
| AI | `11C6C` AI_Main::Fly_Message | 8 / 16 | command to a helicopter | 0.04, ST |
| AI | `670C` RecalculateAIMissionPoints | 4 / 7 | recalculation of AI route points | 0.04 |
| World | `0C` ActivationPoint::Activate | 10 / 13 | enable an activation point | 0.04 |
| World | `F8948` Vehicle::DamagedByPlayer | 9 / 11 | damage from the player | 0.04 |
| World | `FB328` Demote, `22D2C` Character::Kill, `22D70` SetTarget | 2, 2, 1 | remove a vehicle, kill, set a target | 0.04 |
| World | `BF608` RequestPromotion, `BF794` Demote (Object_Handler) | 1 / 1 | show or remove a tag18 object | 0.04 |
| World | `16D7F0`, `16D858` Add and RemoveObjectBlockToWorld | 11 / 33, 43 | enable or remove barriers | 0.04 |
| World | `195864` Node::SetDrawOnOffRecursive | 5 / 14 | hide a model node | 0.04 |
| World | `4D3CC` Weather::SetCurrentWeatherType | 15 / 15 | weather | 0.04 |
| Cutscenes and speech | `136B00` CutScene_Handler::Play | 24 / 92 | start a cutscene | HYP |
| Cutscenes and speech | `136B74` IsPlaying | 22 / 48 | a cutscene is running | 0.04 |
| Cutscenes and speech | `136488` Speech_Handler::Play, `136628` IsPlaying | 11 / 11 | speech | Play HYP, IsPlaying 0.04 |
| Cutscenes and speech | `19E17C`, `19E254` RandomTable | 10, 9 / 25, 16 | random choice of a message line | 0.04 |
| Results | `ED0F4` Results_Handler::AddEvent | 29 / 49 | results event (only when `0x216078 = 0`) | 0.04, ST |
| Memory | `1AA2C4` Heap::AllocAlign, `1AAE20` Free, `1ABA5C` Material::Destroy | 30 / 126, 95, 92 | memory of HUD resources | 0.04 |
| Class base | `60020` Initialise, `602FC` Destroy, `60328` Update, `60660` Reset | 30 / 30 each | base methods, called by the overrides | 0.04, ST |

There is no direct "create an entity" call in scripts: scripts get MSP pool records by fixed indices and check whether a record is "promoted"; the engine promotes a record by distance ([engine map](engine-map.md#subsystems-and-levers-for-mods)). Some scripts also write into AI templates (route, speed, state), see [Allies](#allies-faction-1).

### Pool record promotion

Level: ST. [S-MISSAPI2](sources.md#s-missapi2).

| | Vehicles tag15 (`106558`) | Characters tag17 (`Character_Handler::UpdateStandings 331C8`) |
|---|---|---|
| phase mask | `u16 +0x9E` | `u16 +0x42` |
| mask rule | 0 means always; otherwise a common set bit with `GetPhaseMask` (`script+0x16`) is required | same |
| promote when closer than | 150 m; 500 m for classes 5 and 14 when `+0x54 > 0` | 200 m, only when not in a vehicle (`+0x3C = -1`) and with health `+0x0C > 0` |
| demote when farther than | 155 m; 520 m for classes 5 and 14 | by distance and actor state |
| executor | `103990`: a free live slot of the same model, then `Vehicle_Handler::Promote 103CF4` | `324F0`: a free actor of the same model |
| do not promote any more | bit 0 of `+0x0C` (set if nearby and bit 1 of `+0x0C`, or when 11 or more vehicles are already promoted, counter `0x21C70C`) | bit 0 of `+0x4C` (no free actor) |

While a cutscene is running or the flag `0x217AA9` is raised, promotion and demotion are not updated (`F5E70`). With the phase mask and this flag the mission decides which pool records appear in the world.

## Global data that scripts write

Level: ST, address pairs in the mission code. [S-MISSAPI](sources.md#s-missapi), [S-MISSAPI2](sources.md#s-missapi2).

| Address | Who writes | Values | Meaning |
|---|---|---|---|
| `0x1E04AD` | 30 missions, 62..63 write sites | 0 failure, otherwise success (1 and 3 are equal for the engine) | mission result byte |
| `0x1DEED8` | 6 mission functions | tag 75 record index | active mission spline; after the write they call `ECAD0(0)` and `670C` |
| `0x2160BD` | 12 or 13 missions, 56..58 writes | 0 off, 1 on | `Generate_Traffic`; `Reset` sets it by cheat 17; the script can overwrite it in a phase |
| `0x216628..0x216634` | `Update_End` | `0x216630` u16 = 0x100, two floats 1.0 | end fade, music |
| `0x217AA8` | START during a cutscene (`F5E70`) | 1 | cutscene skip request; read by `Update_End` and `139068` |
| `0x217AA9` | 18 missions | 1 | freeze promotion and demotion of pool records (`F5E70`); cleared by `1368A0` |
| `0x217AAB` | 15 missions | 1 | cutscene flag (`1384A8` reads and writes, `1368A0` clears) [HYP] |
| AI template `*0x216038`, +0xF4 and +0x100 | action 3 trigger | float, u8 | see [tag84 triggers](#tag84-triggers-record-and-actions) |

Writer counts are given as a range: two counting methods differ by 1 mission and 2 writes, possibly because of writers outside the 30 classes. Missions that write traffic `0x2160BD`: Freeway02, Freeway03, Freeway06, City03, City06, Desert02, Desert05, Coastal04, Coastal05, Coastal06, Snow03, Snow05.

## Mission data and code: how to extend

[S-MISSAPI](sources.md#s-missapi), [S-MISSAPI2](sources.md#s-missapi2).

Data sets the placement, routes, AI templates and two trigger types (a speed command to a driver and a message to a helicopter). Everything else (objectives and strings, HUD, phases, win and fail conditions, result, mode questions about jumping and aiming) lives in 30 native classes. So a "new mission" without native code is possible only as placement and triggers on top of an existing class.

**Adding an objective or an event to an existing mission** [ST by vtable layout; an own function in a mission slot was not tested in game]. The safest path: replace the slot record in the mission vtable (data) and leave the game code alone. This is a plan, not a tested procedure.

Why slot replacement is reliable: all vtable records are in `.data` with an `R_MIPS_32` relocation, the loader writes absolute addresses into them once, and the game code does not change them. A restart from the pause recreates neither the mode nor the script, and a new mission start gives the script the same vtable. In PPSSPP the vtables of `GameMode_Main`, City02 and Freeway01 in RAM equal the base plus the address from the ELF before and after a restart [EM]. So a replaced slot works until the game is reloaded and only for its own class. The mod runtime already applies the same technique to the `GameMode_Default` vtable: it checks the original `Reset` and `Update` pointers, writes its own and flushes the cache; entry into its own code goes through a bridge that restores the game's GP register [EM: the pointers are visible in RAM].

| Step | What to do |
|---|---|
| 1 | Take the mission vtable from the class table; the `Update` pointer is at `vt+0x2C`, save the old pointer |
| 2 | Own `Update`: call the old one, then the own check |
| 3 | Condition: `GetPlayerCurrentMissionPoint(0)` `ECA88`, `GetGlobalVehiclesMissionPoint(idx)` `7970`, `GetVehiclesHitPoints(idx)` `74EC`, `IsGlobalPromoted(idx)` `1050D0`, `GetPlayerPosition` `ECA38` |
| 4 | Message: take the HUD element by the id from script `+0x09` and call `QueueMessage` (as in City04) |
| 5 | Objective on the HUD: the `ObjectiveCounterOSD` or `TimerOSD` constructor and `OSD_List::AddOSD` in the own `Initialise` (+0x18), removal in `Destroy` (+0x20); memory ownership HYP |
| 6 | Win: `ED0F4(1, 0, points)`, `0x1E04AD = 1`, `+0x0D = 1`, `+0x00 = 1`. Failure: `0x1E04AD = 0`, `+0x00 = 1` |
| 7 | Without code: a new record at the end of tag84 (`count+1`, source and target with AI DRIVE or FLY); the path of an MSP record into the game was tested only for position edits |
| 8 | Own answers to the questions: replace slots +0x70, +0x88, +0x90, +0x98, +0xB0 of the same mission |
| 9 | Change the mission route: write a tag 75 record index into `0x1DEED8`, then `ECAD0(0)` and `670C` (this is what City06 and Freeway05 do) |

Dangerous: calling `Update_End` manually; changing `+0x00` to other missions' phases; writing `0x2160BD` without taking the mission `Reset` into account (some missions write it themselves).

**Own script in mode 3 (Default).** Mode 3 is used for custom maps. All three variants are HYP and were not tested anywhere. Mode 3 needs its own jump radius answer, otherwise a jump onto a vehicle is impossible.

| Variant | How | Risks |
|---|---|---|
| A. Default hook | replace the mode Update (`0x1E4608+0x34`, now `55CF8`) and the jump radius (`0x1E4608+0xAC`, for example call `60BC4`); leave the rest | no `MissionCode::Initialise`, so no HUD message lines and counters; no path to the results screen; without an own radius a jump onto a vehicle is impossible |
| B. Own script in Default | in the own mode Initialise allocate an object of 0x48 bytes or more, set the vptr `+0x44` to an own copy of the Freeway01 vtable with base functions, call `60020` and `60660`, replace the mode vptr with a copy of `1E4730` | `ED0F4` writes results only when `0x216078 = 0`; the pause in `F5E70` checks mode 0 |
| C. Donor slot in mode 0 | start the map as mission 0..29 and replace the donor vtable | the donor's Mission.stf and Resource.inp are loaded; an own map cannot be loaded this way |

Enemies on an own map: records tag15 (vehicle, mask `+0x9E = 0` or the bit of the active phase), tag17 (`+0x34 = 1`, `+0x38` template index) and tag36 (template 0x110 bytes, faction `+0x20 = 3`, `+0x08 = 3` DRIVE, route). The engine promotes them by distance to the player. Hostility is set by data: `Character::IsEnemy 23C14` is "actor under AI and template faction 3", and the enemy driving code `F294` sets the target and shoots by itself [ST; an own record was not tested in game]. Win condition (HYP): for all enemies vehicle health `<= 0` or `IsCharacterDead`; then step 6 from the table above. For variant A, show the text and return to the menu with own code.

## What was tested in PPSSPP

Only breakpoints, input and memory reads; addresses are ELF VA, in PPSSPP add `0x08804000`. [S-MISSAPI2](sources.md#s-missapi2).

- The script `Initialise` (call of slot +0x18 in `56E28`) runs before `BC0B8`, once.
- A restart from the pause calls `F71FC`, `56438`, `60660`; the mode and script objects stay the same.
- The frame order `564A8` → `F72E4` → `56508` → `56544` is confirmed, with `EA67C` among them.
- The layout of HUD ids in the base class (the player HUD list after `ECB04`).
- vtables in RAM equal the base plus the address from the ELF before and after a restart.
- Trigger progress (Freeway01, breakpoint in `F7440`): the progress units are confirmed, the firing of action 3 itself was not caught.
- Freeway01 failure: `0x1E04AD = 0`, script state 1.

Not tested in game: firing of action 8 (`11C6C`), empty GUARD triggers, the City04 win, Elite01 without a script, mode 3 (`*(*0x1E04E0+0x10) = 0x1E4608`, jump radius 0.0 in `27CC8`), the hypothesis names of the library (`136B00`, `136488`, `C3B64`). Slot +0x90 as a jump veto: see [vehicle jump](vehicle-jump.md). The meaning of result 3 is closed statically: 1 and 3 are equal for the engine.

## Open questions about scripts

1. What the id of slot `+0x128` selects on the results screen (`*0x21C5F4+0x2C0`).
2. Firing of action 3 and 8 triggers and empty GUARD triggers in game.
3. Elite01 in game and starting an own script in mode 3 (variants A and B).
4. An own function in a mission vtable slot from a mod (PPSSPP, PSP).
5. Vehicle class 14 in promotion; meaning of the flag `0x217AAB`.
6. Purpose of tags 23, 34, 73, 74, 76, 85 and the layout of tag71, tag77 for USA.
7. 133 unnamed library functions; an exact recount of the writers of `0x2160BD` and `0x1E04AD`.

## Allies (faction 1)

Level: ST statically on the USA ELF, EM by memory reads in PPSSPP (City02, Freeway01); not tested on PSP. [S-ALLY](sources.md#s-ally).

- The engine has no separate "partner" type. An ally is an ordinary tag36 AI record with faction `+0x20` = 1; the tag17 character repeats it in `+0x28` (team). The faction is written only by the tag36 loader and the traffic and pedestrian generators; it does not change after loading [ST].
- An ally does not follow the player. It drives along its own tag71 spline, like an enemy, and within 100 m shoots at the nearest vehicle with an enemy driver: target selection `FindATarget 00E27C`, shooting `TargetAndShoot 00DBF8`, shared with enemies [ST]. It takes the player into account in three cases: the player stands on its vehicle (speed reset), the player takes the wheel of its vehicle (the driver changes seats and waits), and it does not shoot at the player's vehicle.
- Only the GUARD state (6) can stay close: guarding the vehicle with index `AG+0x100` within a radius whose square is in `AG+0x104`. Far from the vehicle the guard catches up with it along the route, close to it the guard attacks the nearest enemy [ST]. This is how the convoys of Desert02, Freeway01 and Freeway02 work.
- Justice credits the ally's actions to the player: an enemy killed by an ally +22.5 %, a player bullet into an ally vehicle -2 %, destroying an ally vehicle -25 %, ramming without penalty [ST].
- The USA data has 55 faction 1 records: 53 in 18 Mission missions and 2 in Race. Roles: 23 DRIVE (17 of them police), 17 FLY (helicopters), 9 WAIT (passengers), 5 GUARD, 1 DEAD.
- In PPSSPP the ally records of City02 and Freeway01 matched the data: in City02 two DRIVE vehicles and two FLY helicopters, in Freeway01 a GUARD guard and a WAIT passenger in one PoliceSaloon. For the first 100 s of City02 the allies are not promoted and stand on the route 2..11 km from the player: the mission enables them later [EM].
- Guarding the player's vehicle does not work. If a traffic vehicle near the player is switched to GUARD by a write in RAM, GUARD turns on within 0.3 s, but the guard does not come closer than 20 m and stays about 120 m away at traffic speed; the link `AG+0x100` is reset to -1 after 3..9 s together with demotion, and outside promotion the guard code (`002FC0`) moves the record about 1.6 km ahead along the route [EM]. The reason in the code: guarding takes the route point of the driver of the guarded vehicle; the player's vehicle has no AI driver, and the point stays -1 (`0137C8`) [ST]. GUARD is only good for staying near a vehicle with an AI driver, as in the game's convoys.

| What | USA VA | Level |
|---|---|---|
| Friend driving outside promotion | `AI_Global::Drive_Update 001864` → `0020A0` | ST |
| Guarding outside promotion | `AI_Global::Guard_Update 00294C` → `002FC0` | ST |
| Driving of a promoted friend | `AI_Main::Drive_Update 00E918` → `Drive_Update_Friend 00FE34` | ST, 0.04 |
| Guarding of a promoted one | `AI_Main::Guard_Update 0127B4` → `Guard_Update_Friendly 0137C8` | ST, 0.04 |
| Waiting (passenger) | `AI_Main::Wait_Update_Friend 01829C` | ST, 0.04 |
| "Is it a friend?" | `Character::IsFriendly 023C70`: `actor+0x190` = 1 and AI faction = 1 | ST |
| Justice penalty and reward | hit handler `0E8AEC`, event table `0x217E18` | ST |
| Change the route of a promoted one | `AI_Main::Drive_Message 00ED94`, helicopter `Fly_Message 011C6C` | ST |

An ally that drives next to the player needs its own follow logic in mod code: an ally record (free tag15/17/36 records, faction 1, DRIVE state) and regular adjustment of the target speed.

Follow test (Freeway01; a traffic vehicle near the player switched to DRIVE of faction 1, mod code writes the target speed `AG+0xF4` in mph every 0.25 s based on the gap to the player, everything else is done by the game code `Drive_Update_Friend 00FE34` → `AccelAndBrake 00CC7C`): with the adjustment the vehicle stays alive for all 747 frames and keeps 25.6 ± 1.3 m behind the player at the player's speed; without the adjustment it falls behind and is demoted 150..190 m behind, or drives ahead at its own speed [EM, one road]. Limits: an ordinary traffic vehicle does not go faster than about 40 m/s, full speed needs a fast vehicle model; in combat the speed is set by the attack controller `AdvancedAccelAndBrake 00C5A0`, not by `AG+0xF4`; choosing a spline at a fork through `Drive_Message 00ED94` was not tested [HYP]. The engine itself provides shooting at enemies and Justice for them. Faction 1 gives a Justice penalty for a player hit; avoiding the penalty needs another faction or an own solution [HYP].
