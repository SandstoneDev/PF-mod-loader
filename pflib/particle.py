"""
pflib.particle — Pursuit Force .pspppprt particle/effect files.

Parser + byte-safe in-place editor. A .pspppprt is a pspp3d-style container
(loader sub_1964D4 @0x1964D4, base 0): 5 section offsets at 0x40 —
  sec[0]@0x40 geometry mesh · sec[1]@0x44 materials · sec[2]@0x48 batches
  sec[3]@0x4C EMITTER directory · sec[4]@0x50 sub-effect dir (== filesize-8 sniff)
Emitters are located via sec[3] -> {ptr,count} -> count file offsets (NOT a fixed
0x60 base; complex effects place them after the geometry). Each emitter record is
0xA0 (160) bytes. Footer u32 @ filesize-4 == emitter count.

Emitter record fields (offset relative to record start E):
  +0x00 f32 sizeBase  +0x04 f32 sizeVar  +0x08 f32 lifeSpeed  +0x0C f32 spawnRate(budget)
  +0x18..0x24 f32 velBase/velMid/velEnd/velRand  +0x28 f32 coneAngle(rad)  +0x30 f32 rotation
  +0x3C rgba colorStart  +0x40 rgba colorMid  +0x44 rgba colorEnd  +0x48 f32 fade
  +0x54 u32 texKey  (0xFF0000NN -> shared.pspptb[N]; else !=0 -> embedded mesh offset)
  +0x59 u8 animFramesX  +0x5A u8 animFramesY  +0x5C f32 scaleMul  +0x60 u32 flags
  +0x64 f32 gravity  +0x68 rgba modulate
Sprite source = Data/Vehicles/shared.pspptb (texture.bundle_decode).
"""
import struct

EMITTER_BASE = 0x60
EMITTER_STRIDE = 0xA0

_F32 = {"sizeBase": 0x00, "sizeVar": 0x04, "lifeSpeed": 0x08, "spawnRate": 0x0C,
        "velBase": 0x18, "velMid": 0x1C, "velEnd": 0x20, "velRand": 0x24,
        "coneAngle": 0x28, "rotation": 0x30, "fade": 0x48, "scaleMul": 0x5C,
        "gravity": 0x64}
_U32 = {"maxParticles": 0x60}     # NB: this dword is the emitter flags word (0x60)
_U8 = {"textureIndex": 0x54, "animX": 0x59, "animY": 0x5A}
_RGBA = {"colorStart": 0x3C, "colorMid": 0x40, "colorEnd": 0x44, "modulate": 0x68}


def is_pspppprt(data: bytes) -> bool:
    """Sniff: sec[4] (at 0x50) == content length (loose) or fits within padding (STF)."""
    if len(data) < 0x60:
        return False
    try:
        v = struct.unpack_from("<I", data, 0x50)[0]
        return 0x54 <= v <= len(data) - 8
    except struct.error:
        return False


def _emitter_offsets(data):
    """Locate emitter records via sec[3] pointer-array; fall back to the fixed
    0x60 base + footer count for any file that doesn't use a directory."""
    n = len(data)
    sec = struct.unpack_from("<5I", data, 0x40)
    out = []
    s3 = sec[3]
    if 0 < s3 <= n - 8:
        try:
            ptr, count = struct.unpack_from("<2I", data, s3)
            if 0 < ptr <= n - 4 and 0 < count < 4096:
                for i in range(count):
                    o = struct.unpack_from("<I", data, ptr + 4 * i)[0]
                    if 0 <= o <= n - EMITTER_STRIDE:
                        out.append(o)
        except struct.error:
            pass
    if not out:
        cnt = struct.unpack_from("<I", data, n - 4)[0] if n >= 4 else 0
        for i in range(min(cnt, 256)):
            o = EMITTER_BASE + i * EMITTER_STRIDE
            if o + EMITTER_STRIDE <= n:
                out.append(o)
    return out


def _tex(data, e):
    key = struct.unpack_from("<I", data, e + 0x54)[0]
    if (key >> 24) == 0xFF:
        return key, "shared", key & 0xFFFFFF
    if key:
        return key, "embedded", None
    return key, "none", None


def _read_emitter(data, e):
    rec = {}
    for name, off in _F32.items():
        rec[name] = round(struct.unpack_from("<f", data, e + off)[0], 5)
    for name, off in _U32.items():
        rec[name] = struct.unpack_from("<I", data, e + off)[0]
    for name, off in _U8.items():
        rec[name] = data[e + off]
    for name, off in _RGBA.items():
        rec[name] = list(data[e + off: e + off + 4])
    key, kind, idx = _tex(data, e)
    rec["tex_key"] = key
    rec["tex_kind"] = kind          # shared (-> shared.pspptb[tex_index]) | embedded | none
    rec["tex_index"] = idx
    return rec


def parse(data: bytes) -> dict:
    """Parse a .pspppprt. Returns position, sections, per-emitter fields (incl
    tex_kind/tex_index), and `editable` (always True now — emitters parse even
    when the file embeds geometry)."""
    if not is_pspppprt(data):
        raise ValueError("not a .pspppprt (section directory sniff failed)")
    sections = list(struct.unpack_from("<5I", data, 0x40))
    has_geometry = any(sections[i] for i in (0, 1, 2))
    pos = [round(v, 5) for v in struct.unpack_from("<3f", data, 0x30)]
    offs = _emitter_offsets(data)
    emitters = [_read_emitter(data, e) for e in offs]
    return {"size": len(data), "count": len(emitters), "sections": sections,
            "has_geometry": has_geometry, "editable": True, "position": pos,
            "emitters": emitters}


def pack(data: bytes, position=None, emitters=None) -> bytes:
    """Apply edits in place (same byte length). `position` = [x,y,z];
    `emitters` = list of partial field dicts (only provided fields are written)."""
    if not is_pspppprt(data):
        raise ValueError("not a .pspppprt")
    buf = bytearray(data)
    if position is not None:
        struct.pack_into("<3f", buf, 0x30, float(position[0]), float(position[1]), float(position[2]))
    offs = _emitter_offsets(data)
    for i, rec in enumerate(emitters or []):
        if rec is None or i >= len(offs):
            continue
        e = offs[i]
        for name, off in _F32.items():
            if rec.get(name) is not None:
                struct.pack_into("<f", buf, e + off, float(rec[name]))
        for name, off in _U32.items():
            if rec.get(name) is not None:
                struct.pack_into("<I", buf, e + off, int(rec[name]) & 0xFFFFFFFF)
        for name, off in _U8.items():
            if rec.get(name) is not None:
                buf[e + off] = int(rec[name]) & 0xFF
        if rec.get("tex_key") is not None:
            struct.pack_into("<I", buf, e + 0x54, int(rec["tex_key"]) & 0xFFFFFFFF)
        for name, off in _RGBA.items():
            if rec.get(name) is not None:
                for k in range(4):
                    buf[e + off + k] = int(rec[name][k]) & 0xFF
    return bytes(buf)
