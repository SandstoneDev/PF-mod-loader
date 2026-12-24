# Quick start

**Language:** English · [Русский](../ru/quick-start.md)

[Home](README.md) · [Tools](tools.md) · [Troubleshooting](troubleshooting.md)

Reviewed: public snapshot 2026-12-15. Basis: [installing the runtime as a plugin](sources.md#s-suite), [mod log](sources.md#s-logcfg49), [safe mode](sources.md#s-safe47).

A page for players: how to install mods in five steps. You need your own copy of Pursuit Force (USA, UCUS98640, version 1.00) and either the PPSSPP emulator or a PSP that runs homebrew. The game image is not changed.

## 1. Install the tool

You need Python 3.10 or newer. In the tool folder (the unpacked PF-mod-loader archive or a clone of the repository):

```
pip install .
python -m uvicorn web.server:app --port 1337
```

Then open `http://localhost:1337` in a browser. On Windows, `run_editor.bat` does the same.

## 2. Install the mod runtime as a plugin

The mod runtime (kit: `kit.json`, modules PFMODS.PRX, PFK.PRX and SDBG.PRX, `NOTICE.txt`) is downloaded as a `.zip` archive from the repository's Releases page. In the tool, open **Mod patch** and in the **Mod runtime kit** field select the downloaded `.zip` (File button) or the folder where you unpacked the archive (Folder button). The tool remembers the choice. Until a kit is selected, the **Install mods** button is disabled.

The tool looks for the PPSSPP memory stick folder and a connected PSP memory stick by itself; if it finds neither, select the folder manually (the one that contains `PSP/`).

- **PPSSPP.** The files go to `PSP/PLUGINS/pfmods/`. Enable plugins in PPSSPP's system settings (in `ppsspp.ini` this is `[General] EnablePlugins = True`), then start the game as usual.
- **A PSP that runs homebrew.** The files go to `SEPLUGINS/pfmods/`, and one line for UCUS98640 is added to `SEPLUGINS/PLUGINS.TXT`. The other lines of that file are not changed.

  In the ARK settings, enable high memory for this game and turn off two caches: add three lines to the active ARK settings file (for ARK-5 this is `PSP/SAVEDATA/ARK_01234/SETTINGS.TXT`). The Mod patch window shows the same lines when a PSP memory stick is selected.

  ```
  UCUS98640, highmem:forcemax, on
  UCUS98640, infernocache, off
  UCUS98640, mscache, off
  ```

  - `highmem:forcemax, on` is required: without high memory the mods do not load, and the game runs without mods. On PSP, high memory was tested with the global line `always, highmem:forcemax, on`; the per-game line follows the same form.
  - `infernocache, off` frees about 8 MB of memory: without this line the image cache takes game memory, and the mods do not get enough.
  - `mscache, off` is needed so that reading map files from the memory stick does not get corrupted.

  If the mods did not load on PSP, the loader writes the reason to `SEPLUGINS/pfmods/pfk.txt` and `SEPLUGINS/pfmods/bootstrap.rec`: you can send them together with the mod log.

  Tested: release runtime 80 in PPSSPP, and on a PSP 3000 (6.61, ARK) with high memory set by the global line `always, highmem:forcemax, on` and the `infernocache` and `mscache` caches turned off for this game. The per-game highmem line follows the same form but was not tested.

Reinstalling never deletes files the tool did not install: if the memory stick already has another file with the same name, the tool asks whether to replace it and keeps the old one next to it with the `.old` extension.

## 3. Add mods

Mods live in `PSP/MODS/UCUS98640/`, each in its own folder with a `mod.ini` file ([package structure](mod-system.md)).

- The bundled mods (Game limits, Graphics, Vehicle exit, Quick start) are easiest to tick in the same **Mod patch** window and then press **Install mods**. Unticking an installed mod removes only the files of its package.
- A mod downloaded separately is unpacked into `PSP/MODS/UCUS98640/<mod folder>/` so that `mod.ini` lies directly in that folder.

## 4. Enable mods in the game

Start the game, open the **MODS** menu and enable the mods you want, then **SAVE**. Mod settings open in **MOD SETTINGS** (in the pause menu) or with the Triangle button on a mod in the MODS list. If a mod did not load, the first line of its description in MODS names the reason.

If the game behaves strangely, you can start it once with mods turned off: create the file `PSP/SGPROBE/UCUS98640/safe.txt` (any content) and start the game. The saved mod selection does not change. To go back, delete `safe.txt`.

## 5. Mod log on error

Writing the log to the memory stick is enabled by the file `PSP/MODS/UCUS98640/logging.ini`:

```
SGP_LOG 1
logging=1
```

`logging=0` turns writing off. After the game starts, the log is in `PSP/SGPROBE/UCUS98640/modlog/current.txt`, logs of previous runs are next to it in `prev1` ... `prev4`.

If something does not work, send **only** `modlog/current.txt` and describe what you did: which mods are enabled, where in the game the error happened, PPSSPP or PSP. Do not send saves, game images, game files or other files from the memory stick.

More about the reasons for failures: [troubleshooting](troubleshooting.md).
