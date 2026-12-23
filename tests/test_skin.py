import pytest, struct
from pathlib import Path
from pflib.skin import parse_skin
from tests.fixtures import make_skin_container

def test_single_submesh_weights():
    data, mb = make_skin_container(palette=[5, 2],
        verts=[((0, 0, 0), (96, 32)), ((1, 0, 0), (128, 0)),
               ((1, 1, 0), (64, 64)), ((0, 1, 0), (0, 128))])
    subs = parse_skin(data, mb)
    assert len(subs) == 1
    s = subs[0]
    assert s["palette"] == [5, 2]
    assert len(s["vertices"]) == 4
    w0 = dict(s["vertices"][0]["weights"])
    assert round(w0[5], 3) == 0.75 and round(w0[2], 3) == 0.25
    w1 = dict(s["vertices"][1]["weights"])
    assert list(w1) == [5] and round(w1[5], 3) == 1.0
    assert len(s["faces"]) == 2

def test_pos_scale_uniform_applied():
    # per-container +0x14 scale un-normalizes s16 positions uniformly (all 3 axes, bias 0)
    bv = [((100, 200, 300), (128, 0)), ((1, 2, 3), (128, 0)),
          ((4, 5, 6), (64, 64)), ((7, 8, 9), (0, 128))]
    p1 = parse_skin(*make_skin_container(palette=[5, 2], verts=bv, pos_scale=1.0))[0]["vertices"][0]["pos"]
    p2 = parse_skin(*make_skin_container(palette=[5, 2], verts=bv, pos_scale=2.0))[0]["vertices"][0]["pos"]
    assert all(abs(p2[i] - 2.0 * p1[i]) < 1e-5 for i in range(3))   # uniform across x,y,z

from tests import gamedata

@gamedata.requires("Data/Characters/Convicts_Lieutenant.chpsp")
def test_real_convicts_skin():
    from pflib.chpsp import parse_header
    data = gamedata.need("Data/Characters/Convicts_Lieutenant.chpsp").read_bytes()
    mb = parse_header(data)["model_offsets"][0]
    subs = parse_skin(data, mb)
    assert len(subs) >= 1
    all_bones = set()
    for s in subs:
        assert 1 <= len(s["palette"]) <= 8
        for v in s["vertices"]:
            assert v["weights"]
            assert abs(sum(w for _, w in v["weights"]) - 1.0) < 0.02
            for b, _ in v["weights"]:
                all_bones.add(b)
    assert max(all_bones) < 21
