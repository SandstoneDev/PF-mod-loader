"""Skeleton parser for Pursuit Force character models (272-byte scene-nodes)."""
import struct

NODE_STRIDE = 272
_u32 = lambda d, o: struct.unpack_from("<I", d, o)[0]
_s32 = lambda d, o: struct.unpack_from("<i", d, o)[0]


def parse_skeleton(data: bytes, model_base: int = 0) -> list:
    """Return bones [{id, parent_index, matrix_world[16], matrix_local[16]}].

    matrix_world / matrix_local are row-major 4x4 (translation in elements 12,13,14).
    parent_index is -1 for the root; otherwise the index into the returned list.
    """
    sec_rel = _u32(data, model_base + 0x18)             # header[6]
    if sec_rel == 0:
        return []
    sec = model_base + sec_rel
    count = _u32(data, sec + 0)
    arr = model_base + _u32(data, sec + 4)
    bones = []
    for i in range(count):
        no = arr + i * NODE_STRIDE
        mw = list(struct.unpack_from("<16f", data, no + 0xC0))
        ml = list(struct.unpack_from("<16f", data, no + 0x80))
        parent_ptr = _u32(data, no + 0x100)
        if parent_ptr == 0:
            parent_index = -1
        else:
            parent_index = (model_base + parent_ptr - arr) // NODE_STRIDE
        bones.append({"id": _s32(data, no + 0x104),
                      "parent_index": parent_index,
                      "matrix_world": mw, "matrix_local": ml})
    return bones
