# Instructions for AI agents

This file is for AI coding agents (and people) working in this repository. Read it before you change
anything. The wiki exists in English (`wiki/en/`) and Russian (`wiki/ru/`) with the same pages; file
names, APIs and commands are the same in both.

## What this repository is

- **The tool** (Python): `pflib/` (codecs of the game's file formats, the project model, mod packages,
  the plugin installer), `pftool/` (command line), `web/` (web UI with editors and the Mod patch
  window), `pfmcp/` (MCP server), `pftrainer/` (live values over the PPSSPP debugger),
  `tools/blender/` (Blender add-on). Entry points: `pftool --help`,
  `python -m uvicorn web.server:app --port 1337`.
- **The mod runtime** is a PSP plugin (PFMODS.PRX with the loaders PFK.PRX and SDBG.PRX). It is not in
  this repository: it is released as a kit archive on the Releases page. The tool installs it from that
  kit (`pflib/kit.py`, `pflib/loader_install.py`, `pflib/memstick.py`). The game image is never changed.
- **Mods** are folders in `PSP/MODS/UCUS98640/<id>/` with a `mod.ini`. The bundled ones live in
  `pflib/data/mods/`. How packages, features, settings and the mod log work: `wiki/en/mod-system.md`.
- **The wiki** (`wiki/en/`, Russian `wiki/ru/`): formats, engine, mod system. Start at `wiki/en/README.md`.

## How to make and check a mod

1. Read `wiki/en/mod-system.md` (package kinds, `mod.ini`, features, settings files, log) and
   `wiki/en/data-mod.md` or `wiki/en/texture-mod.md` for data mods.
2. Data mods: open your own game image in the tool (`pftool open --lazy <image> <project>` or the web
   UI), edit, export a package from the Mod package window. Formats: `wiki/en/formats.md`, `wiki/en/pak.md`,
   `wiki/en/stf.md`, `wiki/en/inp.md`, `wiki/en/pspptx.md`.
3. Install with the Mod patch window (plugin plus ticked mods) or copy the package folder by hand.
   Check the mod log `PSP/SGPROBE/UCUS98640/modlog/current.txt` (`wiki/en/quick-start.md`,
   `wiki/en/troubleshooting.md`).
4. Tests: `pip install ".[dev]"`, then `pytest`. Tests use synthetic data; tests that need the
   user's own game data skip unless `PF_GAME_DIR` (and `PFEJ_DATA` for the second game) is set.
5. Wiki changes: change the page in both languages, then
   `python docs/wiki/audit.py --tree wiki/en --metadata-only` and `python docs/wiki/audit.py --tree wiki/ru --metadata-only`
   must pass (links, anchors, page format, source catalog). Rules for text: `wiki/en/CONTRIBUTING.md`.

Useful pages: [engine map](wiki/en/engine-map.md), [resource loading](wiki/en/resource-loading.md),
[missions](wiki/en/missions.md), [UI and HUD](wiki/en/ui.md), [particles](wiki/en/particles.md),
[vehicle jump](wiki/en/vehicle-jump.md), [targeting](wiki/en/targeting.md), [takedown](wiki/en/takedown.md),
[tools](wiki/en/tools.md), [glossary](wiki/en/glossary.md).

## Rules

- **No game data** in the repository or in issues: no disc images, executables or modules of the game,
  extracted or converted files, saves, memory dumps, long hex or byte tables copied from the game.
  Everything made from game data is made on the user's machine from the user's own copy.
- **No decompiler output** and no code rewritten line by line from it. Describe behaviour, formats,
  addresses and formulas in your own words.
- **No console SDK material** (headers, libraries, documentation), firmware or keys, and no links to
  places that offer games, firmware or keys.
- **Keep all content suitable for a general audience.** Only the mods of this project belong here.
- **Mods are installed as a plugin.** Do not add tools that patch or rebuild the game executable or
  produce patched game images for others.
- No personal paths, user names or e-mail addresses in code, tests or docs.
- New third-party code or art: say where it comes from and its licence, and add it to `NOTICE`.
