"""Structural walker for Pursuit Force skinned geometry (.chpsp model slot[7]).

Yields, per submesh: the bone palette, weighted vertices (pos/uv + [(bone, weight)]),
and triangle faces. Reuses pflib.model.vtype_layout for the GE vertex layout.
"""
import struct
from .model import vtype_layout, _faces, _scale

_u32 = lambda d, o: struct.unpack_from("<I", d, o)[0]
_u16 = lambda d, o: struct.unpack_from("<H", d, o)[0]


def _prim_types(d, dl_off):
    """Scan display list starting at dl_off for PRIM commands (cmd byte 0x04).
    Returns list of prim type values ((word >> 16) & 7) in order encountered.
    Stops at END (0x0F) or FINISH (0x0B)."""
    types, k = [], dl_off + 4
    while k < len(d) - 4:
        w = _u32(d, k)
        cmd = w >> 24
        if cmd == 0x04:
            types.append((w >> 16) & 7)
        elif cmd in (0x0B, 0x0F):
            break
        k += 4
    return types


def _read_vertex(d, base, lay):
    pos_off, pos_code, _ = lay["pos"]
    if pos_code == 3:
        pos = list(struct.unpack_from("<3f", d, base + pos_off))
    else:
        fmt = "<3b" if pos_code == 1 else "<3h"
        pos = [_scale(pos_code, c) for c in struct.unpack_from(fmt, d, base + pos_off)]
    uv = [0.0, 0.0]
    if "tex" in lay:
        to, tc, _ = lay["tex"]
        if tc == 3:
            uv = list(struct.unpack_from("<2f", d, base + to))
        elif tc == 1:
            uv = [c / 128.0 for c in struct.unpack_from("<2B", d, base + to)]   # UNSIGNED u8 texcoord
        else:
            uv = [c / 32768.0 for c in struct.unpack_from("<2h", d, base + to)]
    return pos, uv


def _read_weights(d, base, lay, palette):
    """Read the weight component bytes and resolve to [(global_bone, normalized_weight)]."""
    if "wt" not in lay:
        return []
    wt_off, wt_code, wt_bytes = lay["wt"]
    nwt = wt_bytes // (1 if wt_code == 1 else 2 if wt_code == 2 else 4)
    raw = []
    for i in range(nwt):
        if wt_code == 1:
            raw.append(d[base + wt_off + i])
        elif wt_code == 2:
            raw.append(_u16(d, base + wt_off + 2 * i))
        else:
            raw.append(struct.unpack_from("<f", d, base + wt_off + 4 * i)[0])
    limit = min(len(palette), nwt)
    pairs = [(palette[i], raw[i]) for i in range(limit) if raw[i] > 0]
    total = sum(w for _, w in pairs) or 1.0
    return [(b, w / total) for b, w in pairs]


def parse_skin(data: bytes, model_base: int = 0) -> list:
    """Return submeshes: [{palette:[int], vertices:[{pos,uv,weights}], faces:[[a,b,c]]}]."""
    sec_rel = _u32(data, model_base + 0x1C)             # header[7]
    if sec_rel == 0:
        return []
    sec = model_base + sec_rel
    count = _u32(data, sec + 0)
    arr = model_base + _u32(data, sec + 4)
    out = []
    for ci in range(count):
        cont = model_base + _u32(data, arr + 4 * ci)
        pal_ptr = model_base + _u32(data, cont + 0)
        pal_len = _u32(data, cont + 4)
        palette = list(data[pal_ptr:pal_ptr + pal_len])
        # Per-container vertex position scale (engine sub_18E418): s16 positions are
        # bbox-normalized to [-1,1]; the un-normalization factor (max-abs bbox extent,
        # clamped [1,512]) is stored at +0x14 and applied UNIFORMLY to x,y,z (bias 0).
        # Reverses the compression so the skin matches the skeleton -> no skinning stretch.
        pos_scale = struct.unpack_from("<f", data, cont + 0x14)[0]
        if not (1.0 <= pos_scale <= 512.0):
            pos_scale = 1.0
        mesh_arr = model_base + _u32(data, cont + 8)
        mesh_count = _u32(data, cont + 12)
        for mi in range(mesh_count):
            sm = mesh_arr + mi * 16
            matref = _u32(data, sm + 0)             # -> material (mb+matref) -> texref (see chtex)
            grp_arr = model_base + _u32(data, sm + 4)
            grp_count = _u16(data, sm + 8)
            dl = model_base + _u32(data, sm + 12)
            vtype = _u32(data, dl) & 0xFFFFFF
            lay, stride = vtype_layout(vtype)
            if "pos" not in lay:
                continue
            verts, faces = [], []
            ptypes = _prim_types(data, dl)
            for gi in range(grp_count):
                vcount = _u32(data, grp_arr + 8 * gi + 0)
                vptr = model_base + _u32(data, grp_arr + 8 * gi + 4)
                base_idx = len(verts)
                for vi in range(vcount):
                    vb = vptr + vi * stride
                    pos, uv = _read_vertex(data, vb, lay)
                    pos = [c * pos_scale for c in pos]
                    wts = _read_weights(data, vb, lay, palette)
                    verts.append({"pos": pos, "uv": uv, "weights": wts})
                ptype = ptypes[gi] if gi < len(ptypes) else 4
                faces += _faces(ptype, base_idx, vcount)
            out.append({"palette": palette, "vertices": verts, "faces": faces, "matref": matref})
    return out
