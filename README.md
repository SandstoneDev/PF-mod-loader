![PF-mod-loader](assets/banner.png)

# PF-mod-loader

A mod loader and modding suite for a PSP action game: the mod runtime as a plugin, file editors and mod
packages. Your game image is never changed. The tool inside is called PF Mod Suite (package
`pf-mod-suite`).

Compatibility: Pursuit Force, USA, UCUS98640, version 1.00. Requires a PSP that runs homebrew, or
the PPSSPP emulator.

## What you download (Releases page)

- **Mod runtime kit** (`pf-mod-runtime-kit-<build>.zip`): the plugin itself (PFMODS.PRX, PFK.PRX,
  SDBG.PRX) with its `NOTICE.txt`.
- **The tool** (`PF-mod-loader-<version>.zip`): this repository as an archive, with the installer
  window that puts the plugin and the mods on your memory stick.
- **Mods**: `game-limits`, `graphics`, `vehicle-exit`, `quick-start`, one `.zip` each.

## Install the plugin

1. Install the tool: unpack it, run `pip install .` in its folder (Python 3.10 or newer), then
   `python -m uvicorn web.server:app --port 1337` and open http://localhost:1337.
2. In the tool open **Mod patch** and choose the downloaded kit under **Mod runtime kit** (the `.zip`
   itself, or the folder you unpacked it to). The tool finds the PPSSPP memory stick folder and a
   connected PSP memory stick by itself.
3. Tick the mods you want and press **Install mods**: the plugin goes to `PSP/PLUGINS/pfmods/` on
   PPSSPP or to `SEPLUGINS/pfmods/` plus one line in `SEPLUGINS/PLUGINS.TXT` on a PSP. You can also
   unpack a mod `.zip` into `PSP/MODS/UCUS98640/` by hand.
4. **PPSSPP:** turn plugins on in the system settings (`[General] EnablePlugins = True`).
   **PSP with ARK:** this game needs high memory and two caches off. Add these three lines to the
   active ARK settings file (on ARK-5, `PSP/SAVEDATA/ARK_01234/SETTINGS.TXT`):

   ```
   UCUS98640, highmem:forcemax, on
   UCUS98640, infernocache, off
   UCUS98640, mscache, off
   ```

   Without high memory the mods do not load and the game starts without them. High memory was
   tested on a PSP with the global line `always, highmem:forcemax, on`; the line for this game only
   follows the same form. The second line frees about 8 MB of memory (the image cache otherwise
   lives in the game's memory); the third keeps reads of map files from the memory stick intact. If the mods do not load on a PSP, look at
   `SEPLUGINS/pfmods/pfk.txt` and `SEPLUGINS/pfmods/bootstrap.rec`.
5. Start the game, open the **MODS** menu and turn the mods on. If something goes wrong, send only the
   mod log (see the quick start page). Never send saves, game images or game files.

Tested in PPSSPP. Release runtime build 80 tested on a PSP 3000 (6.61, ARK) with high memory set by the
global line `always, highmem:forcemax, on`, and with `infernocache` and `mscache` off for this game. The
per-game highmem line follows the same form but was not tested.

Step by step, with the log location: [wiki/en/quick-start.md](wiki/en/quick-start.md)
(по-русски: [wiki/ru/quick-start.md](wiki/ru/quick-start.md)).
All documentation, including how mods are made: [wiki/en/README.md](wiki/en/README.md)
(по-русски: [wiki/ru/README.md](wiki/ru/README.md)).
Instructions for AI coding agents: [AGENTS.md](AGENTS.md).

## What is in this repository

- `pflib/`, `pftool/`, `web/`: the tool (Python library, command line, web UI).
- `pfmcp/`: an MCP server that exposes the tool to AI agents.
- `pftrainer/`: a live value editor for PPSSPP over its debugger WebSocket.
- `tools/blender/`: a Blender add-on for the game's model format.
- `wiki/en/` and `wiki/ru/`: technical documentation on the game's formats, the engine, the mod system
  and making mods, in English and in Russian (the same pages in both).
- `tests/`: tests on synthetic data. Tests on your own game data run when you set `PF_GAME_DIR`
  (and `PFEJ_DATA` for the second game); without them they are skipped.

The mod runtime kit is not part of this repository; its licences are in the `NOTICE.txt` inside the
kit archive.

## What is not in this repository

No game data of any kind: no disc images, no game executables or modules, no extracted or
converted game files, no saves. Everything the tool makes from game data is made on your machine
from your own copy of the game, for your own use. Do not share it.

## Licence

Code: MIT ([LICENSE](LICENSE)). Wiki text: CC BY 4.0 ([LICENSE-wiki](LICENSE-wiki)).
Third-party components and the banner: [NOTICE](NOTICE).

This project is not affiliated with, endorsed or sponsored by the game's publisher, its developer
or Sony Interactive Entertainment. Game titles are used only to describe compatibility.
