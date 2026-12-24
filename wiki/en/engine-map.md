# USA engine map for mods

**Language:** English · [Русский](../ru/engine-map.md)

[Home](README.md) · [Game internals](engine.md) · [Mod system](mod-system.md) · [Missions](missions.md) · [Formats](formats.md)

Compatibility: the first Pursuit Force, USA UCUS98640 1.00, game ELF SHA256 `a21871faf40b3b47fa4c1d1c6c25fb1b6f10df2be9b6e18488d9facd9fb5890e`. Addresses are given as ELF VA from 0, in the emulator the game base is `0x08804000`.

Reviewed: public snapshot 2026-12-15 (static analysis with the symbols of prototype 0.04 and the EU → USA transfer, memory reads and breakpoints in PPSSPP; not tested on PSP). Sources: [S-ENGRES](sources.md#s-engres), [S-MISSAPI](sources.md#s-missapi), [S-MISSAPI2](sources.md#s-missapi2), [S-EUUSA](sources.md#s-euusa), [S-ENGINV](sources.md#s-enginv).

Confidence levels in the tables: **EM** tested in PPSSPP by memory reads or breakpoints, **ST** static, **0.04** name from the prototype with symbols, **HYP** hypothesis.

## Function names

Prototype 0.04 (UCET00007) contains a full symbol table: 4777 functions and 407 C++ classes. 1876 names were transferred to USA by matching code, strings, call graph and vtables; there are no errors on 22 names known in advance. About 400 more functions and 550 global names were named from the meaning of the code, such names are weaker than 0.04 names. The EU UCES00019 → USA transfer matched 93.9% of functions.

The name tables themselves were obtained from the game ELF and are not copied into the wiki; this page gives only the addresses and names needed for mods.

## EU and USA: mission addresses

Function matching between EU UCES00019 (ELF `2e327359…`) and USA, level "matching, not proof" ([S-EUUSA](sources.md#s-euusa)). EU addresses are given because the EU-based mission descriptions rely on them.

| What | EU | USA | Method, confidence |
|---|---|---|---|
| Mission factory | `5B750` | `57868` | ref, 0.9 (similarity 0.94) |
| Factory transition table | `1CE5E0` | `1D5B90` | data, 1 vote |
| Freeway01 state table | `1D05C8` | `1D6FD8` | data, 1 vote |
| Mode Initialise, Shutdown | `5ACE0`, `5AD2C` | `56DF4`, `56E40` | loose, 0.9 |
| Mode Update, PostPhysics | `5ADAC`, `5ADE4` | `56EC4`, `56EFC` | order, 0.8 |
| Base `MissionCode::Update` | `6428C` | `60328` | ref, 0.9 |
| Base common initialization | `63FC8` | `60020` | ref, 0.9 (similarity 0.87) |
| Freeway01 Update | `99978` | `0964F0` | loose, 0.875 (similarity 0.75) |
| Freeway01 Initialise | `98E58` | `095ACC` | order, 0.7, weak (similarity 0.39): do not use |
| Trigger Reset, Load | `F72A8`, `F72EC` | `F71FC`, `F7240` | exact, 0.99 |
| `Trigger_Handler::Update` | `F7390` | `F72E4` | graph, 0.8 (similarity 0.90) |
| `GetCharacterGlobal` | `37C60` | `32FCC` | ref, 0.9 |
| `AI_Main::Fly_Message` | `11870` | `11C6C` | loose, 0.9 |
| `Mission_Handler::Initialise` | `BE2B0` | `BC0B8` | exact, 0.99 |
| Freeway01 vtable | `1E2040` | `1E6608` | data |
| Freeway02, City01, Snow03 vtables | `1E21A8`, `1E0588`, `1E2B80` | `1E6758`, `1E4E68`, `1E7088` | data |

The EU `MissionCode_Default` (vtable `1E17D0`) has no pair in USA. The EU function `ED02C` (fallback answer for player progress) has no pair in the function map. From the neighboring pairs (EU `ECFE0` → USA `0ECA38`, EU `ED06C` → USA `0ECAD0`) it corresponds by position to USA `ECA88` `GetPlayerCurrentMissionPoint` (0.04 name) [HYP, by neighborhood; there is no direct code match].

Common matching errors are collected in the section [Common mistakes](#common-mistakes): `F7390` corresponds to `F72E4`, not `F7240`; `BC0B8` is `Mission_Handler::Initialise`, not LoadLevel.

## Architecture

- The game is single-threaded, except PMF and sound. Startup: `user_main 16979C` → banner `45F90` → `bbmain 45E08` (Application::Initialise, StaticData.stf, GameData, Missions, Race.inp) → `StateEngine::Run F5868` [ST, 0.04].
- Subsystem handlers (`*_Handler`) are created by `Loader_Game 58C30` in order, with `Loading::AddLoadingTimerMark 5960C` between blocks [ST, 0.04].
- Game frame `F5C38` [order of the links AI `621C`, GameMode `564A8`, Trigger `F72E4`, Physics `16D568`, Camera `1DA94` EM by breakpoints in City02; the other links HYP from the call graph]: BeginFrame `43974` → ActivationPoint `420` → AI `621C` → EAM (Justice) `46BDC` → GameMode `564A8` → Trigger `F72E4` → Vehicle pre-physics `103FE4` → Character pre-physics `32A74` → Physics `16D568` → GamePhysics interactions `DF2F0` → post-physics → PaceCar `DE290` → Vehicle audio `FE920` → Camera `1DA94` → Objects `BF2F0` → Particles `19A100` → Player positions `EC948` → UpdateStandings (promotion and demotion of entities).
- The mission script gets control from the frame through the `GameMode_Handler` wrappers: `564A8` calls script slot +0x28 (Update), `56508` slot +0x38 (after physics), `56544` slot +0x40 (after the camera); during drawing `56580` slot +0x50, `565BC` slot +0x58, callback `56618` slot +0x60. The order was checked by breakpoints in City02 over five frames: `564A8` → `F72E4` → `16D568` → `56508` → `1DA94` → `56544` → `Player::UpdatePlayerPosition EA67C` → `56D24` [EM] ([missions](missions.md#mission-lifecycle), [S-MISSAPI2](sources.md#s-missapi2)).
- Drawing `F5FBC`, the late HUD is called by the instruction `jal 565BC` at address `0xF6194` ([Game UI](ui.md)).
- From files come: INP (`IniFile`, 28 consumers), mission MSP tags (entity pools, routes, triggers, AI templates), vehicle objects `.psppve`, models, animations, sound banks. Hardcoded in the code: the logic of 30 `MissionCode_*` scripts, helicopters, steering constants, sound and camera formulas.

## Subsystems and levers for mods

| Subsystem | Key points | What can be changed | Level |
|---|---|---|---|
| Resource loading | shared loader `43D5C` (first STF, then PAK) | replacement of INP, `.psppve`, `.pspptx` and HUD palettes by logical path through PFMOD 1 data packages; budget of 16 resources and 3 MiB per launch, loading again in a new mission does not spend the budget ([resources](resource-loading.md#common-resource-provider-pfmod-1), [mod system](mod-system.md)) | EM [S-PFPROV](sources.md#s-pfprov) |
| INP | IniFile `191658`, `191140`, `LoadIniFile 44048` | weapons (24 fields), surfaces, AI patterns, cameras, unlocks, missions, cases | EM for Weapons |
| Weapons | Weapon_Base::Create `134BB8`, ParseItem `134DE4`, array `*0x21663C` | balance through Weapons.inp: MaxRange `+0x04` reaches the game | EM |
| Vehicles | `Vehicle::Process F8F44`, array `0x215F38`, Vmax registry `1E13B0` | engine, gearbox, wheels, suspension, grip, mass, steering in `.psppve` ([formats](formats.md)) | EM layout [S-HANDLING](sources.md#s-handling) |
| Physics | `Physics_Handler::Update 16D568`, `ApplyForce 16DD00` | gravity `*0x2165A0+0x138`, friction Surfaces.inp | ST |
| AI | AI_Handler `4B48`, `621C`, AI_StateSystem `19D90`, 15 states | tag36 templates (state, faction, patterns), AttackPattern.inp; allies are faction 1, only GUARD keeps them close ([missions](missions.md#allies-faction-1)) | ST |
| Traffic | generators `3F60`, `1A484`, gates `0x2160BD`, `0x2160E1` | enable on your own map: tag71 splines, header byte `+0x14`, free records, CivilianVehicles; a walk along next[0] (`003DD4`) and prev[0] (`006620`) from any spline must end, otherwise the game hangs | EM [S-ENGRES](sources.md#s-engres) |
| tag18 objects | load `0BF930`, promote `0BF3E4` (closer than 200 m, demote beyond 205 m), demote `0BF794`, page node drawing `195F80` | breakable `.pob` objects on your own map: tag18 records of 80 bytes, up to 26 main; `+0x4A` = 1 enables the body from the first frame | EM [S-ENGRES](sources.md#s-engres) |
| Entities | pools tag15 `*0x215D98`, tag17 `*0x215DF0`, tag36 `*0x216038`; promotion in `F5E70` | "spawn" = fill a free pool record and SetActive; up to 30 live vehicles, 30 characters, 30 AI | EM tag17 pools |
| Missions | mode `*0x1E04E0` (vptr `+0x10`, script `+0x14`), factory `57868` (table `1D5B90`, missions 0..29), script vtable of 41 slots ([table](missions.md#script-vtable-slots)), code of 30 classes in `0x61960..0xBBD90`, base `MissionCode` from `0x5F17C` | replacement of a mission vtable slot in data (Update, jump and aim questions, radius); own script in mode 3 ([missions](missions.md#mission-data-and-code-how-to-extend)) | ST; EM mode classes. Replacing mission slots was not tested in the game [S-MISSAPI](sources.md#s-missapi) |
| Mission scripts (library) | 248 functions called by scripts: HUD `OSD_List::GetOSD CC8CC`, `CautionTextOSD::QueueMessage C3B64`, player `ECA88`, `ECB90`, pools `32FCC`, `7970`, `74EC`, cutscenes `136B00`, results `ED0F4`, result byte `0x1E04AD` | call from your own slot; groups with addresses in [missions](missions.md#library-of-functions-that-scripts-call) | ST, 0.04 names (115 of 248), part of the meaning HYP |
| tag84 triggers | `Trigger_Handler::Update F72E4`, load `F7240`, reset `F71FC`; record of 40 bytes ([missions](missions.md#tag84-triggers-record-and-actions)) | in data: action 3 (value and flag to the DRIVE AI template) and action 8 (message to the FLY helicopter); other values only switch the trigger off. 259 triggers in 26 of 31 bundles | ST |
| Justice (EAM) | EAM `46288`, `46BDC`, object `0x217CE8` | events and spending ([Game UI](ui.md)) | ST |
| HUD and UI | OSD_List `CC8CC`, CautionText `C3B64`, frontend `13E438` and on | own elements, messages, pages ([Game UI](ui.md)) | ST |
| Sound | AudioManager `1A39D4`, 2D `1A436C`, 3D `1A45FC`, VIB loader `1B17C` | sound id = VIB sample number; volumes `0x217318`, `0x21731C`, `0x2175B4`; music by gang `*0x216088` | EM id |
| Camera | Camera_Main `*0x216910` (FOV `+0xF0`), Camera_Handler `1D9F8`, `1DA94`, CameraEditor.inp | camera parameters by INP keys; free camera after `1DA94` | ST |
| Cutscenes and video | CutScene `13799C`, start `136B00(idx)`, active `0x21CE18`; PMF `44160` | start a mission cutscene; replace PSMF | ST |
| Saves | profile of 0x350 bytes (`*0x1E04A4`), DATA.BIN is encrypted by the firmware | mods keep their data in separate files and do not touch DATA.BIN | ST |
| Input | Input::Update `1AB124`, `EAA68` | | ST |

## Common mistakes

Clarifications that are easy to get wrong when transferring addresses and reading old notes.

- Vehicle handling is not hardcoded in the EBOOT, it lives in `.psppve`.
- The Vmax registry `1E13B0` (formula `10BDBC`) gives a number for the AI, not the player limit. The real top speed is set by engine revving, gears and shift thresholds: the stock Pursuit does not reach Vmax 86.5, the 0.90 threshold is not reached. [S-HANDLING](sources.md#s-handling).
- The buffer returned by the PFMOD 1 provider belongs to the game after return; `IniFile::Process` and `Vehicle::Process` edit it in place. The budget counts distinct resources per launch, not live buffers. [S-PFPROV](sources.md#s-pfprov).
- The handler table in `Loader_Game` is easy to shift by one: a label name belongs to the next call. For example, the call that looks like "Camera_Handler" is in fact Weapon_Handler, and "AI_Handler" is CutScene_Handler.
- LoadLevel is `4EF84`, not `BC0B8`; EU `F7390` corresponds to USA `F72E4` (`Trigger_Handler::Update`), and `F7240` is the neighboring function; EU `1DABF8` corresponds to USA `1DFEB8`.
- `0x216458` is Vehicle_Position data, not a global AI table. Tag17 `+0x44` is the weapon, the AI index is `+0x38`. The 0.04 name of function `20A0` is wrong: it is Drive_Update_Friend.
- `0x1E04A4` and `0x1E0494` are pointers to the 0x350-byte profile inside two buffers of 12008 bytes.
- The keys `FOV` and `Yaw` in CameraEditor.inp are live (they are three-character strings and are easy to miss in a string census).
- Only triggers of types 3 and 8 have an effect, not all 8 types. In mode 3 the field `+0x14` of the mode object is 1, not 0.
- `.psppve` fields are fields of the vehicle object, not tags; `.vbf` is sound.
- `00D16C` is AttackPattern, not Guard_Update_Attack; `002768` is a faction 2 stub, not Guard_Update_Friend. `00DBF8` is the shared TargetAndShoot, not Wait_TargetAndShoot. The record count of the tag36 pool is at `ptr+8` (`*0x216040`), not `ptr+4`. [S-ALLY](sources.md#s-ally).
- The USA mission factory `57868` checks that the number is less than 30 and does not create a script for Elite01. In EU `5B750` the check is less than 31, and `MissionCode_Default` is created for 30. Static analysis of both ELFs, not tested in the game. [S-MISSAPI](sources.md#s-missapi), [S-ENGINV](sources.md#s-enginv).
- The script vptr is at +0x44 of the object in USA and at +0x40 in EU. Mission class sizes do not differ by a constant offset (Freeway01: EU 0x9C, USA 0xA0; Snow03: EU 0x390, USA 0x3A0), so field offsets of specific missions do not transfer from EU to USA.
- The sizes of EU work records (496 bytes and the player array of 1376 bytes) are not equal to USA: the AI state record in `*0x216060` has a step of 0x1A0 (416), the player takes 0x600 (1536) in `*0x21C5F0`. The tag36 template is the same: 272 (0x110) bytes.
- Two series of slot numbers: "mode slot" (vtable `1E4730`) and "script slot" do not match. "Veto +0x90" is mode +0x90 and script +0x90; the jump radius is mode +0xA8 and script +0xB0; the chase vehicle is mode +0x118 and script +0x148.
- The base `MissionCode::Initialise 60020` and `Reset 60660` both set script state 2; bytes +0x02..+0x0A of the base are HUD element ids. +0x02 is the player meters id, `Reset` passes it to `ECBE4`, which writes `player+0x53` [ST; id layout EM] ([S-MISSAPI2](sources.md#s-missapi2)).
- Script slot +0x30 is empty in all 30 missions and is not called; in 0.04 it is named PostPhysicsUpdate, but slot +0x38 is the one called. The 0.04 name of slot +0x30 is probably wrong for USA (HYP; there are no calls).

## What to research next

Open questions about mission scripts: [missions](missions.md#open-questions-about-scripts).
