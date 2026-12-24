# Changing an INP parameter

**Language:** English · [Русский](../ru/data-mod.md)

[Home](README.md) · [INP](inp.md) · [Resource loading](resource-loading.md) · [Mod system](mod-system.md)

Reviewed: public snapshot 2026-12-15. Basis: pf-mod-suite code and tests in PPSSPP. Sources: [S-INP](sources.md#s-inp), [S-SUITEP1](sources.md#s-suitep1), [S-PFPROV](sources.md#s-pfprov), [S-FOLDER](sources.md#s-folder).

Compatibility: current INP codec; the effect of a specific parameter depends on the game version and mission.

## Choose a value

You need a project, the full INP path, the node path, the index or name of the pair, the original line and the presumed consumer in the game code. "The file saved" and "the parameter affects the game" are checked separately.

1. Find the active asset: PAK or a copy in an STF ([resource loading](resource-loading.md)). The Mod package panel shows all copies of a path.
2. Open the Script/INP editor. Write down the node path, the original line and whether there are repeated keys.
3. Change one pair with a clear, small range. Do not delete neighboring values and do not reorder the list.
4. Save, parse again, compare the tree. The file layout may change; the set and order of the other pairs must stay the same.
5. Write the edit into all copies with the same original content (Mod package) and choose a delivery method: a PFMOD 1 package or a Build of your own image.
6. Cold start and one reproducible scene. After the test, restore the original value and repeat.

## PFMOD 1 package

A PFMOD 1 package replaces a game file by logical path at the level of the game's loader, before the choice between STF and PAK, so one asset takes effect in all missions that load that path. The game image does not change; the mod runtime is needed ([installation](tools.md#mod-patch-window-installing-the-runtime-as-a-plugin)).

The Mod package panel exports a folder `<id>/` with `mod.ini` and `files/<path>`. It is placed in `PSP/MODS/UCUS98640/<id>/` and enabled in the game's MODS menu. Rules that `pflib/pfmod.py` checks the same way as the runtime:

| Rule | Value |
|---|---|
| First line of `mod.ini` | `PFMOD 1`; keys `id`, `name`, `version`, `author`, `description`, `disc`, `build`, `priority`, `resource` |
| `id` | 1..39 characters `a-z 0-9 - _` |
| Text fields | Printable ASCII only |
| `priority` | 0..999 |
| Assets in a package | 1..4, line `resource=<target>\|files/<target>\|<size>\|<FNV-1a 32>` |
| Logical path | Separator `/`, characters `A-Za-z0-9/_.-`, lowercase, shorter than 160 |
| Asset kinds | INP (`data/...inp`, byte 0 equals 1), vehicle (`data/vehicles/*.psppve`), texture (`*.pspptx`, palette format 3, up to 512×512), HUD texture `data/osd/osd_main.pspptx` |
| File size | Up to 384 KiB |
| Budget per run | 16 different assets and 3 MiB; assets over the budget are refused |

A package contains changed game files: it stays with the user and is not published. Tested in PPSSPP: the edit Handgun MaxRange 50 → 88 through a package gave MaxRange 88 in City02; vehicle handling through `.psppve` is described in [tools](tools.md#data-mods-copies-pfmod-1-and-handling).

## Example of a proof boundary

The flag `GameData/Generate_Traffic` (true → false) in a replaced INP is delivered and read: in the PPSSPP debugger, after parsing, the value changed 1 → 0 → 1 when the replacement was turned on and off. But the mission start later overwrites the flag from cheat 17. Such a test proves delivery and reading of the INP, not a stable mod without traffic.

## Static file and the running game

Save changes the file in the project folder. Build changes a new image, a PFMOD 1 package changes the loaded file the next time the asset is loaded. Neither changes values in a game that is already running: a level reload or a new run is needed for the check. A soft restart may keep an already built table in memory; confirm the new value by a real load of the asset.

A number in a frontend stats table can be cosmetic. To claim a handling mod, find the consumer in the game code, show a real change and check that it can be reversed. Do not substitute unconfirmed field names based on the meaning of the English word.
