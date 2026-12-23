import glob
import os
import struct
import pytest
from pflib import chunk, model
from tests import gamedata


def test_parse_header_synthetic():
    data = bytearray(0x28 + 0x24)
    struct.pack_into("<I", data, 0, 2)            # count=2 -> 1 descriptor
    struct.pack_into("<I", data, 0x28, 0x1000)    # body offset
    struct.pack_into("<4f", data, 0x28 + 0x14, -10.0, -20.0, 30.0, 40.0)
    h = chunk.parse_header(bytes(data))
    assert h["chunk_count"] == 2 and len(h["descriptors"]) == 1
    assert h["descriptors"][0]["bbox"] == [-10.0, -20.0, 30.0, 40.0]


def test_reject_non_chunk():
    with pytest.raises(ValueError):
        chunk.parse_header(b"\x00" * 8)


def test_decode_real_chunk():
    f = gamedata.need("Data/missionspp/Desert03/land.pspchunk")
    with open(f, "rb") as fh:
        data = fh.read()
    m = chunk.decode(data)
    assert len(m) > 0
    # all kept meshes are within sane world bounds (outliers filtered)
    assert all(abs(c) < 1e5 for mm in m for v in mm["verts"] for c in v)


def _build_block_blob():
    """Synthetic .pspchunk-style blob: two f32 vertex buffers + a relocation
    block of two GE lists. List 1 is table-anchored (prelist can read it too);
    list 2 is a continuation that resolves ONLY via the per-block VADDR delta.
    """
    OA, OB, n = 0x10, 0x40, 0x100        # vbufA @0x10, vbufB @0x40 (both 16-aligned)
    vA = [(1.0, 2.0, 3.0), (4.0, 5.0, 6.0), (7.0, 8.0, 9.0), (10.0, 11.0, 12.0)]
    vB = [(-1.0, -2.0, -3.0), (-4.0, -5.0, -6.0), (-7.0, -8.0, -9.0), (-10.0, -11.0, -12.0)]
    d = bytearray(n)
    for i, (x, y, z) in enumerate(vA):
        struct.pack_into("<3f", d, OA + i * 12, x, y, z)
    for i, (x, y, z) in enumerate(vB):
        struct.pack_into("<3f", d, OB + i * 12, x, y, z)
    VT = 0x12000000 | 0x180              # VTYPE: pos=f32 only, stride 12
    # block runtime base chosen so (base_payload<<8)|low round-trips exactly
    full_va_A = 0x0C000000 + OA
    delta = full_va_A - OA               # 0x0C000000
    full_va_B = OB + delta
    base_w = lambda va: 0x10000000 | ((va >> 8) & 0xF0000)   # GE BASE cmd
    vaddr_w = lambda va: 0x01000000 | (va & 0xFFFFFF)         # GE VADDR cmd
    PRIM = 0x04000000 | (4 << 16) | 4    # tri-strip, 4 verts -> 2 faces
    RET = 0x0B000000
    # anchor table entry for list 1: count@(off1-8)=1, base_file@(off1-4)=OA
    struct.pack_into("<I", d, 0x88, 1)
    struct.pack_into("<I", d, 0x8C, OA)
    for o, w in [(0x90, VT), (0x94, base_w(full_va_A)), (0x98, vaddr_w(full_va_A)),
                 (0x9C, PRIM), (0xA0, RET),
                 (0xA4, VT), (0xA8, base_w(full_va_B)), (0xAC, vaddr_w(full_va_B)),
                 (0xB0, PRIM), (0xB4, RET)]:
        struct.pack_into("<I", d, o, w)
    return bytes(d)


def test_block_mode_recovers_continuation():
    blob = _build_block_blob()
    pre = [v for m in model.decode(blob) for v in m["verts"]]
    blk = [v for m in model.decode_blocks(blob) for v in m["verts"]]
    # prelist reads anchored list 1 (vbufA) but cannot resolve continuation vbufB
    assert [1.0, 2.0, 3.0] in pre
    assert [-1.0, -2.0, -3.0] not in pre
    # block mode resolves BOTH lists via the per-block delta
    assert [1.0, 2.0, 3.0] in blk and [-1.0, -2.0, -3.0] in blk


def test_chunk_decode_unions_and_strips_prims():
    blob = _build_block_blob()
    out = chunk.decode(blob)
    verts = [v for m in out for v in m["verts"]]
    assert [1.0, 2.0, 3.0] in verts          # from prelist (deduped block copy)
    assert [-1.0, -2.0, -3.0] in verts       # recovered only by block mode
    assert all("_prims" not in m for m in out)   # internal dedup key never leaks


def test_block_mode_gains_on_real_chunk():
    files = gamedata.glob("Data/missionspp/*/land.pspchunk")
    if not files:
        pytest.skip(gamedata.REASON)
    biggest = max(files, key=os.path.getsize)
    data = open(biggest, "rb").read()
    pre = sum(len(m["verts"]) for m in model.decode(data)
              if all(abs(c) < chunk.MAX_COORD for v in m["verts"] for c in v))
    full = sum(len(m["verts"]) for m in chunk.decode(data))
    assert full >= pre        # union never loses prelist coverage
    assert full > pre         # block mode recovers additional terrain
