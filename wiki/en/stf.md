# STF format

**Language:** English · [Русский](../ru/stf.md)

[Home](README.md) · [Formats](formats.md) · [Resource loading](resource-loading.md)

Reviewed: public snapshot 2026-12-15. Basis: static analysis of the EU and USA load paths, the format from the European version corpus and the pf-mod-suite codec. Sources: [S-STF](sources.md#s-stf), [S-LOADING](sources.md#s-loading).

Compatibility: Pursuit Force. Pursuit Force: Extreme Justice has its own STF layout ([compatibility](compatibility.md#pursuit-force-extreme-justice)).

STF is a gzip wrapper around a named `FuTS` archive. The active STF has priority over PAK on the main load path. Missions have separate Mission, Race, TimeTrial bundles; check which ones are actually present in your image.

## Contents after gzip

| Offset | Type | Meaning |
|---|---|---|
| 0x00 | 4 bytes | `FuTS` |
| 0x04 | u32 LE | Directory offset C |
| 0x08 | u32 LE | Second directory offset; equals C in the studied files |
| 0x0C | u32 LE | Entry count N |
| 0x10 | bytes | File data in sequence |

In the studied files `C + N * 276 == len(payload)`. This is a checkable corpus invariant, not the behavior of a full validator in the codec.

## Directory entry, 276 bytes

| Entry offset | Size | Meaning |
|---|---:|---|
| +0x000 | 256 | Name, ends with NUL |
| +0x100 | 4 | Flags |
| +0x104 | 4 | Data offset from the start of the contents |
| +0x108 | 4 | Data length |
| +0x10C | 4 | Use flag |
| +0x110 | 4 | Reserved |

The file lookup in the studied EU executable writes the value `1` to field +0x10C and computes the returned address as base + offset. So the field is a use flag, not a pointer (a codec comment still calls it `runtimePtr`). Whether this meaning applies to other versions needs checking.

## Repacking

`pflib.stf` provides `list_files`, `extract`, `extract_all`, `repack`. For known files without replacements the inner contents can be reproduced exactly; the gzip wrapper may differ. The repacker builds the entries anew, so unknown non-zero flags and the reserved field cannot be assumed preserved.

The editor unpacks an STF into a folder with the `.stf__unpacked` suffix. On Build it is first packed back into an STF, then into the PAK, then into the image. If you save only the changed inner file and skip this step, the game sees the old bundle. The same path is often in both ALL.PAK and the STF of several missions: the edit must be written to all copies ([tools](tools.md#data-mods-copies-pfmod-1-and-handling)).
