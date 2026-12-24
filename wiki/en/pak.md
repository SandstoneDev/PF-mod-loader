# PAK format

**Language:** English · [Русский](../ru/pak.md)

[Home](README.md) · [Formats](formats.md) · [STF](stf.md)

Reviewed: public snapshot 2026-12-15. Basis: the studied corpus (mostly the European version) and the pf-mod-suite codec, static analysis. Source: [S-PAK](sources.md#s-pak).

Compatibility: Pursuit Force; arbitrary PAK variants are not covered by this table.

PAK keeps a name directory and uncompressed data. The compression of nested STF files belongs to their contents.

## Header and directory

All integers are little endian. The header size is 0x8C.

| Offset | Type | Meaning |
|---|---|---|
| 0x00 | 4 bytes | `02 50 41 4B`, magic |
| 0x04 | u32 | Entry count N |
| 0x08 | u32 | String table size |
| 0x0C..0x8B | bytes | Additional header data; do not use as a version identifier |

The directory starts at 0x8C and contains N entries of 16 bytes.

| In entry | Type | Meaning |
|---|---|---|
| +0x00 | u32 | Data offset in bytes from the start of the PAK |
| +0x04 | u32 | Data length in bytes |
| +0x08 | u32 | Misc; the repacker keeps the original word |
| +0x0C | u32 | Name offset from the start of the string table |

The string table starts at `0x8C + N * 16`. Names end with NUL. Do not confuse the byte offset on disk with the conversion to a sector inside the engine. The game looks up PAK files by name, so the data offset may change on repacking. The pf-mod-suite repacker aligns the start of the data of each entry to 2048 bytes.

## Tool limits

`read_index`, `unpack`, `repack` are in `pflib.pak`. The repacker uses the original name order and misc; it is not a general editor for adding entries. If an expected unpacked file is missing, `repack` writes empty data for that entry. So before Build, check that the unpacking is complete, and do not delete files to "disable" a resource.

Byte-for-byte equality of the whole repacked PAK is not promised: the header, the alignment and the layout may change. Check the directory, the lengths and the contents of the needed entries separately. A successful unpack is not a full check of a damaged or foreign archive.
