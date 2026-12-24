# INP format

**Language:** English · [Русский](../ru/inp.md)

[Home](README.md) · [Formats](formats.md) · [Data mod](data-mod.md)

Reviewed: public snapshot 2026-12-15. Basis: the `pflib.script` codec and its tests; no separate game run was done for this article. Source: [S-INP](sources.md#s-inp).

Compatibility: the studied Pursuit Force corpus; PFEJ has its own INP byte layout (in pf-mod-suite the `inp-dump` and `inp-write` commands write both).

INP keeps a tree of names, child nodes and ordered key/value string pairs. The tree structure does not define the meaning of each parameter in the game code.

## Header

The parser accepts byte 0 equal to 0x01 and a u32 LE at +4 equal to 8: the root is at offset 8. The common prefix `01 23 23 23` is not the only condition. Weapons, Surfaces, VehicleStats and CameraEditor use the same common layout.

## Node, 20 bytes

| Offset | u32 LE, offset from the start of the file |
|---|---|
| +0x00 | Parent |
| +0x04 | Next sibling |
| +0x08 | Name string |
| +0x0C | First child |
| +0x10 | Start of the value list |

The value 0 means a missing link. A value list entry takes 12 bytes: next at +0, key string at +4, value string at +8. Strings end with NUL; the codec uses latin1.

## Repeated keys

`Node.pairs` keeps the order and the duplicates. `Node.values` is a convenience mapping that reads the last value of a key. Turning the whole tree into plain dicts can lose data. This matters for mission and parameter lists where one name repeats.

## Writing and checking

`parse`, `write`/`serialize`, `find` are the codec API. The writer can change string placement and alignment, so the main INP check is: `parse(write(parse(original)))` keeps names, pair order, duplicates and children. Equality of the tree meaning differs from equality of all source bytes. The game accepts the compact output of the codec (tested in PPSSPP on Weapons).

Offsets on disk and pointers in memory differ: after loading, the game converts links into pointers in place. Such a buffer from memory cannot be saved as a normal source file without reverse conversion and checking.

The parser is useful for known files, but its successful result does not prove full checking of bounds and cycles of any damaged INP. For a new variant, first establish the loader and the structure, then extend the codec and the checks.
