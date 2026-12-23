"""pflib.charcollision — FullCharacter.pph (shared per-bone box collision rig).

NOT a model and NOT the version-1 wall/box collision (.pph) format. It is one
shared, relocatable "pob-style" physics object: 10 box hit-volumes, one bound to
each major skeleton joint (torso/head/arms/legs), used for vehicle-contact /
takedown / ragdoll collision on every character. RE'd from loader sub_3BF9C
@0x3BF9C (base 0).

Layout (2560 B): header = 3 section base offsets {A@0x00=0x10, B@0x04=0x820,
C@0x08=0x920}. Section A holds the rig container @0x190 (count@+4, body-offset
table @0x1B0, rig world matrix @0x1E0) + 10 box bodies @0x6E0 stride 0x20
(leaf type@+0x04==2, half-extents@+0x10 as 3 f32). Section C: bone-id list
@0x930, joint local positions @0x960 stride 16.
"""
import struct

_u32 = lambda d, o: struct.unpack_from("<I", d, o)[0]
_f3 = lambda d, o: list(struct.unpack_from("<3f", d, o))
_f16 = lambda d, o: list(struct.unpack_from("<16f", d, o))


def is_fullcharacter(data: bytes) -> bool:
    """Sniff: pob-style section table with C base == 0x920 (vs version-1 .pph count)."""
    if len(data) < 0xA00:
        return False
    try:
        return _u32(data, 0x00) == 0x10 and _u32(data, 0x08) == 0x920
    except struct.error:
        return False


def parse(data: bytes) -> dict:
    """Decode FullCharacter.pph -> per-bone box collision rig.

    Returns {count, rig_transform[16], shapes:[{index, bone_id, leaf_type,
    half_extents[3], local_pos[3], file_off_half, file_off_pos}]}.
    rig_transform + local_pos are model/skeleton space (overlay the char mesh).
    """
    if not is_fullcharacter(data):
        raise ValueError("not a FullCharacter.pph (pob-style section table)")
    secA = _u32(data, 0x00)
    secC = _u32(data, 0x08)
    cont = secA + 0x180                       # rig container @0x190
    count = _u32(data, cont + 4)
    tbl = cont + 0x20                          # body-offset table @0x1B0
    body_offs = [_u32(data, tbl + i * 4) for i in range(count)]
    rig_transform = _f16(data, cont + 0x50)    # body world matrix @0x1E0
    edges_off = _u32(data, secC + 0x00)        # bone-id list
    pos_off = _u32(data, secC + 0x08)          # joint positions
    bone_ids = [_u32(data, edges_off + i * 4) for i in range(count)]
    shapes = []
    for i in range(count):
        bo = body_offs[i]
        shapes.append({
            "index": i, "bone_id": bone_ids[i],
            "leaf_type": _u32(data, bo + 0x04),
            "half_extents": [round(v, 6) for v in _f3(data, bo + 0x10)],
            "local_pos": [round(v, 6) for v in _f3(data, pos_off + i * 16)],
            "file_off_half": bo + 0x10,
            "file_off_pos": pos_off + i * 16,
        })
    return {"count": count, "rig_transform": rig_transform, "shapes": shapes}


def write_shape(data: bytes, index: int, half_extents=None, local_pos=None) -> bytes:
    """Patch one box's half-extents and/or joint position in place (byte-safe;
    plain inline f32, no relocation). Returns new bytes (same length)."""
    info = parse(data)
    if not (0 <= index < info["count"]):
        raise IndexError("shape index out of range")
    s = info["shapes"][index]
    buf = bytearray(data)
    if half_extents is not None:
        struct.pack_into("<3f", buf, s["file_off_half"], *[float(x) for x in half_extents[:3]])
    if local_pos is not None:
        struct.pack_into("<3f", buf, s["file_off_pos"], *[float(x) for x in local_pos[:3]])
    return bytes(buf)
