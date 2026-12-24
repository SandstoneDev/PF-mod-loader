# How the mod system works and rules for developers

**Language:** English · [Русский](../ru/mod-system.md)

[Home](README.md) · [Quick start](quick-start.md) · [Tools](tools.md) · [Troubleshooting](troubleshooting.md) · [Wiki rules](CONTRIBUTING.md)

Compatibility: Pursuit Force USA UCUS98640, game ELF `a21871fa…`. Reviewed: public snapshot 2026-12-15, from the mod runtime sources and tests in PPSSPP; where a fact was tested on PSP, this is stated separately. [S-MODSYS](sources.md#s-modsys).

This page is for anyone who studies the mod system or write their own mod: how the runtime is built, which kinds of packages exist, how the MODS and MOD SETTINGS menus work, where to look for the reason for a refusal and which rules new code follows. Normative rules are marked with the word **rule**. The system is still being built, so the description is incomplete: what is not built yet is listed at the end.

## Code layers

The mod runtime (a PRX module) consists of layers. A lower layer does not know about the upper ones, and only the adapter knows game addresses. The runtime sources are not part of this repository; the layers are named below to show where the boundary is.

| Layer | What it does | Game addresses |
|---|---|---|
| `mods/core` | Parsing of `mod.ini` and `settings.ini`, package catalog, mod feature registry, refusal reasons, load report. Plain C, tested on a computer | No |
| `mods/log` | Mod log: sources, levels, rings in RAM, writing to the memory stick | No |
| `mods/settings`, `mods/hud`, `mods/gameplay` | Models and decisions of specific mods, feature registration. Plain C | No |
| `mods/psp` | Mod service on PSP: package discovery, SAVE, native MODS and MOD SETTINGS menus | Should be none (see debt) |
| `adapters/pf_usa` | Everything that knows the USA version: addresses, hooks, code word replacements, assembly bridges | Yes, only here |
| `psp`, `ui`, `core` | PRX module, debug menu, trace, FPS | Only through the adapter |

**Rule 1.** A game address (offset from the start of the ELF) appears only in the adapter. Next to it there is a comment: which function or word it is and where it is described. The rest of the code calls a named adapter function.

**Rule 2.** Decision logic (what to change, which state the mod is in, whether the data is correct) is written in plain C without PSP headers and is covered by a test on a computer. Code for PSP only reads and writes memory and calls the game.

## Lifecycle

1. Module load. The runtime is installed as a plugin: in PPSSPP through `PSP/PLUGINS/pfmods/plugin.ini`, on a PSP that runs homebrew and kernel plugins through the kernel module `PFK.PRX`, which loads the runtime when the game module starts. It is installed by the Mod patch window in pf-mod-suite ([Quick start](quick-start.md)). The game image does not change. The runtime detects the load method itself and rejects a repeated load. [S-PLUGIN](sources.md#s-plugin).
2. Mod service start: mod log, registration of built-in features, then package discovery.
3. Discovery: every folder in `PSP/MODS/UCUS98640/` with a `mod.ini` file. Parsing, check of the game (`disc`, `build`), of dependencies, files and their hashes. Each package gets a status and a reason (ready, invalid, unsupported, dependency and others). They are visible in the mod log and in the package description in MODS.
4. `settings.ini` in the same folder: lines `id=0` or `id=1`. Unknown ids are skipped. If the file is corrupt, `settings.bak` is used.
5. MODS SAVE writes `settings.ini` through `settings.tmp` and `.bak`.
6. During the game, mod features are called in their declared phases on the game thread. Game code is changed only at the flip hook point, between frames.
7. Safe mode (the file `PSP/SGPROBE/UCUS98640/safe.txt` or L + R + SELECT at launch): mods are not activated, SAVE refuses, settings files are not rewritten ([Troubleshooting](troubleshooting.md)). [S-SAFE47](sources.md#s-safe47).

Enabling and disabling packages works without a restart: packages are toggled on the MODS page, SAVE publishes the new choice, and each feature reads it in its own frame. `requires=` dependencies are checked only at load: disabling a dependency in MODS does not disable the dependent packages, they just lose its capabilities. Optional support for another package is written in code, not in `mod.ini`.

## Package kinds

A package is always a folder `PSP/MODS/UCUS98640/<id>/` with `mod.ini`. The folder name equals `id`. All paths inside the package are relative and start with `files/` (except `maps/` in a map package and `lang/` in translations).

Common keys: `id`, `name`, `version`, `author`, `description`, `disc=UCUS98640`, `build=<SHA256 of the game ELF, 64 hex>`, `priority` (0..999), `icon=files/icon.pspptx` (optional; 64×64). Bundled release packages: `game-limits`, `graphics`, `vehicle-exit`, `quick-start`, all of kind PFMOD 2, kind=builtin.

### Data replacement: PFMOD 1

Replaces game files at load time; the game image is not touched. Example:

```
PFMOD 1
id=my-weapons
...
resource=data/weapons.inp|files/data/weapons.inp|<size>|<fnv1a32>
```

`resource=` is written as follows: path in the game, path in the package, size in bytes, FNV-1a 32 in hex. The key can be repeated, one per file, no more than 4 lines per package. Required: `id` (equal to the folder name), `name`, `version`, `author`, `description`, `disc`, `build`, `priority` and at least one `resource`. The path in the game is written in lowercase with `/`; the game may request it in a different case. Size and hash are checked at startup and at each load.

The hook sits on the common loader `PF_Application_LoadData` (`0x43D5C`) before STF or PAK is chosen. Therefore a replacement by logical path also reaches the INP files that a mission takes from its own STF: one replacement works in all missions that load this path, and there is no need to edit file copies in each STF. Tested in PPSSPP: a package with `Weapons.inp` (Handgun MaxRange 50 → 88) gave 88.0 in the weapon record of the mission. [S-ENGRES](sources.md#s-engres).

The data provider accepts four kinds of files. The kind is determined by the path and checked by the content:

| Kind | Path | Content check |
|---|---|---|
| HUD color | `data/osd/osd_main.pspptx` | exactly 66592 bytes and an exact header |
| INP | `data/...inp` | binary IniFile: byte 0 = 1, root `+4` from 8 to the file size, multiple of 4 |
| Vehicle | `data/vehicles/...psppve` | `+0` = 0xB0, offsets `+4` and `+8` inside the file, `+0x5C` and `+0x80` zero or inside the file, kind `+0xB4` one of 1, 3, 4, 5 |
| Texture | `data/...pspptx` | indexed4, indexed8 or RGBA8888, palette format 3, width and height 1..512 |

Provider rules:

- Any other path is refused with unsupported (`res_unsupported`). A file with a wrong header gets corrupt (`res_header`) and is not replaced.
- File size up to 384 KiB (`MOD_FILE_MAX`): the largest USA `.psppve` is 325776 bytes. Sound (VIB/VDB), `.pspp3d`/`.chpsp` models and animations are not in the list.
- Budget per run: no more than 16 distinct resources and 3 MiB of their total capacity. Loading the same resource again in the next mission reads the file again into a new game heap buffer and does not spend budget. Above the budget a resource gets budget (`budget_retained` or `budget_bytes`), and the game takes its own file.
- After return, the replacement buffer belongs to the game, like the buffer of its loader: `IniFile::Process` and `Vehicle::Process` edit it in place.
- Two packages for one path: the higher `priority` wins, with equal priority the smaller id. The loser gets conflict (`lower_priority`, the winner's name in the log) and replaces nothing.

```
PFMOD 1
id=my-handling
...
priority=10
resource=data/vehicles/pursuit.psppve|files/data/vehicles/pursuit.psppve|<bytes>|<FNV-1a, 8 hex>
```

INP is written by the `pflib.script` codec. Such a package can be built in pf-mod-suite ([Tools](tools.md), [Data mods](data-mod.md)). Tested in PPSSPP: the Pursuit vehicle with final drive 2.0 instead of 2.8 gave Vmax 86.5 → 121.1 in the registry, the `Surfaces.inp` replacement was delivered, the vehicle camera FOV 45° → 55°, the OSD_Smallicons palette was replaced; a lower-priority package for the same path was not applied, the 17th replacement was refused by the budget, a broken `.psppve` was rejected. The visible effect on PSP was not measured. [S-PFPROV](sources.md#s-pfprov).

### Built-in feature: PFMOD 2, kind=builtin

The package only enables a feature that is already built into the runtime. Required: `kind=builtin`, `feature=<feature id>`, `settings-schema=<number>`; `resource` and `requires` are forbidden. The schema number must match the one registered by the code, otherwise the package gets the status unsupported. Therefore a change of a feature schema goes into three places at once: the runtime code, the `mod.ini` of the package and `pflib/memstick.py` in pf-mod-suite.

```
PFMOD 2
id=vehicle-exit
...
kind=builtin
feature=vehicle-exit
settings-schema=1
```

A language package is also kind=builtin: `feature=locale`, data in one file `files/locale.pfloc`, without `resource=`. It replaces the string tables `Data\Text\*_US.dat` and the fonts `data\fonts\*.pspppfnt`. The game loads fonts once at startup (`0x45E08`) and does not copy them, so glyphs are applied and removed by editing the differing bytes in place, without new allocations in the game heap. The string table is kept in two copies (native and from the package); switching rewrites the globals `0x1DFDF4`, `0x1DFDFC`, `0x1DFE00`; the old copy must not be freed right away, because constructed objects may hold pointers to its strings. Tables are replaced only if all fonts of the package were applied in this run. Any error keeps the native file and writes a line to the log (source `locale`). The language package is not part of the release bundle. [S-RU-LOCALE](sources.md#s-ru-locale).

### Package texts in Russian: lang/ru.ini

Any package can put a `lang/ru.ini` file next to `mod.ini`. While the language package is enabled and healthy, MODS and MOD SETTINGS show these texts; without it, the English ones from `mod.ini` and the code. Mod names (`name=`) are not translated.

```
PFLANG 1
# comment (# or ;)
description=Описание мода для панели MODS.
field.<field key>=Подпись поля в MOD SETTINGS
```

- UTF-8 (BOM allowed), LF or CRLF line endings, file no larger than 4096 bytes.
- `description` replaces `description=` from `mod.ini`. The MODS panel shows 3 lines of 32 characters; the limit is 191 bytes after recoding.
- `field.<key>`: the key of the feature field, as in the code (`jump-any-vehicle`). Caption up to 39 bytes after recoding. A field with a key ending in `-pct` is shown with `%` anyway. A key is not repeated.
- `ui.*` is allowed only for the language package (`lang/ui.ini`): words of the MODS and MOD SETTINGS pages and of main menu items.
- Any error rejects the whole file; the log gets `<package>/lang/ru.ini refused: <reason>, line <N>; English kept` (rule 6).

Letters. The fonts of the language package contain only uppercase Cyrillic. The runtime itself turns lowercase letters into uppercase; Й is drawn as И, Ы as ЬI, Щ as Ш, Ъ as Ь, Ё as Е. ASCII Latin letters, digits and punctuation stay as they are; guillemet quotes become `"`, dashes `-`, the ellipsis `...`, the number sign `N`. Buttons: `{X}`, `{O}`, `{T}`, `{S}`. Diacritics, other alphabets and tabs reject the file. [S-MODLANG](sources.md#s-modlang).

### Map set: PFMOD 2, kind=map

The runtime can load custom maps from packages of kind `kind=map`: files `maps/<name>.pfmap` (up to 8), launched from the MAPS menu through the built-in package `maps`. Each map is still pinned by a line in the runtime profile registry (exact sizes and SHA256 of the data), so a new map needs a new runtime build. There are no map packages in the release bundle. Map geometry must be tessellated: the PSP GE drops a whole triangle if even one of its vertices leaves the window of 0..4096 pixels, and itself clips only the near plane, so a large triangle near the camera disappears. [S-GUARDBAND](sources.md#s-guardband).

Dependency list: `requires=<id>[,<id>...]`, up to 4 ids separated by commas, without spaces, without repeats and without the id of the package itself; otherwise the package gets invalid. The key is allowed only in kind=map. Each dependency must be an installed kind=builtin package with the status ready. The first dependency that does not meet this names the reason for the dependency status: `Missing dependency: <id>` (no such package), `Dependency not ready: <id>` (the package exists but is not ready) or `Wrong dependency type: <id>` (not builtin). Installation and health of the package are checked, not the MODS toggle. A map package can carry one built-in feature: the pair `feature=` and `settings-schema=`, only together. [S-MODDEPS](sources.md#s-moddeps).

## Mod feature

Registration: `mod_feature_register()` with a `ModFeatureDefinition` description:

- `feature_id` matches `feature=` in the package;
- `schema_version` and up to 12 settings fields (`MOD_FEATURE_PARAM_MAX`): `MOD_PARAM_BOOL` (OFF/ON in the menu), `MOD_PARAM_INT` (slider with min/max and step `step`, 0 means 1; a key ending in `-pct` is shown in percent), `MOD_PARAM_RGB8` (color);
- field appearance in the menu: a toggle field can be the parent of the following fields; they are drawn indented under it, grey and unchangeable while the parent is OFF, and their value is kept; a field can be hidden from the menu, it is still loaded and saved;
- `phase_mask`: when to call the feature (before character creation, player update, before a projectile, after flip, in the menu, during scene parsing);
- `flags`: for example, prepare while disabled.

The `step` is only a hint for MOD SETTINGS: at load the value is checked only against min and max. The limit of field captions in `lang/ru.ini` equals the number of fields. [S-BUILD70](sources.md#s-build70).

MOD SETTINGS saves the feature settings to `PSP/MODS/UCUS98640/features/<feature_id>.ini` (and `.bak`). The file is accepted only as a whole: header `PFFEATURESET 1`, `feature`, `schema` and all schema fields (`value.<key>=...`); otherwise the mod works with default values. MOD SETTINGS opens in pause or with the Triangle button on a mod in the MODS list. The feature state (installed, active, reason) is visible in the mod log.

**Rule 3.** A mod feature consists of three parts:

| Part | What it does |
|---|---|
| `<mod>_feature` | Registration, id, settings schema, reading the enable state |
| `<mod>` (pure part, in the adapter) | Table of places (address, original word, new word, neighbor words for the check), state classification, choice of the write. Test on a computer |
| `<mod>_psp` | On the game thread: read the words, ask the pure part, write, flush caches, publish the report |

A call of the feature at the flip hook point is added as one line in the common list of the hook point.

**Rule 4.** Replacing a word of game code:

- each place has an original word, a new word and at least two neighbor words;
- writing only at the flip hook point, after the frame;
- if a word or a neighbor matches neither the original nor the new one, the mod records an error and writes nothing more until a restart;
- disabling restores the original words exactly;
- after a write, `sceKernelDcacheWritebackRange` and `sceKernelIcacheInvalidateRange`;
- a new mod does not write this itself; it describes its places in a table and hands them to the common service `word_switch` (groups of places, one function at the flip hook point);
- original words and neighbor words are not stored in the PRX: the tables hold the window offset and an FNV-1a 32 hash (the offset serves as the salt). At install the binding reads the words from game memory once, compares them with the hashes and remembers them; after that the exact words are compared. A mismatch gives the same refusal as a foreign word. The hook trampoline also carries no copy of the displaced words: they are read from game memory at install. So the PRX contains no game instruction at all. A one-word hash is a check, not a cipher. [S-RTGUARDS](sources.md#s-rtguards).

**Rule 5.** Hooks in game code use no heap, no waiting, no file I/O and no string formatting. For logging from a hook, `pf_log_code` (code and numbers) is used. A background thread builds the text.

## Mod log and reasons

Each mod registers a log source: `pf_log_source("<name>")`. Levels F, E, W, M, I, D (fatal, error, warning, message, info, debug).

Files on the memory stick:

| File | What it is |
|---|---|
| `PSP/MODS/UCUS98640/logging.ini` | Switch for writing to the memory stick (Disk logs): `SGP_LOG 1`, then `logging=1` or `logging=0` |
| `PSP/SGPROBE/UCUS98640/modlog/current.txt` | Log of the current run |
| `PSP/SGPROBE/UCUS98640/modlog/prev1.txt` .. `prev4.txt` | Previous runs, `prev1` is the most recent |
| `PSP/SGPROBE/UCUS98640/modlog/export_NNN.txt` | Full report saved with the Export mod report button in the debug menu (Log tab, Mods section) |
| `PSP/SGPROBE/UCUS98640/modlog.ini` | Log levels: `PFLOGCFG 1`, keys `ram`, `disk` (level letters, default `FEWMI`), `cap_kb` (32..512, default 128), `keep` (0..4, default 4) |

`logging.ini` can be edited by hand: CRLF, BOM, empty lines, `#` or `;` comments, spaces around `=`; the header as the first meaningful line, each key once, file no larger than 256 bytes. A corrupt file is replaced by `logging.bak`; without a valid file, writing is on. The Disk logs switch in the debug menu writes the same file. With writing off, the log is not written to the memory stick, but Export mod report works. On a new run `current.txt` becomes `prev1.txt`, and the others shift. If the previous run ended without a normal exit (hang, power off), the new log writes a warning about it. [S-LOGCFG49](sources.md#s-logcfg49).

**Rule 6.** Any mod refusal (did not enable, did not find its place, does not support the mission) is written to the log with a reason, and for a package also to the status reason. A refusal without a record counts as a bug: on PSP it cannot be analyzed otherwise. Examples:

- settings file refusal: `features/<id>.ini refused: <reason> (<a>, <b>); defaults used` (or `backup .bak used`), source `feature:<id>`, level WARN. Reasons: format, header, line, feature id, schema, key, value, duplicate key, missing fields; for schema the brackets hold the number in the file and the number the runtime expects ([S-BUILD77](sources.md#s-build77));
- vehicle-exit refusal: `refused: reason %u (1off 2nocar 3busy 4stale 5moving 6door 7res 8weapon 9seat 10game) state %u detail %u`. On foot `detail` is the step of the vehicle search, in a vehicle it is the vehicle class ([Target lock](targeting.md), [S-VXFREEAIM](sources.md#s-vxfreeaim));
- a refusal to launch a map from MAPS names the number and the name of the check: `MAPS launch refused: gate N (name)`, source `maps`.

## Quick start: autostart.ini

The file `PSP/MODS/UCUS98640/autostart.ini` tells where the game goes right after loading, without the title and menus. It is needed for automated tests in the emulator: a test starts from the file, not from menu navigation by input. No file: normal start. A file with an error: normal start, the reason is in the log (source `autostart`).

```
PFAUTO 1
# comment
start=mission             # main | map | mission
mission=City02            # for start=mission: name from the registry (Freeway01..Elite01) or number 0..30
map=<owner>/<id>          # for start=map: entry from MAPS, if a map package is installed
variant=0                 # for start=map: 0..2
boot=fast                 # fast (default) | native
skip=press-start          # press-start (default) | none
mods=+graphics -game-limits   # mods for this run, settings.ini does not change
```

Parsing is strict: the first meaningful line is `PFAUTO 1`, lines `key=value`, `#` and `;` comments, up to 2048 bytes and 160 characters per line. An unknown key, a repeated key, a key that does not belong to its `start` or a wrong value make the whole file invalid. Reasons: `no_file`, `too_large`, `text`, `header`, `line_syntax`, `key_unknown`, `key_duplicate`, `value`, `key_missing`, `key_conflict`, `mod_list`.

How it works:

1. The file is read at module start, before package discovery. `mods=` changes the mod choice only for this run; if anything changed, MODS SAVE refuses in this run ("Autostart run: choices not saved").
2. `boot=fast`: the save is not loaded, the profile is fresh, autosave is off (the game writes nothing to SAVEDATA). The frontend opens the title as usual, and autostart at the flip hook point waits until the title settles and requests the main menu (page 6) by writing `0x21D0F8`, as page handlers do. Going exactly from the settled title keeps the semi-transparent menu bars ([Game UI](ui.md)): a main menu opened immediately as the first page stays without them. `boot=native`: the title and save loading go as usual, autostart waits for the main menu.
3. Then autostart on the game thread waits until the page settles (20 frames without a transition or fade) and does the same as the menu on Cross: opens MAPS with the needed entry or goes through the career 6 → 15 → 16 → 20 with the native handlers and their unlock checks.
4. `skip=press-start` skips the career and gang intro movies and the "Press START" screen after loading: the START bit in the pad word `0x218088` right after the native `Input::Update`, only inside these loops. Movies inside campaign missions are not skipped.
5. A refusal at any step (timeout of 30 s per frontend step and 90 s for loading) stops autostart; the game stays where it was. Reasons: `map_unknown`, `maps_off`, `map_refused`, `mission_unknown`, `gang_locked`, `case_locked`, `briefing_refused`, `timeout`, `unexpected_page`, `cancelled`, `action_guard`.

Cancel: hold SELECT at game launch (L + R + SELECT remains safe mode, in which the file is not used either) or press SELECT while autostart is going through the menu. Autostart fires once per run. For `boot=native` the mission must be unlocked in the loaded save. The hero position and the vehicle cannot be set yet. A test reads readiness from the `autostart_stats` statistics (stage 9 ready, 10 refused, reason field). [S-AUTOSTART](sources.md#s-autostart), [S-FASTBARS](sources.md#s-fastbars).

## Skipping intros: the quick-start package

A feature for the player, unlike `autostart.ini`: the game starts normally, the save loads, autosave works; only the title, the intro movie and the "Press START" screen are skipped. The native profile page (LOAD, DELETE, NEW) opens right away.

Built-in package `quick-start` (PFMOD 2, `kind=builtin`, `feature=quick-start`, `settings-schema=1`), one BOOL field `skip-intro`, default 0. To enable: MODS, Quick start ON, SAVE, then Triangle, SKIP INTRO ON, SAVE. Takes effect from the next launch. Both conditions are needed: `quick-start=1` in `settings.ini` and `value.skip-intro=1` in `features/quick-start.ini`. pf-mod-suite sets this checkbox with the same files.

How it works. The normal frontend path: title (page 0, waits for Cross), movie (1, START is accepted only after 630 frames), "Press START" (2), profile (4), main menu (6). At the flip hook point, when the title has settled, the runtime requests page 2 by writing `0x21D0F8`, and the movie does not open. When page 2 has settled, its native START handler `0x15EEC8` is called, and it requests page 4 itself. A jump directly to 4 is not used: the profile takes the load mode from the number of the previous page.

Does not fire (the game goes the normal way, the reason is in the log, source `quick-start`): a valid `autostart.ini` exists, first launch with language selection (page 3), SELECT on the title, safe mode, foreign page method tables. Tested in PPSSPP with strict memory: enabled, disabled, without the package, together with `autostart.ini`. [S-QUICKSTART](sources.md#s-quickstart).

## Rules for new code

- **Rule 7.** One action per line, a line no longer than 120 characters. Numbers with a meaning get a name (`#define` or `enum`) instead of standing in an expression.
- **Rule 8.** File names: `<mod>_feature`, `<mod>` (pure part), `<mod>_psp` (PSP). The prefix `pf_` for files that work with the game directly.
- **Rule 9.** Each new `.c` with a decision has a test on a computer; the test is part of the common run under ASan/UBSan.
- **Rule 10.** File line endings do not change (CRLF stays CRLF).
- **Rule 11.** Each address has a description in the wiki or in a note: which function it is, how it was found (disassembler, strings, calls), what it was checked with (emulator, PSP).
- **Rule 12.** A mod is off by default. An enabled mod with unchanged settings behaves like the native game, unless its purpose is the opposite.
- **Rule 16.** Each hook point in game code is taken by one piece of code. A second mod at the same address connects through the service of the one who took the hook point, not through a second hook. Taken places: `0xF6184` (common in-world drawing service, contributors through `WorldNativeContributor`), the flip hook point (common, features in turn), words `0x42BB8` and `0xEBBE0` of the `fire` group (vehicle-exit), the call `0xEA290` (native vehicle repair) at address `0xE957C` in Justice healing (map service: skips the repair if the hero has no list element `+0x550`, otherwise hands the call to the game). The target lock camera number `0x217A6C` is written by five native functions, so a mod that changes the target lock camera calls the native `0x1F9BC` instead of writing the word itself. A shared resource without a service: particle registry slots; a mod with its own effect takes a free slot (`registry[id] == 0`) and frees it as soon as the effect has burned out ([Particles](particles.md), [S-PARTICLES](sources.md#s-particles)).
- **Rule 17.** A mod that takes a native button gives it back to the game when the same button has a native action with a higher meaning. The condition is checked against the same data as in the native code. Example: vehicle-exit gives Triangle in a vehicle back to the game when the Justice meter is full (`0x46288` on `0x217CE8`), details in [Target lock](targeting.md). The mod writes each such yield to the log (rule 6). [S-VXJUSTICE](sources.md#s-vxjustice).

## How to add a mod

1. Find the place in the disassembler, describe it, check it by reading memory in PPSSPP.
2. Pure part `<mod>.{h,c}` in the adapter and a test on a computer.
3. PSP part `<mod>_psp.cpp` and a line in the flip hook point (if code words change) or a phase registration.
4. Mod feature `<mod>_feature.c` and its registration at mod service start.
5. Package: a folder with `mod.ini` (PFMOD 2, kind=builtin), an icon and, optionally, `lang/ru.ini`.
6. Runtime build, check in PPSSPP only by input and memory reads, then separately on PSP. For checks in PPSSPP set `IgnoreBadMemAccess = False` in the `[General]` and `[CPU]` sections of `ppsspp.ini`: otherwise the emulator forgives a NULL read that hangs the PSP. `GamepadOnlyFocused = True` in `[Control]` keeps a foreign gamepad from moving the emulator during a test.
7. Wiki: a page or a section and a source in [Sources](sources.md).

The release runtime is built without private modules; there are no mods with their own code in a package yet, so a new mod with code needs a new runtime build.

## Known debt

- Raw addresses also exist outside the adapter (native menu service, map code). This violates rule 1.
- There are lines longer than 200 characters in the mod and adapter code. This violates rule 7.
- The common word replacement service `word_switch` exists, but vehicle-exit still changes most of its words with its own code.
- The late HUD `0xF6194` has no common contributor service like the in-world drawing has; a second HUD mod cannot be placed there (rule 16).
- Particle registry slots are handed out without a common service: two mods with their own effects can take the same slot.
- Feature code is built into the runtime: a kind=builtin package only enables what is already there.
- A new map needs a line in the profile registry and a new build.
- PFMOD 1 data mods: the visible effect on PSP was not tested; the values in memory were checked in PPSSPP.

Debt is removed one file at a time, with tests and an emulator check after each step. New code is accepted only under the rules above.

## What is not built yet

- PFMOD 1 replacement for sound (VIB/VDB), `.pspp3d`/`.chpsp` models and animations: they are not in the list of the data provider;
- mods with their own code in a package, without a runtime rebuild;
- maps without a line in the profile registry (a common map loader);
- settings kinds other than toggle, number and color (list, key);
- drawing your own 3D models in the world: there are only screen triangles and lines through the common drawing service;
- a common format for character animations and appearances in packages;
- hero position and vehicle at start through `autostart.ini`;
- other game versions and other games through a new adapter.

[S-MODSYS](sources.md#s-modsys).
