# Troubleshooting

**Language:** English · [Русский](../ru/troubleshooting.md)

[Home](README.md) · [Quick start](quick-start.md) · [Mod system](mod-system.md)

Compatibility: Pursuit Force USA UCUS98640, mod runtime and pf-mod-suite. Reviewed: public snapshot 2026-12-15. Sources: [S-PROJECT](sources.md#s-project), [S-REACH](sources.md#s-reach), [S-SAFE47](sources.md#s-safe47), [S-LOGCFG49](sources.md#s-logcfg49).

## Mods do not load or the game behaves strangely

In the MODS menu, for a package that did not load, the first line of the description names the reason: for example `Missing dependency: <id>`, `Wrong game version`. The mod log gives the full breakdown.

**Where the log is.** Writing to the memory stick is enabled by the file `PSP/MODS/UCUS98640/logging.ini`:

```
SGP_LOG 1
logging=1
```

`logging=0` turns writing off; without a valid file, writing is on. The log of the current run is in `PSP/SGPROBE/UCUS98640/modlog/current.txt`. On each new run it moves to `prev1.txt`, older ones to `prev2.txt` .. `prev4.txt`. If the game froze, the log of that session is in `prev1.txt` after the next run. A full report on all packages with reasons and load times is saved by the Export mod report button in the debug menu (Log tab, Mods section): the file `modlog/export_NNN.txt`, it is written even when logging is off. More about the log files: [Mod system](mod-system.md).

**What to send on error.** Only the mod log (`current.txt` or `prev1.txt` of the session where the error happened) and a short description: which mods are enabled, where in the game the error happened, PPSSPP or PSP. Do not send saves, game images, game files or other files from the memory stick.

PFMOD 1 data mod refusals; in all of them the game uses its own file:

| Refusal | Reason |
|---|---|
| unsupported | path outside the data provider's list of kinds |
| corrupt | the file header failed the check at load time |
| budget | more than 16 different assets or 3 MiB per run |
| conflict | the same path is taken by a package with a higher `priority` |

For a package with a `requires=` list, the reason is named by the first dependency that is not ready: `Missing dependency: <id>`, `Dependency not ready: <id>` or `Wrong dependency type: <id>`. A dependency that is installed and valid but turned off in MODS does not cause a refusal. [S-PFPROV](sources.md#s-pfprov), [S-MODDEPS](sources.md#s-moddeps).

Mod settings were not applied: look for the log line `features/<id>.ini refused: <reason> ...; defaults used`. A settings file is accepted only as a whole; with a different schema (for example after a mod update) the mod runs with default values until the settings are saved again in MOD SETTINGS. [S-BUILD77](sources.md#s-build77).

**Safe mode** starts the game with mods turned off for one session without changing the saved selection. It is enabled by the file `PSP/SGPROBE/UCUS98640/safe.txt` (any content) or by holding L + R + SELECT while the game starts. MODS shows a yellow "SAFE MODE" at the top, the mods are shown as off, SAVE in MODS and in MOD SETTINGS does nothing, `settings.ini` and `features/*.ini` are not rewritten. To go back, delete `safe.txt` and start the game again. Tested in PPSSPP; the buttons at startup on PSP were not tested. [S-SAFE47](sources.md#s-safe47).

## Edits to game files

| Symptom | What to check first | What counts as proof |
|---|---|---|
| The edit is not visible | Whether the right file and copy were started; a cold start | The edit is extracted from what was actually run |
| The edit is in the PAK, no effect | An active STF or shared container that overrides the edit | A known asset request and an edit of the real copy |
| INP parsed successfully, no effect | The consumer of the value and a later overwrite | The value after the game reads it and at the place of use |
| Unpacked files did not appear | Mounting and PAK open errors | The directory is not empty, index and files agree |
| Edits disappeared after a repeated open | CLI `open` recreates working and pristine | A separate backup exists; continue through attach |
| Model shows in the preview, crashes in the game | Layout, relocations, VTYPE, bounds, shared buffers | A structural test and a run of the chosen container |
| Debug menu did not open during a PMF video | The video uses a different frame path | The menu opens after the video |
| CPU unavailable in PPSSPP | Validity of the system counters | Raw wall/idle and the validity flag, with no 100% substituted |

## Minimal reproducible case

1. One game version, one set of mods and one edit.
2. Cold start, the exact route to the scene, the expected effect.
3. A check without the edit along the same route.
4. The whole mod log of that run. An excerpt without the start of the log is not enough to conclude there were no errors.

If the cause is unknown, write exactly that. A missing line in the log, a missing text reference in EBOOT or a missing test on PSP does not prove that the game cannot do something.
