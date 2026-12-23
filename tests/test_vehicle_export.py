"""Vehicle (.psppve) write-back of edited parts (encode.reencode_vehicle) on the
synthetic vehicle of test_vehicle_nodes (no game data)."""
import math
import struct

import pytest

from pflib import encode, model
from tests.test_vehicle_nodes import _build


def _parts(data, **over):
    """Every part as the Blender add-on sends it, unedited."""
    out = {}
    for i, m in enumerate(model.decode_va(data, local=True)):
        out[i] = {"verts": [tuple(v) for v in m["verts"]], "matrix": list(m["_world"]),
                  "node": m["_node"], "off": m["_off"], "name": "p%d" % i}
    return out


def _raw(data, part, k=0, morph=0):
    m = model.decode_va(data, local=True)[part]
    pos_off, code, stride, morphs = m["_fmt"]
    vptr, _cnt = m["_vb"][0]
    return struct.unpack_from("<3h", data, vptr + k * stride + morph * (stride // morphs) + pos_off)


@pytest.mark.parametrize("morph", [False, True])
def test_unedited_is_byte_identical(morph):
    data = _build(morph)
    assert [m["_node"] for m in model.decode_va(data, local=True)] == [0, 1, 3]
    assert encode.reencode_vehicle(data, _parts(data)) == data


def test_vertex_edit_goes_to_its_submesh_and_morph_follows():
    data = _build(morph=True)
    parts = _parts(data)
    v = parts[2]["verts"][0]                              # node3, group C (32000, 0, 0)
    parts[2]["verts"][0] = (v[0] - 0.25, v[1] + 0.25, v[2])
    out = encode.reencode_vehicle(data, parts)
    assert _raw(out, 2) == (32000 - 8192, 8192, 0)
    assert _raw(out, 2, morph=1) == (-32768, -30000 + 8192, -30000)   # crushed copy shifted alike (X clamped)
    assert _raw(out, 0) == _raw(data, 0)                  # other submeshes untouched
    changed = [i for i in range(len(data)) if out[i] != data[i]]
    assert len(changed) <= 12                             # one s16 vertex, two morph copies


def test_moved_part_goes_back_through_inverse_node_matrix():
    data = _build()
    parts = _parts(data)
    m = list(parts[0]["matrix"])                          # node0: group scale 2.0 at origin
    m[12] += 1.0                                          # object moved +1 in X
    parts[0]["matrix"] = m
    out = encode.reencode_vehicle(data, parts)
    assert _raw(out, 0, 0) == (32767, 0, 0)               # 1.0 is one step past s16: clamped
    assert _raw(out, 0, 1) == (16384, 16384, 0)           # +1 world = +0.5 node units (scale 2)
    posed = [m for m in model.decode_va(out) if m["_node"] == 0][0]["verts"]
    assert [round(c, 4) for c in posed[1]] == [1.0, 1.0, 0.0]


def test_rotated_and_scaled_part():
    data = _build()
    parts = _parts(data)
    a = math.radians(90)
    rot = [math.cos(a), math.sin(a), 0, 0, -math.sin(a), math.cos(a), 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    w = parts[2]["matrix"]                                # node3: scale 0.5 at (0, 3, 0)
    # same world positions through another matrix: verts expressed in that matrix's space
    inv_rot = encode._inv_affine(rot)
    parts[2]["matrix"] = [sum(rot[r * 4 + k] * w[k * 4 + c] for k in range(4)) for r in range(4) for c in range(4)]
    parts[2]["verts"] = [model._xform(v, inv_rot) for v in parts[2]["verts"]]
    assert encode.reencode_vehicle(data, parts) == data


def test_inv_affine():
    w = [0.0, 2.0, 0.0, 0, -2.0, 0.0, 0.0, 0, 0.0, 0.0, 2.0, 0, 1.0, 2.0, 3.0, 1]
    inv = encode._inv_affine(w)
    for p in [(0.1, 0.2, 0.3), (-1.0, 0.5, 4.0)]:
        q = model._xform(model._xform(p, w), inv)
        assert all(abs(x - y) < 1e-9 for x, y in zip(p, q))
    with pytest.raises(ValueError):
        encode._inv_affine([0.0] * 16)


def test_changed_vertex_count_is_refused_clearly():
    data = _build()
    parts = _parts(data)
    parts[1]["verts"].append((0.0, 0.0, 0.0))
    with pytest.raises(ValueError, match=r"p1: vertex count changed \(3 -> 4\)"):
        encode.reencode_vehicle(data, parts)


def test_vertex_outside_node_box_is_refused():
    data = _build()
    parts = _parts(data)
    parts[0]["verts"][0] = (1.5, 0.0, 0.0)
    with pytest.raises(ValueError, match="outside its node box"):
        encode.reencode_vehicle(data, parts)


def test_shared_display_list():
    data = _build()                                       # node0 and node1 draw the same list
    parts = _parts(data)
    parts[0]["verts"][2] = (0.0, 0.0, 0.25)
    out = encode.reencode_vehicle(data, parts)            # node1 unedited: node0's edit wins
    assert _raw(out, 0, 2) == _raw(out, 1, 2) == (0, 0, 8192)
    parts[1]["verts"][2] = (0.0, 0.0, 0.125)
    with pytest.raises(ValueError, match="share the same vertices"):
        encode.reencode_vehicle(data, parts)


def test_subset_and_mismatch():
    data = _build()
    parts = _parts(data)
    only = {2: parts[2]}                                  # parts left out keep their bytes
    assert encode.reencode_vehicle(data, only) == data
    bad = dict(parts[2], node=5)
    with pytest.raises(ValueError, match="re-import"):
        encode.reencode_vehicle(data, {2: bad})
    with pytest.raises(ValueError, match="re-import"):
        encode.reencode_vehicle(data, {7: parts[2]})


def test_not_a_vehicle():
    blob = bytearray(_build())
    struct.pack_into("<I", blob, 4, 0)                    # no node chain
    with pytest.raises(ValueError, match="not a vehicle"):
        encode.reencode_vehicle(bytes(blob), {0: {"verts": []}})
