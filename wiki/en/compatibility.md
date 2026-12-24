# Versions and compatibility

**Language:** English · [Русский](../ru/compatibility.md)

[Home](README.md) · [Getting started](getting-started.md) · [Tools](tools.md)

Reviewed: public snapshot 2026-12-15. Basis: static analysis and pf-mod-suite code. Sources: [S-IDENTITY](sources.md#s-identity), [S-ENGINE](sources.md#s-engine), [S-PFEJ](sources.md#s-pfej).

## Supported version

| Variant | What is known | Allowed conclusion |
|---|---|---|
| USA UCUS98640 1.00 | Main game: the mod runtime, the wiki addresses and the bundled mods target it | Compatible with this version only |
| Europe UCES00019, v1.00 rev12 | Corpus of older format research | EU addresses are not USA addresses |
| Prototype 0.04 | A separate source of function names | A name helps searching; transfer requires matching the code |
| Other regions, revisions, translations | Not tested | Lack of testing does not mean support is impossible |

Known SHA256 values for USA UCUS98640 1.00:

| File | SHA256 |
|---|---|
| ISO image, 1465024512 bytes | `24ab5267303ab4e1264729236666d3837b3b69d91545df09e09f9f4cf68b76dd` |
| `PSP_GAME/SYSDIR/EBOOT.BIN` on disc | `6a4d7949d9b0c03c13d60cfefa1a2eeb7676d5422ca9cdbf97fcca933ebd7f4a` |

A hash identifies specific bytes and does not prove ownership of a copy. The image hash refers to the ISO; a CSO of the same image has a different file hash.

## What to record before testing

1. DISC_ID from `PSP_GAME/PARAM.SFO`, region and revision.
2. SHA256 of the source image, stating the file type explicitly.
3. Tool and mod runtime version, hash of the built image or package.
4. For PPSSPP: version, backend, settings, actual image path and memstick.
5. For PSP: model, system environment, ISO driver, CPU/bus clock, test route.

You can compute the SHA256 of a local file with built-in tools:

```
Get-FileHash -Algorithm SHA256 -LiteralPath 'my-game.iso'
```

## Address spaces

Research tables often use the ELF virtual address at base 0. The address in the running game depends on how the module is loaded; the file offset is a third value. Even a similar constant can belong to a different space. Publish an address together with the game version, the space, the way it was computed and the source of the check. Do not enter an ELF address directly into the emulator's memory editor.

## What counts as compatible

For a data asset, check the format, the path, the actual provider of the file ([resource loading](resource-loading.md)), parsing and writing, and a game run. A code hook also needs the ABI, relocated instructions, relocations, GP and cache flushes. A matching DISC_ID or mission name does not replace these checks.

## Pursuit Force: Extreme Justice

Checked: static analysis of the executable and a data census; no emulator or PSP was used for PFEJ. [S-PFEJ](sources.md#s-pfej).

Images in the study: review UCET-00965, EU UCES-00694, USA UCUS-98703, demo UCUS-98718. Engine core shared with PF1: rendering, physics, sound, IniFile/INP, PAK, model and animation processors. The game layer was rewritten: missions, frontend, HUD, modes, most vehicles, characters and weapons.

Matching PFEJ functions against the named PF1 USA database found 34.3% of functions by count; this is a lower bound, PFEJ was built with a different compiler. STF in PFEJ has a different layout (272-byte directory after the header, gzip or uncompressed), text in UTF-16, missions in `Mission.msdpsp` instead of MSP.

Conclusion: the same file extension does not mean the same layout. PF1 addresses, formats and checks do not transfer to PFEJ without its own image profile and testing. pf-mod-suite has game profiles for this ([PFEJ in the tool](tools.md#pfej)).
