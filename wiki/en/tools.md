# Tools

**Language:** English · [Русский](../ru/tools.md)

[Home](README.md) · [Getting started](getting-started.md) · [Quick start](quick-start.md)

Reviewed: public snapshot 2026-12-15. Basis: pf-mod-suite code and its tests. Sources: [S-SUITE](sources.md#s-suite), [S-PROJECT](sources.md#s-project).

Compatibility: Pursuit Force USA UCUS98640 1.00 ([versions](compatibility.md)); some commands also work with Pursuit Force: Extreme Justice ([PFEJ](#pfej)).

| Component | Purpose | Before use |
|---|---|---|
| `pflib` | Python format codecs and project logic | Check the module API, the file variant and the tests |
| `pflib.handling` | Handling of 4Wheel USA vehicles through `.psppve`: `fields`, `show`, `make` ([S-HANDLING](sources.md#s-handling)) | The package contains a modified game file and is not published |
| `pflib.profile` | Game profile: PF1 or PFEJ, PAK set, STF layout, capabilities ([S-PFEJ](sources.md#s-pfej)) | PF1 editors are disabled for PFEJ |
| `pftool` | CLI: open, build, replace, restore, individual codecs | `pftool --help` and the command help |
| Web editor (`web`) | File tree, preview, editor hubs, Build, Mod patch, Mod package, Tweaks | A new project folder or an explicit open of an existing one |
| Blender add-on | Import of models, skeleton, skinning, animations; export of vertex positions (`.pspp3d`, vehicles `.psppve`) | Add-on version and a supported container |
| `pfmcp` | MCP server that automates the same operations | The same responsibility for the project folder as in the UI |
| `pftrainer` | Link to the PPSSPP debugger (`trainer-probe`, `trainer-cheats`) | Your own address calibration in the running game |

## Installation and launch

Python 3.10 or newer is required. In the tool folder (the unpacked PF-mod-loader archive or a clone of the repository):

```
pip install .
python -m uvicorn web.server:app --port 1337
```

Then open `http://localhost:1337` in a browser. For tests, install the variant with development dependencies: `pip install ".[dev]"`, then run `pytest`.

## pftool CLI

```
pftool open <image.iso|image.cso> <project folder>       # full extraction and pristine copy
pftool open --lazy <image> <project folder>              # index only, files are extracted when needed
pftool export <project folder>                           # lazy project: extract everything, resumable
pftool ls <project folder>
pftool replace <project folder> <path> <new file>
pftool restore <project folder> <path>
pftool restore-all <project folder>
pftool build <project folder> <out.iso|out.cso>
pftool pak-unpack <ALL.PAK> <folder>
pftool pak-repack <folder> <source.PAK> <out.PAK>
pftool tweak <project folder> <key> <value>              # GameData.inp value
pftool tweak-preset <project folder> <name>              # no_traffic | all_traffic | game_mode_1
pftool tex-encode <new.png> <source.pspptx> <out.pspptx>
pftool model-encode <source.pspp3d> <edit.obj> <out.pspp3d>
pftool rig-info <file.chpsp>
pftool anim-info <file.anp>
pftool at3-wav <file.at3> <file.wav>
pftool bank-extract <file.vib> <file.vdb> <folder>
pftool vehicle-registry <project or data folder> [--json] [--table-names]
```

`open` in the CLI is not a safe way to reconnect to an existing project: the command recreates the working directories. To continue work, open the existing folder in the UI. `restore-all` resets all edits; do not use `pristine/` as a place for editing.

`build` assembles a new image file from the source image and the project edits. The source image does not change, and the tool does not touch the game executable. The built image contains game data: it is for yourself only, not for distribution.

## Opening an image without full extraction

Open image in the web editor reads only the image index: the ISO directory and the PAK indexes, usually in about a second. A file is extracted into the project folder when an editor opens it; edits stay there. The index is cached in `<project>/image-index.json` and reused when the same image is opened again into the same folder. Source bytes are taken from the image, so the image must stay in place (Build needs it in any case).

Export data extracts all files (PAK entries into `<pak>__unpacked/`, the PAK files themselves stay in the image) with progress, cancel and resume from the point where it stopped; edits are not overwritten. Size: about 1 GiB for PF1 and about 1.5 GiB for PFEJ. CLI `pftool open` and MCP `pf_open` by default extract everything in the old layout (`working/` and `pristine/`) in one pass; a CSO is decompressed once and as a stream. `pftool open --lazy` reads only the index, `pftool export` extracts the rest.

The hashes of all files after a lazy open are equal to a full extraction; lazy and full rebuilds of ALL.PAK are byte-identical. An unchanged `MusicPSP.pak` stays as in the image during the build. [S-LAZYOPEN](sources.md#s-lazyopen).

## Toolbar and editors

Top toolbar: Open image, Mod patch, Export data, Build, Restore all, Mod package and the Editors menu with the groups World (vehicles, weapons, characters, missions), Text (dialogues, UI texts), Game (Tweaks) and Help.

Vehicle hub (Editors, World). The 3D view assembles the model by nodes, as the game does: mesh groups, scale, morphs, left-handed space ([layout](formats.md#vehicle-models-mesh-groups-morphs-space)). Parts without a texture get the color of their material. The Damage slider shows damage from the part table of the file: bodies blend toward the crushed shape, other parts switch mesh groups. This is a preview only: in the game each part has its own damage. Vehicle table entries without a model file (in USA id 10 and 20) are shown with the caption "No model in the game data"; this is not a project error. [S-VEHVIEW2](sources.md#s-vehview2).

Blender add-on 0.4.10 imports `.psppve` by nodes: each part is a separate object with its own matrix under an empty with an X mirror; an armature is built only for `.chpsp` characters. Export from the empty or from any part writes the whole vehicle back to `.psppve`: the vertices of each part go into its own submesh, into node space through the inverse node matrix with the group scale and with the file quantization; the crushed morph copy is shifted the same way. Without edits the file matches the source byte for byte. The vertex count of a part must not change, the part must stay inside the cube of its node, and only positions are written. The round trip was checked in Blender 4.5 on CivSaloon, CivBoat and PoliceHeli (error within one quantization step); the edit was not tested in the game. [S-BLENDERVEH](sources.md#s-blenderveh).

## Tweaks and bundled mods

The Tweaks tab works even without an open image: it writes directly to the PSP memory stick or to the memstick folder of the emulator in the mod runtime formats ([file formats](formats.md#settings-files-on-the-memory-stick)):

- `PSP/SGPROBE/UCUS98640/fps.ini`: 30, 60 or unlimited FPS;
- the package line in `PSP/MODS/UCUS98640/settings.ini` (`PFMODSET 1`; lines of other packages are kept);
- `PSP/MODS/UCUS98640/features/<id>.ini` with all fields of the feature schema;
- bundled mod packages from `pflib/data/mods` and the skip-intro checkbox.

Writing goes through `.tmp`, the previous valid file goes to `.bak`. A foreign or invalid file is replaced only after confirmation in the UI and stays next to it as `.old`. Code: `pflib/memstick.py`. [S-SUITETWEAKS](sources.md#s-suitetweaks).

Bundled mods only configure the game:

| Package | Schema | Fields |
|---|---|---|
| game-limits | 4 | jump onto any vehicle, custom jump zone (`jump-zone-pct` 25..4000 %, native 100), zone display, shooting at any vehicle, lock-on range (`range-pct` 25..400 %), lock zone display, `jump-no-traffic` (jumps only onto enemies and mission targets), `instant-kill` |
| graphics | 1 | `draw-dist` 500..1024 (native 500), `fog-mode` 0 native, 1 far, 2 no fog, `curve-quality` 0..3 |
| vehicle-exit | 1 | exit from a stopped vehicle with Triangle and return; `jump-helicopter`, `jump-any-seat`, `boss-landing` (default 0) |
| quick-start | 1 | `skip-intro`: the title, the movie and Press START lead straight to loading the save |

The schema and field bounds in `pflib/memstick.py` must match the runtime: the runtime does not accept a settings file of a different schema or a value outside its bounds. quick-start requires a runtime with this feature; on a runtime without it the package gets the status "Feature not in this runtime", and the UI shows this. Mechanics: [vehicle jump](vehicle-jump.md), [target lock](targeting.md), [mod system](mod-system.md).

## Mod patch window: installing the runtime as a plugin

The mod runtime is installed only as a plugin: the game image and its executable do not change. Mod patch window, Install mods button: choose a location and check the bundled mods.

| Target | Installed to | What the user needs |
|---|---|---|
| PPSSPP | `PSP/PLUGINS/pfmods/` in the memstick folder of the emulator: `PFMODS.PRX`, `SDBG.PRX` and `plugin.ini` (`[games] UCUS98640 = true`, `memory = 64`) | Enable plugins in the PPSSPP settings |
| PSP | `SEPLUGINS/pfmods/` (`PFK.PRX`, `PFMODS.PRX`, `SDBG.PRX`) and one line `UCUS98640, <device>:/SEPLUGINS/pfmods/PFK.PRX, on` in `SEPLUGINS/PLUGINS.TXT`; the kernel `PFK.PRX` loads the runtime when the game module starts | A PSP that runs homebrew and plugins; high memory for the game |

`memory = 64` in `plugin.ini` gives the game high memory in PPSSPP, which the runtime needs. Other lines of `PLUGINS.TXT` are kept. The runtime detects the load mode itself (PPSSPP plugin or plugin on PSP) and refuses a double load. Disabling writes `UCUS98640 = false` to `plugin.ini` or `off` to the `PLUGINS.TXT` line; files are not deleted. [S-PLUGIN](sources.md#s-plugin).

The tool finds the install location itself (`pflib/stickfind.py`, read-only): PPSSPP installed in Program Files (with the `installed.txt` rule) or a portable one with a `memstick` folder next to it, `Documents/PPSSPP`, removable drives with a `PSP` folder in the root, running emulators. Order in the list: your own PPSSPP, then PSP cards, then running emulators; running ones are marked and are not selected automatically. The default is the previous choice of the user or the first location that is not a running one. Fallback Other folder: the folder that contains `PSP/`. [S-SUITEPATCH4](sources.md#s-suitepatch4).

Runtime files come from a kit: `kit.json` with the list of files, their sizes and SHA256, next to it the PRX modules and `NOTICE.txt` with licenses. The kit is not part of the repository: it is downloaded as an archive from the Releases page. In the Mod patch window the Mod runtime kit field accepts the kit folder, its `kit.json` or the downloaded `.zip` itself (File and Folder buttons). The folder of an unpacked archive may contain the kit in a single subfolder. A `.zip` archive is unpacked once into `kits/<SHA256 prefix>/` in the user data folder (`pflib.kit.resolve`). The choice is remembered in the browser. Without a selected kit the tool uses the `PF_PATCH_KIT` variable, then `pflib/data/kit/kit.json`, then `kit/kit.json` in the user data folder. Each file is checked against `kit.json`; a kit with a file whose hash matches a known game file is not accepted. The Install mods button is active when the kit contains a runtime with plugin loading (for PSP also `PFK.PRX` with a size and SHA256 check). Without a kit, a hint under the field says: download the kit from the Releases page and select it. For a PSP location the window shows the three ARK settings lines (highmem and two caches) from the [quick start](quick-start.md). [S-SUITEPATCH2](sources.md#s-suitepatch2).

The mod checkboxes in the same window show the same fields as Tweaks; the state is read from the selected location. Install mods installs the plugin and the checked packages in one request. Unchecking an installed package removes it after confirmation: only files equal to the bundled ones and empty folders are erased; modified and foreign files stay, the package line leaves `settings.ini`, `features/<id>.ini` is not touched. Writing goes through `pflib/memstick.py` and `pflib/loader_install.py` with the same `.tmp`, `.bak` and confirmation rules as Tweaks. [S-SUITEPATCH3](sources.md#s-suitepatch3).

Checked: full regression in plugin mode on a clean USA image in PPSSPP with strict memory access checks; release runtime 80 loads as a plugin in PPSSPP. Release runtime 80 was tested on a PSP 3000 (6.61, ARK): high memory is set by the global line `always, highmem:forcemax, on`, the `infernocache` and `mscache` caches are disabled for this game. The highmem line for this game only is written on the same pattern and was not tested. On PSP the game needs high memory (`highmem`) and disabled ARK caches, see [quick start](quick-start.md).

## Data mods: copies, PFMOD 1 and handling

Checked: pytest and a browser on a synthetic and a small test project, PPSSPP for handling; PSP was not tested. [S-SUITEP1](sources.md#s-suitep1), [S-HANDLING](sources.md#s-handling).

File copies. One logical path is stored in ALL.PAK and in mission STF files, and a mission takes the file from its own STF first ([resource loading](resource-loading.md)). An edit of one copy, for example `weapons.inp` in ALL.PAK, changes 1 of 7 copies. `pflib/copies.py` finds all copies of a path and the place the game takes them from. INP files are compared by the parsed tree, because the bytes of copies in ALL.PAK and STF differ while the tree is the same. The edit is written to all copies with the same original content; copies with different content are skipped and shown. The STF member index is cached in the project folder (`stf-index.json`).

PFMOD 1 export. `pflib/pfmod.py` checks the package against the runtime rules: `mod.ini`, resource kinds and their content, budget. The Mod package panel in the web editor shows the edits, their copies and the warning "N copies still original", writes the edit to the copies and exports the package folder ([data mod](data-mod.md#pfmod-1-package)). The package contains modified game files: it stays with the user and is not published. Checked: the exported package with the edit Handgun MaxRange 50 → 88 gave MaxRange 88 in City02 in PPSSPP.

Handling. `pflib.handling` edits driving parameters in `.psppve`: engine, gearbox, final drive, clutch, steering, brakes, suspension, mass. `python -m pflib.handling fields` gives the list of fields; the package is built from your own image:

```
python -m pflib.handling make --iso my-game.iso --vehicle Pursuit --out my-mod --id my-handling --set final_drive=2.4 --scale spin_gear=1.3
```

The result is installed as a PFMOD 1 package. Only the 4Wheel kind is edited (34 USA vehicles); bikes, boats and helicopters are refused. Linked fields (1/ω_max, inverse mass, inertia, suspension preloads) are written together. The edit applies to all copies of the model in the mission, including AI.

PPSSPP: Freeway01, acceleration from a standstill, one package per process. Speed in world units per second; two stock runs matched.

| Edit | 0→40 | Steady speed |
|---|---|---|
| stock | 3.42 s | 58.1, 5th gear |
| final drive 2.8 → 2.0 | 1.50 s | 66.5 |
| in-gear spin-up ×2 | 1.77 s | 71.2, 6th |
| ω_max ×1.25 | 2.74 s | 70.1 |
| 5th gear upshift threshold 0.90 → 0.80 | 3.45 s | 65.4, 6th |

Turning, clutch, brakes and mass in motion, and the AI reaction to the changed Vmax were not tested.

## PFEJ

Checked: pf-mod-suite code and static analysis; the emulator and PSP were not used for PFEJ. [S-PFEJ](sources.md#s-pfej). How the games are similar: [versions and compatibility](compatibility.md#pursuit-force-extreme-justice).

Game profile. `pflib.profile` identifies the image by DISC_ID from PARAM.SFO, then by UMD_DATA.BIN and the disc structure (`ALL.PAK` in PF1, `MAIN.PAK` in PFEJ). `GameProfile` stores the differences between the games: PAK list, data root, STF layout, text codec, capabilities. The profile is passed to modules as a parameter; there is no global mode. `pftool open` writes the profile to `project.json`.

`python -m pftool.pfej_cmds profile <image or project folder>` shows the profile. The commands `stf-ls`, `stf-unpack`, `stf-pack`, `stf-convert` work with the STF of both games; there are text export and import (`text-export`, `text-import`), movie subtitles (`sub2srt`, `srt2sub`), INP reading and writing (`inp-dump`, `inp-write`). The build rebuilds STF in the original wrapper (gzip or uncompressed), MAIN.PAK by the index from `pristine/`, and the ISO as a stream. PF1 editors (vehicles, weapons, tweaks, trainer, PFMOD) are disabled for PFEJ. Whether the game accepts a recompressed STF must be checked in an emulator on your own image.

## Vehicle registry from game files

The vehicle registry is built from the game data files: `pflib/vehicle_registry_data.py`, command `pftool vehicle-registry <project or folder> [--json] [--table-names]`. From the header of each `.psppve` it takes the vehicle number, the model path, the physics kind and the body shape ([header](formats.md#vehicle-models-mesh-groups-morphs-space)). Table names are optionally read from the `Resource.INP` of the levels (`--table-names`, slower: all STF files are read). Numbers and paths match the game table for 56 of 56 models in five images (USA, EU, Korea, Japan, EU beta), names for 55 of 56 without `--table-names` and 56 of 56 with it.

The data files do not contain the vehicle class, its sound bank or the two table entries without a model file (USA id 10 and 20): they exist only in the game executable. Therefore the Vehicles hub shows vehicles by number, name, model and kind, while sound, animation, driver pose and camera are empty. Without the list of paths from the game executable, the check "will the edit reach the game" sets UNKNOWN with low confidence where that list would decide: the PAK and STF index does not replace it (ALL.PAK has 1626 files, far fewer are loaded by name from code). [S-VEHREGDATA](sources.md#s-vehregdata), [S-REACH](sources.md#s-reach).

## Tests

By default `pytest` does not need game files: it uses synthetic data. Tests on real data are skipped with a reason until you point to your own copy:

| Variable | What | Tests |
|---|---|---|
| `PF_GAME_DIR` | Folder with the unpacked data PAK (`PF_GAME_DIR/Data/...`, from `pftool pak-unpack ALL.PAK`); music in `PF_GAME_DIR/Music` | Format decoders on real files |
| `PF_FFMPEG` | ffmpeg (or ffmpeg in `PATH`) | `.at3` to WAV |
| `PFEJ_DATA` | Unpacked Extreme Justice data (`$PFEJ_DATA/pak/<key>/...`) | Round-trip checks of the PFEJ corpus |

`python sweep_formats.py [folder]` runs all decoders over a data folder (`PF_GAME_DIR` by default).

## How to choose a tool

For a normal resource replacement, the editor and a build of your own image or a PFMOD 1 package are enough. Bundled mods provide ready game settings. A static INP editor does not mean live updates in the running game. New support for a format or a game is separate engineering work.

Old QuickBMS scripts and standalone utilities are useful as independent readers, but they do not replace the current project pipeline. Third-party executable utilities are not bundled.
