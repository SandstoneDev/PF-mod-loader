"""
pflib.chunk — Pursuit Force .pspchunk (mission terrain/landscape).

Streaming spatial grid of serialized .pspp3d-style scene blobs. Geometry is the
same PSP GE display-list format as .pspp3d, so model.decode() extracts it.

Header:
  +0x00 u32 chunk_count
  +0x04 u32 first_block_size (0x1000)
  +0x28 chunk descriptors, stride 0x24 (×count-1); bbox 4×f32 @ desc+0x14
        (per-chunk streaming-tile footprint: x0,y0,x1,y1 in world units)

Spawn points / triggers / AI are NOT here — they live in the level's Mission.msp
and resource/*.inp. This module exposes terrain geometry + the tile bboxes (gizmos).
"""
import struct
import math
from . import model as _model

MAX_COORD = 1.0e5   # drop un-relocated / VADDR-addressed outlier meshes


def parse_header(data: bytes) -> dict:
    if len(data) < 0x2C:
        raise ValueError("too small for .pspchunk")
    count = struct.unpack_from("<I", data, 0)[0]
    if not (1 <= count <= 4096):
        raise ValueError("not a .pspchunk (bad chunk count)")
    descs = []
    for i in range(max(0, count - 1)):
        o = 0x28 + i * 0x24
        if o + 0x24 > len(data):
            break
        body = struct.unpack_from("<I", data, o)[0]
        bbox = struct.unpack_from("<4f", data, o + 0x14)
        if all(abs(v) < MAX_COORD for v in bbox):
            descs.append({"body": body, "bbox": [round(v, 2) for v in bbox]})
    return {"chunk_count": count, "descriptors": descs}


def decode(data: bytes, max_coord: float = MAX_COORD) -> list:
    """Decode terrain meshes. Two GE addressing modes are unioned:

      * prelist  — `model.decode` (pointer-table-relative; correct for the
        first list of each block + all vehicle/.pspp3d geometry)
      * block    — `model.decode_blocks` (BASE+VADDR per-block relocation delta;
        recovers the ~40% of terrain lists prelist addresses incorrectly)

    Block lists already covered by prelist are deduped out by (vptr, count).
    Meshes whose vertices land at wild coordinates (bad block delta or
    un-relocated VADDR) are dropped by the coordinate filter."""
    raw = list(_model.decode(data))
    try:
        seen = _model._prelist_prims(data)
        for m in _model.decode_blocks(data):
            prims = m.pop("_prims", [])
            if prims and all(p in seen for p in prims):
                continue        # fully covered by the prelist path
            raw.append(m)
    except Exception:
        pass
    out = []
    for m in raw:
        m.pop("_prims", None)
        vs = m.get("verts") or []
        if not vs:
            continue
        if any((not math.isfinite(c)) or abs(c) > max_coord for v in vs for c in v):
            continue
        out.append(m)
    return out
