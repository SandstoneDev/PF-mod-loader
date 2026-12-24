# Sources and limits of evidence

**Language:** English · [Русский](../ru/sources.md)

[Home](README.md) · [Editorial rules](CONTRIBUTING.md)

Reviewed: public snapshot 2026-12-15. The catalog is generated from the source specification when the repository is built.

Articles link here by source id. Most of the knowledge comes from the project's own research: static analysis of the game executable, runtime tests, checks in PPSSPP and on PSP. The raw materials of that research (traces, dumps, reports with game data) are not published, so for such sources only a description and the limits of the conclusion are given below. Where the knowledge is backed by the tool's code in this repository, the files are listed; their SHA256 and lines are recorded in [source-ledger.json](source-ledger.json).

## S-ADAPTER

**Portable runtime framework.** The boundary between the mod core and the adapter for a specific game version; the first adapter is USA.

Backed by: project research, raw materials are not published.

## S-ALLY

**Allied AI (faction 1).** Static analysis of driving, guarding, waiting, shooting, IsFriendly and Justice for USA allies, a census of allies in mission data, guard and follow tests in PPSSPP. Not tested on PSP.

Backed by: project research, raw materials are not published.

## S-AUTOSTART

**Fast start autostart.ini.** PFAUTO 1 file: strict parsing, selection of mods for one launch, boot=fast|native, skipping movies and Press START, frontend transitions on the game thread. Tested on a computer and in PPSSPP.

Backed by: project research, raw materials are not published.

## S-BLENDERVEH

**Blender add-on: vehicle export.** Import of .psppve by nodes and export of the whole vehicle back to .psppve; round trip in Blender 4.5 on three vehicles. Not tested in the game.

Backed in the repository by: `tools/blender/io_scene_pspp3d/__init__.py`; `pflib/encode.py`; `tools/blender/sync_vendor.py`.

## S-BUILD70

**Mod settings core limits.** Up to 12 settings fields per feature, the field label limit is the same, the INT slider step as a MOD SETTINGS hint.

Backed by: project research, raw materials are not published.

## S-BUILD77

**Mod settings file rejection in the log.** The file features/<id>.ini is accepted only as a whole; a rejection is written to the log as a line with the reason (format, header, line, feature id, schema, key, value, duplicate key, missing fields). Tested in PPSSPP.

Backed by: project research, raw materials are not published.

## S-ENGINE

**EU engine map.** Subsystem map of EU UCES00019 v1.00 from static analysis. An overview of subsystems, not a full proof of behavior.

Backed by: project research, raw materials are not published.

## S-ENGINV

**Knowledge inventory and static map of the USA ELF.** Summary of what is known about the formats and the engine and a static map of the USA ELF (prototype names 0.04): MSP tags and record sizes, consumers of the mission INP, frame order. Where it differs from S-MISSAPI, S-MISSAPI takes priority.

Backed by: project research, raw materials are not published.

## S-ENGRES

**Engine analysis: resource loading.** Static analysis of the USA ELF and a check in PPSSPP: common loader 0x43D5C, a Weapons.inp replacement through PFMOD 1 reaches the mission INP from the STF.

Backed by: project research, raw materials are not published.

## S-EUUSA

**Transfer of EU addresses to USA.** Matching of EU UCES00019 and USA UCUS98640 functions by code hash, strings, call graph, vtable and order; 5854 matched functions. A map of candidates with confidence, not a proof of behavior.

Backed by: project research, raw materials are not published.

## S-FASTBARS

**Menu bars on fast start.** The transition to the main menu from a settled title screen by writing the page request 0x21D0F8 keeps the semi-transparent menu bars. Tested in PPSSPP.

Backed by: project research, raw materials are not published.

## S-FOLDER

**Loading a file from the mods folder.** Check in PPSSPP on USA: replacement of a resource from an external folder, fallback to the game file and the buffer lifetime after loading. Without a check on PSP.

Backed by: project research, raw materials are not published.

## S-FORMATS

**Format archive.** Research on the game file formats (mostly the European version) and a list of modules; readiness marks need to be checked against the code.

Backed by: project research, raw materials are not published.

## S-FREESHOOT47

**Target lock and shooting at any vehicle.** Static analysis of target lock (input, target list, vehicle checks 2342C and EB73C, factions) and four code words that remove the script and faction bans. Mod code tests and PPSSPP (City02, Freeway01); not tested on PSP.

Backed in the repository by: `pflib/memstick.py`; `pflib/data/mods/game-limits/mod.ini`.

## S-GLPSP65

**game-limits: pause, jump range, damage checks.** Static analysis for the game-limits mod: a pause sign from the game state, zero jump range in the Default, Race and TimeTrial modes, thresholds 27B78, vehicle side F8504, spawn thresholds, damage checks E8C24 and E9054 by the native weapon range. Mod code tests; emulator partly.

Backed in the repository by: `pflib/memstick.py`; `pflib/data/mods/game-limits/mod.ini`.

## S-GUARDBAND

**GE guard band and holes in geometry.** PSP GE clipper rule: a triangle is discarded if a vertex is outside the 0..4096 pixel window, only the near plane is clipped; hence the need to tessellate large geometry.

Backed by: project research, raw materials are not published.

## S-HANDLING

**Vehicle handling through .psppve.** Layout and formulas of handling parameters in .psppve (engine, gears, clutch, suspension, mass) for USA vehicles of class 4Wheel, verified by reading values in PPSSPP. The Vmax registry matches the number for AI, not the player limit.

Backed in the repository by: `pflib/handling.py`.

## S-IDENTITY

**USA and symbol transfer.** Static analysis of USA UCUS98640 1.00 (the ELF SHA256 is given on the compatibility page) and transfer of names from the prototype to the file loader. Addresses from base 0.

Backed by: project research, raw materials are not published.

## S-INP

**INP codec and repeated keys.** INP parsing and writing, Node.pairs with order and duplicates, synthetic tests.

Backed in the repository by: `pflib/script.py`.

## S-JUMPANY

**Jump onto any vehicle.** Vehicle classes and landing points, five boss classes without landing points, the helicopter ban in 27B78, the script veto on seats, replacement of the limousine class, exit from a helicopter and the cause of the Snow06 crash with an extended jump zone. Static analysis, mod code tests and PPSSPP; not tested on PSP.

Backed in the repository by: `pflib/memstick.py`; `pflib/data/mods/vehicle-exit/mod.ini`.

## S-JUSTICEDRAW

**Justice meter drawing.** Static analysis of the meter drawing 0xC7884, sounds 0xC75E4, queue phases 0x464E8 and the event type table 0x4699C; sizes, uv, colors and phases checked against the USA ELF. Event names for the table numbers are not established.

Backed by: project research, raw materials are not published.

## S-LAZYOPEN

**Opening an image without full extraction.** Reading only the image index, extracting files as needed, Export data with cancel and resume. File hashes matched a full extraction.

Backed in the repository by: `pflib/project.py`; `pflib/imgindex.py`; `pftool/cli.py`.

## S-LOADING

**Load priorities.** Static analysis of the EU and USA resource load order: first the active STF, then PAK. One hook does not cover all resources.

Backed by: project research, raw materials are not published.

## S-LOGCFG49

**Mod log and the logging.ini file.** Log switch PSP/MODS/UCUS98640/logging.ini (SGP_LOG 1, logging=0|1), manual editing, backup copy .bak, the log modlog/current.txt and previous runs prev1..prev4. Tested on a computer and in PPSSPP.

Backed by: project research, raw materials are not published.

## S-MISSAPI

**USA mission script API.** Static analysis of the USA ELF: mode and script classes, the factory, 41 vtable slots, a library of 248 functions, global data, Trigger_Handler and a census of tag84 in all 31 USA Mission.stf files.

Backed by: project research, raw materials are not published.

## S-MISSAPI2

**USA mission script API, continued.** Prototypes of the script vtable slots, the tag 75 mission spline and trigger progress, promotion of pool records, hostility from data, replacement of a vtable slot. Static analysis and checks in PPSSPP only with breakpoints and memory reads (City02, Freeway01). Not tested on PSP.

Backed by: project research, raw materials are not published.

## S-MISSDATA

**USA mission data contents.** Census of USA data (ALL.PAK and STF): where each INP lies and how many copies it has, schemas of Missions.inp, GameData.inp, Race.inp, TimeTrial.inp, Resource.inp, Cutscene.inp, contents of the Mission/Race/TimeTrial STF for 31 levels. The EU trees differ.

Backed by: project research, raw materials are not published.

## S-MISSIONS

**Missions and MSP.** Structure of MSP and missions from the EU corpus (City01); the mismatch of the field name +0x00 of tag84 in the tool reader is confirmed by analysis.

Backed in the repository by: `pflib/msp.py`; `pflib/mission.py`.

## S-MODDEPS

**requires= dependencies.** Dependency list of a kind=map package: up to 4 ids, each dependency must be an installed kind=builtin package with status ready; reasons Missing dependency, Dependency not ready, Wrong dependency type.

Backed by: project research, raw materials are not published.

## S-MODLANG

**Mod texts in Russian.** Package file lang/ru.ini (PFLANG 1): description and field labels, ui.* keys only for the language package, conversion of UTF-8 to the font code page. Tested on a computer and in PPSSPP.

Backed by: project research, raw materials are not published.

## S-MODSYS

**Mod system design.** Description based on the mod runtime sources: code layers, mod.ini keys for PFMOD 1, kind=builtin and kind=map, the feature registry, the settings files features/<id>.ini, the startup order of the mod service, rules for new code.

Backed in the repository by: `pflib/memstick.py`; `pflib/pfmod.py`.

## S-PAK

**PAK structure and rebuild.** Structure of the PAK archive from the EU corpus and the tool codec. A byte-identical PAK after rebuild is not promised.

Backed in the repository by: `pflib/pak.py`.

## S-PARTICLES

**Particle system.** Particle registry of 92 slots, the slot equals the effect ID; a mod's own effect is placed in a free slot. Static reading of the USA ELF and a check in PPSSPP.

Backed in the repository by: `pflib/particle.py`.

## S-PFEJ

**Pursuit Force: Extreme Justice and game profiles.** Static analysis of PFEJ (four images), function matching with PF1 USA, STF layout and text; game profiles and PFEJ commands in pf-mod-suite. The emulator and PSP were not used.

Backed in the repository by: `pflib/profile.py`; `pftool/pfej_cmds.py`; `web/pfej_api.py`.

## S-PFPROV

**PFMOD 1 data provider.** Replacement of game files at load time: four file kinds (HUD color, INP, vehicle, texture) checked by path and contents, a budget of 16 resources and 3 MiB, conflict resolved by priority. Tested on a computer and in PPSSPP.

Backed in the repository by: `pflib/pfmod.py`.

## S-PLUGIN

**Loading the runtime with a plugin.** The mod runtime is loaded by a plugin in PPSSPP or on a PSP that runs homebrew, through the kernel module PFK.PRX; a repeated load is rejected; installation through the Mod patch window.

Backed in the repository by: `pflib/loader_install.py`.

## S-PROJECT

**pf-mod-suite project.** Working and original copies of the project (working, pristine), STF and PAK parsing, mounting of containers.

Backed in the repository by: `pflib/project.py`; `pflib/stf.py`; `pflib/pak.py`.

## S-QUICKSTART

**quick-start package.** The quick-start feature, field skip-intro: request of page 2 from a settled title screen and the native START handler 0x15EEC8 on it. Tested in PPSSPP with strict memory.

Backed in the repository by: `pflib/memstick.py`.

## S-REACH

**Reachability.** Rules of the static estimate of the path to a resource; this is not proof of a read in the game.

Backed in the repository by: `pflib/reachability.py`.

## S-RTGUARDS

**Place guards as hashes.** The original words and the neighbor words of replacement places are stored in the runtime as FNV-1a 32 hashes with an offset salt and are bound to game memory at install time; the PRX contains no game instructions.

Backed by: project research, raw materials are not published.

## S-RU-LOCALE

**Language package feature=locale.** Replacement of the game string tables and fonts from one package file: in-place font edits, two copies of the string table, fallback to the original file on any error. Tested in PPSSPP.

Backed by: project research, raw materials are not published.

## S-SAFE47

**Safe mode and reasons in MODS.** Launch with mods disabled by the file safe.txt or L + R + SELECT, a short rejection reason in the package description in MODS. Tested on a computer and in PPSSPP.

Backed by: project research, raw materials are not published.

## S-SCREENFX

**Frame order and drawing under the UI.** Static analysis of the frame function 0xF5FBC, the native untextured 2D path, the GE state mask, the depth and blend wrappers and the material cache; re-checked against the USA ELF. GE time on hardware was not measured.

Backed by: project research, raw materials are not published.

## S-SCRIPTS

**Native mission logic.** Static analysis of the EU and USA mission script factory and their state machines. Not the full scripting language.

Backed by: project research, raw materials are not published.

## S-STF

**STF layout.** STF structure from the corpus and the codec; the +0x10C field as a use flag according to a refined analysis.

Backed in the repository by: `pflib/stf.py`.

## S-SUITE

**PF Mod Suite.** Code and documentation of the pf-mod-suite tool: the pftool CLI, the web editor, the pflib modules. A full game run of all editors is not claimed.

Backed in the repository by: `pyproject.toml`; `README.md`; `pftool/cli.py`; `web/server.py`.

## S-SUITEP1

**File copies and PFMOD 1 export.** Search for all copies of a path in ALL.PAK and mission STF files, INP comparison by tree, edit synchronization and export of a PFMOD 1 package. The exported package is tested in PPSSPP.

Backed in the repository by: `pflib/copies.py`; `pflib/pfmod.py`; `web/pfmod_api.py`.

## S-SUITEPATCH2

**Runtime kit and automatic install location search.** Search order for kit.json, check of kit files by size and SHA256, the condition for Install mods being active, search for install locations by reading only.

Backed in the repository by: `pflib/kit.py`; `pflib/stickfind.py`.

## S-SUITEPATCH3

**Bundled mods in the Mod patch window.** Checkboxes for bundled mods on plugin install, removal of unchecked packages only when they match the bundled files.

Backed in the repository by: `pflib/memstick.py`; `pflib/loader_install.py`; `web/server.py`; `web/static/index.html`.

## S-SUITEPATCH4

**Install location order.** Order of locations in the list: own PPSSPP, PSP cards, running emulators; running ones are not selected automatically.

Backed in the repository by: `pflib/stickfind.py`.

## S-SUITETWEAKS

**Tweaks and bundled mods.** Writing fps.ini, settings.ini, features/<id>.ini and bundled mod packages to the memory stick in the mod runtime formats; checked by tests on synthetic data.

Backed in the repository by: `pflib/memstick.py`; `web/server.py`.

## S-TAKEDOWN47

**Takedown.** Static analysis: conditions 41840, scene start 42FF4..432E8, states TAKEDOWN and TAKENDOWN, callback and transition table, clip selection 1AE3C, sampling 1A02F4, clip events, cameras 0x217A60 and 0x217A6C, exit 3A3A8. PPSSPP: a changed Male1_OnFoot.anp loads; the takedown itself was not tested on screen or on PSP.

Backed in the repository by: `pflib/anim.py`; `pflib/msp.py`.

## S-TEXTURE

**PSPPTX and texture replacement.** PSPPTX layout from the European version corpus, codec and encoding tests; check the specific pixel format separately.

Backed in the repository by: `pflib/texture.py`.

## S-TGTRANGE

**Lock-on range.** Static analysis: the weapon mode range mode+4 through 132D0C limits the lock on vehicles and characters and the bullet path; from a vehicle the zone is a sphere by 3D distance, on foot also a cone from the camera. PPSSPP (City02): the list boundary matched the pistol range of 50.

Backed by: project research, raw materials are not published.

## S-TGTRANGE-MOD

**Player lock-on range multiplier.** Four code words (EBCB8, EBF34, E450C, E4510) and two stubs multiply the lock-on range and bullet path only for the player, 25..400 %. Mod code tests and PPSSPP: at 100 % as without the mod, at 300 % lock up to 150 m.

Backed in the repository by: `pflib/memstick.py`.

## S-UI-RE

**Game UI, Justice and particles: static analysis.** Static analysis of the USA executable: a frontend of 22 pages and the pause menu, a HUD from a container of 32 elements, 2D drawing and text, the game style, the Justice meter, particle limits. The emulator and PSP were not used.

Backed in the repository by: `pflib/textdat.py`.

## S-VEHJUMP

**Vehicle jump.** Static analysis and PPSSPP (City02, Freeway04): target list by 8 sectors and thresholds 27B78, range from the game mode, seat and landing point flags, states 10/11/12, trajectory 3C2B0, invulnerability in flight, AI boarding. Not tested on PSP.

Backed by: project research, raw materials are not published.

## S-VEHREGDATA

**Vehicle registry from game files.** The .psppve header, table names from the Resource.INP of levels, comparison with the game table on five images; a reachability check mode without the path list of the executable.

Backed in the repository by: `pflib/vehicle_registry_data.py`; `pflib/vehicles.py`; `pflib/reachability.py`.

## S-VEHVIEW

**3D display of vehicles.** Mesh group scale, morph vertex stride, a display list shared by several nodes, float positions and left-handed space; static analysis of the USA drawing code and a check on all 56 models.

Backed in the repository by: `pflib/model.py`; `pflib/vehicles.py`.

## S-VEHVIEW2

**Vehicles in the web editor.** Walk over all records of the vehicle table, damage from the part table and the game code, color of materials without a texture, import of .psppve into Blender by nodes. There are no emulator frames.

Backed in the repository by: `pflib/model.py`; `pflib/vehicles.py`; `web/server.py`.

## S-VXFREEAIM

**vehicle-exit: shooting on foot without a target.** The fire word group (0x42BB8, 0xEBBE0) allows fire without a target only for the player who exited; the vehicle-exit rejection line with reason codes. Tested in PPSSPP.

Backed by: project research, raw materials are not published.

## S-VXJUSTICE

**vehicle-exit: Triangle with a full Justice meter.** In a vehicle Triangle goes to the native Justice healing if the meter is full (check 0x46288); otherwise it exits the vehicle. Tested in PPSSPP.

Backed by: project research, raw materials are not published.

## S-WORLDRE

**Limits of the road network and placement analysis.** Narrow analysis of selected files: the MSP reader does not give tag71 nodes and edges, the overall tag71 counters are wrong, placement slots are not live entities, the static road graph is not an active AI route.

Backed in the repository by: `pflib/msp.py`.
