"""Tests for pflib.texture.decode_pspptx."""
import struct
import pytest
from pflib import texture


def _make_pspptx_rgba8888(w, h):
    """Build a minimal .pspptx blob with format 3 (RGBA8888 direct colour).

    Header layout (from decode_pspptx):
      +0x00  u32  pix_off    — offset to pixel data
      +0x04  u32  pal_off    — palette offset (unused for direct colour)
      +0x08  8 bytes padding (zeroed)
      +0x0C  u16  w
      +0x0E  u16  h
      +0x10  u16  bufw       — buffer width (set == w here)
      +0x12  u8   fmt        — 3 = RGBA8888
      +0x13  u8   palfmt     — 3 (irrelevant for direct colour)
    """
    header_size = 0x14  # 20 bytes covers all fields we need
    pix_off = header_size
    pal_off = header_size  # unused; point anywhere valid
    header = struct.pack("<II", pix_off, pal_off)  # 0x00..0x07
    header += b"\x00" * 4                          # 0x08..0x0B padding
    header += struct.pack("<HH", w, h)              # 0x0C, 0x0E
    header += struct.pack("<HBB", w, 3, 3)          # 0x10 bufw, 0x12 fmt=3, 0x13 palfmt=3
    # Pixel data: w*h RGBA pixels, all solid red
    pixels = b"\xFF\x00\x00\xFF" * (w * h)
    return header + pixels


def test_decode_pspptx_rgba8888_4x4():
    """Decode a synthesized 4x4 RGBA8888 pspptx blob; verify size and a sample pixel."""
    blob = _make_pspptx_rgba8888(4, 4)
    img = texture.decode_pspptx(blob)
    assert img.size == (4, 4)
    assert img.mode == "RGBA"
    # All pixels should be solid red (255,0,0,255) — no palette, no swizzle on tiny tex
    px = img.load()
    assert px[0, 0] == (255, 0, 0, 255)
    assert px[3, 3] == (255, 0, 0, 255)


def test_decode_pspptx_truncated_raises():
    """decode_pspptx should raise (not hang or return garbage) on truncated input."""
    blob = b"\x14\x00\x00\x00" + b"\x00" * 8  # pix_off=0x14, rest missing
    with pytest.raises(Exception):
        texture.decode_pspptx(blob)
