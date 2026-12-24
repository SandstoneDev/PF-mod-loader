# How a resource reaches the game

**Language:** English · [Русский](../ru/resource-loading.md)

[Home](README.md) · [PAK](pak.md) · [STF](stf.md) · [Mod system](mod-system.md) · [Engine map](engine-map.md)

Compatibility: the STF priority is checked statically for EU and USA; loading from a mod package is tested on USA UCUS98640 in PPSSPP. Reviewed: public snapshot 2026-12-15 (static analysis and PPSSPP; the provider was not tested on PSP). Sources: [S-LOADING](sources.md#s-loading), [S-IDENTITY](sources.md#s-identity), [S-FOLDER](sources.md#s-folder), [S-REACH](sources.md#s-reach), [S-PFPROV](sources.md#s-pfprov).

## Normal path

The engine requests a logical resource name. On the studied main path the active STF is checked first. On a miss the current PAK is used. In the studied EU path the loader of standalone files is chosen when the PAK handle is zero; this is not a universal disk search after any PAK miss.

The engine has bypass paths: direct PAK reads, metadata, async and streaming. One hook on the common load does not prove support for all files.

## Why a replacement is not visible

1. The game reads the copy inside the active STF, while the same-named ALL.PAK entry was changed.
2. The menu draws the element from a combined atlas, while a separate source texture was changed.
3. The path is built at run time, or a different mission mode is selected.
4. The parameter was loaded, then code changed its value.
5. The mod package is disabled, was rejected by the provider, or an old emulator state (save state) was restored.

The `reachability` check in the editor (`pflib/reachability.py`) is useful for finding a target. It is a set of rules and static signs. Its LOADED mark (green) does not prove a real read of the file in the current scene; IN_LOADED_STF describes membership in an STF in the editor's view, not an observation of mounting by the game.

## Replacement check order

1. Write down the file path in the working folder and the logical path in the game.
2. State the container: PAK, a specific STF, a bundle or a combined atlas.
3. Check that the mod package contains exactly the changed bytes.
4. Start the game fresh (not from a save state) with the package enabled and reach a suitable mode or scene.
5. Look at the mod log: whether the replacement was accepted or the game kept its own file, and why.
6. Confirm the effect and the reversibility: with the package disabled the game behaves like the original.

## Buffer after loading

An STF can return a pointer into its resident area. Some parsers relocate data in place. Handing out the same already relocated buffer again is dangerous; the ownership and freeing rules depend on the resource. A successful replacement of one INP does not replace a common lifetime contract for all resource kinds.

## Common resource provider PFMOD 1

The provider hook sits on the common loader `0x43D5C` before STF or PAK is chosen, so a replacement by logical path also reaches the copy in a mission STF. The provider accepts INP, vehicle `.psppve`, `.pspptx` and the HUD palette; the kind is checked by path and contents, the file is up to 384 KiB. Packages are built and checked by `pflib/pfmod.py`.

- Priority: a path is replaced by only one package, the larger `priority` wins, on a tie the smaller id.
- Lifetime: each loader call gets a new buffer from the game heap with fresh file bytes. After return the buffer belongs to the game: it relocates it in place and frees it by its own rules. So an already relocated buffer is never handed out again.
- Loading the same resource again in the next mission does not spend the budget. Budget per launch: 16 different resources and 3 MiB.
- Fallback: an unsupported kind, a damaged file, an exceeded budget and a conflict leave the game its own file, the reason is written to the mod log.

The provider does not replace sound, models or animations. Tested in PPSSPP (City02, then Freeway01 in the same run); not tested on PSP. More on packages: [mod system](mod-system.md). [S-PFPROV](sources.md#s-pfprov).
