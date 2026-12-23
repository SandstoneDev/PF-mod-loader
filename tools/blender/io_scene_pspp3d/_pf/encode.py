"""Full re-encoder for .pspp3d geometry.

Same VTYPE/stride. Two paths:
  * unchanged total vertex count -> overwrite positions in place (byte-exact identity,
    works for any model incl. multi-group/multi-list — this is the regression gate).
  * changed count -> rebuild a single-GE-list, single-group model's vertex buffer and
    repoint its group + PRIM count. (Multi-list/multi-group reflow is out of scope; see
    docs/Релокация и full-encode.)

NOTE: The grow (changed-count) path is limited to non-skinned, single-group models.
Skinned models (VTYPE with a 'wt' component) must use the same-count in-place path,
which correctly preserves all per-vertex attributes. Attempting a changed-count re-encode
on a skinned model raises ValueError to avoid silent corruption. Additionally, attributes
other than position (UV, normal) are zeroed for newly grown vertices.

Vertex inputs are scaled floats (pflib.model.decode convention): s16 = round(f*32768).
"""
import struct
from .model import _find_lists, vtype_layout, _scale

_u32 = lambda d, o: struct.unpack_from("<I", d, o)[0]


def _enc_pos(code, val):
    if code == 1:
        return max(-128, min(127, round(val * 128.0)))
    if code == 2:
        return max(-32768, min(32767, round(val * 32768.0)))
    return val                                       # float


def build_vertex_map(data: bytes):
    """Decode-order list of {pos, submesh, group} for the model's renderable vertices."""
    out = []
    for si, info in enumerate(_find_lists(data)):
        lay, stride = vtype_layout(info["vtype"])
        if "pos" not in lay:
            continue
        G = len(info["prims"])
        ga = info["list"] - 8 * G
        if ga < 0:
            continue
        pos_off, pos_code, _ = lay["pos"]
        for gi, (_pt, cnt) in enumerate(info["prims"]):
            vptr = _u32(data, ga + 8 * gi + 4)
            if not (0 <= vptr < len(data) and cnt >= 1 and vptr + cnt * stride <= len(data)):
                continue
            for i in range(cnt):
                bo = vptr + i * stride
                if pos_code == 3:
                    pos = list(struct.unpack_from("<3f", data, bo + pos_off))
                else:
                    fmt = "<3b" if pos_code == 1 else "<3h"
                    pos = [_scale(pos_code, c) for c in struct.unpack_from(fmt, data, bo + pos_off)]
                out.append({"pos": pos, "submesh": si, "group": gi})
    return out


def _write_positions(data):
    """(file_off, pos_off, pos_code) per vertex in decode order (same-count in-place)."""
    vm = []
    for info in _find_lists(data):
        lay, stride = vtype_layout(info["vtype"])
        if "pos" not in lay:
            continue
        G = len(info["prims"])
        ga = info["list"] - 8 * G
        if ga < 0:
            continue
        pos_off, pos_code, _ = lay["pos"]
        for gi, (_pt, cnt) in enumerate(info["prims"]):
            vptr = _u32(data, ga + 8 * gi + 4)
            if not (0 <= vptr < len(data) and cnt >= 1 and vptr + cnt * stride <= len(data)):
                continue
            for i in range(cnt):
                vm.append((vptr + i * stride, pos_off, pos_code))
    return vm


def _pack_pos(buf, off, pos_code, x, y, z):
    if pos_code == 3:
        struct.pack_into("<3f", buf, off, x, y, z)
    else:
        fmt = "<3b" if pos_code == 1 else "<3h"
        struct.pack_into(fmt, buf, off, _enc_pos(pos_code, x), _enc_pos(pos_code, y), _enc_pos(pos_code, z))


def reencode(data: bytes, submeshes) -> bytes:
    """submeshes = list (one per GE list) of new vertex lists [(x,y,z), ...] (scaled floats).

    Same total count -> in-place position overwrite (byte-exact). Changed count ->
    single-list/single-group rebuild.
    """
    new_verts = [v for sub in submeshes for v in sub]
    positions = _write_positions(data)
    if len(new_verts) == len(positions):
        out = bytearray(data)
        for (base, pos_off, pos_code), (x, y, z) in zip(positions, new_verts):
            _pack_pos(out, base + pos_off, pos_code, x, y, z)
        return bytes(out)
    # changed-count path
    lists = _find_lists(data)
    if len(lists) != 1:
        raise ValueError(f"changed-count re-encode supports exactly 1 GE list, got {len(lists)}")
    info = lists[0]
    lay, stride = vtype_layout(info["vtype"])
    if "pos" not in lay or len(info["prims"]) != 1:
        raise ValueError("changed-count re-encode supports a single group with positions")
    # Bug B fix: skinned models must use the same-count in-place path to preserve weights
    if "wt" in lay:
        raise ValueError(
            "changed-count re-encode is not supported for skinned models (VTYPE has weights); "
            "use a same-count edit, which preserves all attributes"
        )
    pos_off, pos_code, _ = lay["pos"]
    ga = info["list"] - 8
    vptr = _u32(data, ga + 4)
    vcount_old = _u32(data, ga + 0)
    old_block = vcount_old * stride
    new_block = bytearray(len(new_verts) * stride)
    for i, (x, y, z) in enumerate(new_verts):
        _pack_pos(new_block, i * stride + pos_off, pos_code, x, y, z)
    # Bug A fix: pad new_block so trailing group+GE-list stays 4-byte aligned
    new_block += b"\x00" * ((-len(new_block)) % 4)
    out = bytearray(data[:vptr]) + new_block + data[vptr + old_block:]
    # locate the (shifted) list + group in the rebuilt buffer and fix counts
    info2 = _find_lists(bytes(out))[0]
    ga2 = info2["list"] - 8
    struct.pack_into("<I", out, ga2 + 0, len(new_verts))      # group vtxCount
    k = info2["list"] + 4                                     # walk to the PRIM (cmd 0x04)
    while k < len(out) - 4:
        cmd = _u32(out, k) >> 24
        if cmd == 0x04:
            ptype = (_u32(out, k) >> 16) & 7
            struct.pack_into("<I", out, k, (0x04 << 24) | (ptype << 16) | len(new_verts))
            break
        if cmd in (0x0B, 0x0F):
            break
        k += 4
    return bytes(out)


def _inv_affine(w):
    """Inverse of a row-major 4x4 affine (row-vector convention, model._xform)."""
    a, b, c = w[0:3], w[4:7], w[8:11]
    det = (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
           + a[2] * (b[0] * c[1] - b[1] * c[0]))
    if abs(det) < 1e-12:
        raise ValueError("node matrix is singular")
    inv = [[(b[1] * c[2] - b[2] * c[1]) / det, (a[2] * c[1] - a[1] * c[2]) / det, (a[1] * b[2] - a[2] * b[1]) / det],
           [(b[2] * c[0] - b[0] * c[2]) / det, (a[0] * c[2] - a[2] * c[0]) / det, (a[2] * b[0] - a[0] * b[2]) / det],
           [(b[0] * c[1] - b[1] * c[0]) / det, (a[1] * c[0] - a[0] * c[1]) / det, (a[0] * b[1] - a[1] * b[0]) / det]]
    t = w[12:15]
    ti = [-(t[0] * inv[0][j] + t[1] * inv[1][j] + t[2] * inv[2][j]) for j in range(3)]
    return [inv[0][0], inv[0][1], inv[0][2], 0.0,
            inv[1][0], inv[1][1], inv[1][2], 0.0,
            inv[2][0], inv[2][1], inv[2][2], 0.0,
            ti[0], ti[1], ti[2], 1.0]


def _same_matrix(m, w, tol=1e-5):
    scale = max(1.0, max(abs(c) for c in w))
    return all(abs(x - y) <= tol * scale for x, y in zip(m, w))


def _pos_raw(code, val, limit_steps=2):
    """Quantize one coordinate like _enc_pos; None when it leaves the storable range
    by more than `limit_steps` quantization steps (clamped within that slack)."""
    if code == 3:
        return float(val)
    one = 128.0 if code == 1 else 32768.0
    raw = round(val * one)
    lo, hi = (-128, 127) if code == 1 else (-32768, 32767)
    if raw < lo - limit_steps or raw > hi + limit_steps:
        return None
    return max(lo, min(hi, raw))


def reencode_vehicle(data: bytes, parts) -> bytes:
    """Write edited vehicle (.psppve) parts back in place.

    `parts` maps a part index (the order of model.decode_va(data, local=True)) to
    {"verts": [(x, y, z), ...], "matrix": 16 floats or None, "node": int, "off": int,
    "name": str}. `verts` are the part's vertices in its node space (scaled floats,
    as decode_va gives them). `matrix` is the part's current placement in the
    vehicle (row-major, row-vector convention, like decode_va's `_world`); when it
    differs from the node matrix the vertices are moved into the node space with
    the inverse node matrix (group scale included). `node`/`off` (optional) must
    match the source part, otherwise the file is not the one the parts came from.

    Each part keeps its vertex count: the parts share one file and its display
    lists, so adding or removing vertices would need a relayout. Positions are
    quantized as the file stores them (s8/s16 in the node's unit box, or float).
    The extra morph copies (crushed body) get the same offset as morph 0. A
    display list drawn by several nodes is one set of vertices: if two parts that
    share it were edited differently, ValueError. Unedited vertices keep their
    bytes, so an unedited export is byte-identical. Errors are ValueError."""
    from .model import decode_va, _xform
    layout = decode_va(data, local=True)
    if not layout or not all("_world" in m for m in layout):
        raise ValueError("not a vehicle (.psppve) file: no scene-graph parts")
    out = bytearray(data)
    written = {}                                      # vertex row offset -> (part label, raw tuple)
    for idx in sorted(parts):
        p = parts[idx]
        label = p.get("name") or "part %d" % idx
        if not (0 <= idx < len(layout)):
            raise ValueError("%s: no part #%d in the source file (re-import it)" % (label, idx))
        src = layout[idx]
        if ("node" in p and p["node"] != src["_node"]) or ("off" in p and p["off"] != src["_off"]):
            raise ValueError("%s: does not match part #%d of the source file (re-import it)" % (label, idx))
        verts = [tuple(v) for v in p["verts"]]
        if len(verts) != len(src["verts"]):
            raise ValueError(
                "%s: vertex count changed (%d -> %d). A model with many submeshes (.psppve) keeps the "
                "vertex count of every part: move vertices, but do not add or delete them "
                "(no subdivide, extrude, merge or decimate)." % (label, len(src["verts"]), len(verts)))
        m = p.get("matrix")
        w = src["_world"]
        if m is not None and not _same_matrix(list(m), w):
            inv = _inv_affine(w)
            verts = [_xform(_xform(v, m), inv) for v in verts]
        pos_off, code, stride, morphs = src["_fmt"]
        one = stride // max(1, morphs)
        fmt = "<3f" if code == 3 else ("<3b" if code == 1 else "<3h")
        k = 0
        for vptr, cnt in src["_vb"]:
            for i in range(cnt):
                row = vptr + i * stride
                v = verts[k]
                k += 1
                raw = tuple(_pos_raw(code, c) for c in v)
                if None in raw:
                    lim = "+-1 (stored as s8/s16)" if code != 3 else ""
                    raise ValueError(
                        "%s: vertex %d is outside its node box %s after moving it into node space "
                        "(%.4f, %.4f, %.4f). Keep the part's vertices inside the original part size."
                        % (label, k - 1, lim, v[0], v[1], v[2]))
                old = struct.unpack_from(fmt, data, row + pos_off)
                if raw == old:
                    written.setdefault(row, (label, raw, False))
                    continue
                prev = written.get(row)
                if prev is not None and prev[2] and prev[1] != raw:
                    raise ValueError(
                        "%s and %s share the same vertices in the file (one display list drawn by "
                        "several nodes) but were edited differently; edit only one of them."
                        % (prev[0], label))
                written[row] = (label, raw, True)
                struct.pack_into(fmt, out, row + pos_off, *raw)
                for mk in range(1, morphs):           # crushed copy follows the edit
                    mo = row + mk * one + pos_off
                    mold = struct.unpack_from(fmt, data, mo)
                    if code == 3:
                        mnew = tuple(a + (b - c) for a, b, c in zip(mold, raw, old))
                    else:
                        lo, hi = (-128, 127) if code == 1 else (-32768, 32767)
                        mnew = tuple(max(lo, min(hi, a + (b - c))) for a, b, c in zip(mold, raw, old))
                    struct.pack_into(fmt, out, mo, *mnew)
    return bytes(out)


def _audit_groups(data):
    """Yield (vptr, stored_vtxCount, stride) for every group — for in-bounds checks."""
    for info in _find_lists(data):
        lay, stride = vtype_layout(info["vtype"])
        if "pos" not in lay:
            continue
        G = len(info["prims"])
        ga = info["list"] - 8 * G
        if ga < 0:
            continue
        for gi in range(G):
            yield (_u32(data, ga + 8 * gi + 4), _u32(data, ga + 8 * gi + 0), stride)
