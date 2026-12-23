"""
pflib.pspfnt - Pursuit Force: Extreme Justice bitmap fonts (data_psp/fonts/*.pspfnt in StaticData.STF).

Read-only view used to check which characters the game can draw. All pointers are file offsets:
  +0x00 u32 -> texture set {u32 count, u32 -> [u32 -> pspptx header]}
  +0x04 u32 -> font set    {u32 count, u32 -> [u32 -> font record]}
  font record (96 B): name[32], then s32 fields: +32 glyph count, +48 line height, +60 kerning
    pair count, +64 code map size (65536), +68 -> glyphs, +72 -> kerning, +84 -> code map
  code map: map size x s16 glyph index (UTF-16 code unit -> glyph, -1 = none).
Known fonts cover a Latin-1 subset plus IJ/ij, OE/oe and the trade mark sign: no Cyrillic or CJK.
"""
import struct


def _u32(d, o):
    if o < 0 or o + 4 > len(d):
        raise ValueError("pointer out of range")
    return struct.unpack_from("<I", d, o)[0]


def read(data: bytes) -> dict:
    """{name, glyph_count, line_height, codes: {code: glyph}}."""
    fs = _u32(data, 4)
    rec = _u32(data, _u32(data, fs + 4))
    if rec + 96 > len(data):
        raise ValueError("font record out of range")
    name = data[rec:rec + 32].split(b"\0", 1)[0].decode("latin1")
    f = struct.unpack_from("<14i", data, rec + 32)
    gc, msize, mp = f[0], f[8], f[13]
    if not 0 < msize <= 65536 or mp < 0 or mp + 2 * msize > len(data):
        raise ValueError("code map out of range")
    cmap = struct.unpack_from("<%dh" % msize, data, mp)
    return {"name": name, "glyph_count": gc, "line_height": f[4],
            "codes": {c: g for c, g in enumerate(cmap) if g >= 0}}


def coverage(data: bytes) -> str:
    """Every character the font maps to a glyph, in code order."""
    return "".join(chr(c) for c in sorted(read(data)["codes"]))
