import struct
from pflib.encode import reencode, build_vertex_map, _audit_groups
from pflib.model import decode
from tests.fixtures import make_pspp3d_min

def test_identity_same_count():
    orig = make_pspp3d_min([(10, 20, 30), (40, 50, 60), (70, 80, 90), (11, 22, 33)])
    vmap = build_vertex_map(orig)
    verts = [v["pos"] for v in vmap]                 # decoded scaled-float positions
    out = reencode(orig, [verts])                    # one submesh, same count
    assert out == orig                               # byte-identical regression gate

def test_grow_vertex_count():
    orig = make_pspp3d_min([(10, 20, 30), (40, 50, 60), (70, 80, 90), (11, 22, 33)])
    new_raw = [1, 2, 3, 4, 5, 6]                      # desired raw int16 per vertex (x=y=z)
    new = [(r / 32768, r / 32768, r / 32768) for r in new_raw]   # scaled-float input
    out = reencode(orig, [new])                      # 4 -> 6 verts
    meshes = decode(out)
    assert len(meshes) == 1
    assert len(meshes[0]["verts"]) == 6
    got = [round(v[0] * 32768) for v in meshes[0]["verts"]]
    assert got == new_raw

def test_reloc_in_bounds():
    orig = make_pspp3d_min([(10, 20, 30), (40, 50, 60), (70, 80, 90), (11, 22, 33)])
    out = reencode(orig, [[(i / 32768, i / 32768, i / 32768) for i in range(10)]])   # grow to 10
    for vptr, vcount, stride in _audit_groups(out):
        assert vptr % 16 == 0
        assert vptr + vcount * stride <= len(out)

import pytest
from pathlib import Path
from tests import gamedata

@gamedata.requires("Data/Effects/GunFlashRocketLauncher.pspp3d")
def test_real_identity():
    data = gamedata.need("Data/Effects/GunFlashRocketLauncher.pspp3d").read_bytes()
    vmap = build_vertex_map(data)
    verts = [v["pos"] for v in vmap]
    out = reencode(data, [verts])
    assert out == data


def test_grow_odd_delta_4_to_5():
    orig = make_pspp3d_min([(10, 20, 30), (40, 50, 60), (70, 80, 90), (11, 22, 33)])
    new = [(i / 32768, i / 32768, i / 32768) for i in range(5)]   # 4 -> 5 (odd delta, stride 6)
    out = reencode(orig, [new])
    meshes = decode(out)
    assert len(meshes[0]["verts"]) == 5

def test_grow_skinned_raises():
    import pytest
    from tests.fixtures import make_skin_container
    data, mb = make_skin_container(palette=[5, 2],
        verts=[((0, 0, 0), (96, 32)), ((1, 0, 0), (128, 0)),
               ((1, 1, 0), (64, 64)), ((0, 1, 0), (0, 128))])
    # changing the count on a skinned (VTYPE 0x1C321, has weights) model must raise, not corrupt
    with pytest.raises(ValueError):
        reencode(data, [[(0.0, 0.0, 0.0)] * 6])   # 4 -> 6 on a skinned model
