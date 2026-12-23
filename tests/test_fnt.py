import os
import struct
import pytest
from pflib import fnt


def _make_fnt(w=8, h=8):
    glyph_count = 1
    rec = bytearray(568 + glyph_count * 20)
    struct.pack_into("<I", rec, 0x24, glyph_count)
    struct.pack_into("<i", rec, 0x2C, h)
    for c in range(256):
        struct.pack_into("<H", rec, 0x38 + c * 2, 0xFFFF)
    struct.pack_into("<H", rec, 0x38 + 65 * 2, 0)              # 'A' -> glyph 0
    struct.pack_into("<4f", rec, 568, 0.0, 0.0, 1.0, 1.0)     # quad 0 = full atlas
    sec5 = bytearray(16) + rec

    path = bytearray(256)
    recsize = struct.pack("<I", 0)
    imghdr = bytearray(18)
    struct.pack_into("<H", imghdr, 0x0C, w)
    struct.pack_into("<H", imghdr, 0x0E, h)
    pal = bytearray(1024)
    for i in range(256):
        pal[i * 4:i * 4 + 4] = bytes((0, 0, 0, i))            # BGRA alpha ramp
    pix = bytes((i * 7) % 256 for i in range(w * h))
    sec6 = bytearray(16) + path + recsize + imghdr + pal + pix

    off5 = 0x30
    off6 = off5 + len(sec5)
    head = bytearray(0x10)
    head[0:4] = b"tag\x00"
    struct.pack_into("<I", head, 4, 1)
    struct.pack_into("<I", head, 8, 2)
    struct.pack_into("<I", head, 0x0C, 2)
    tab = struct.pack("<4I", 5, 1, off5, len(sec5)) + struct.pack("<4I", 6, 1, off6, len(sec6))
    return bytes(head) + tab + bytes(sec5) + bytes(sec6)


def test_decode_atlas_and_glyphs():
    data = _make_fnt(8, 8)
    img = fnt.decode_atlas(data)
    assert img.size == (8, 8) and img.mode == "RGBA"
    g = fnt.glyphs(data)
    assert g["count"] == 1 and g["charmap"][65] == 0 and g["glyphs"][0] == [0.0, 0.0, 1.0, 1.0]
    i = fnt.info(data)
    assert i["width"] == 8 and i["height"] == 8 and i["glyph_count"] == 1


def test_reject_non_fnt():
    with pytest.raises(ValueError):
        fnt.decode_atlas(b"NOPE" + b"\x00" * 64)


def test_replace_with_ttf_keeps_length():
    ttf = r"C:\Windows\Fonts\arial.ttf"
    if not os.path.exists(ttf):
        pytest.skip("no system TTF to test replacement")
    data = _make_fnt(32, 32)
    with open(ttf, "rb") as f:
        out = fnt.replace_with_ttf(data, f.read())
    assert len(out) == len(data)          # in-place pixel patch, length preserved
    fnt.decode_atlas(out)                  # still decodes
