import os
import pytest
from pflib import charcollision

from tests import gamedata


def _data():
    return gamedata.need("Data/Characters/FullCharacter.pph").read_bytes()


def test_parse_rig():
    d = _data()
    assert charcollision.is_fullcharacter(d)
    r = charcollision.parse(d)
    assert r["count"] == 10
    assert len(r["rig_transform"]) == 16
    assert [s["bone_id"] for s in r["shapes"]] == [1, 9, 5, 17, 14, 13, 10, 6, 18, 15]
    for s in r["shapes"]:
        assert s["leaf_type"] == 2
        assert all(0.0 < h < 1.0 for h in s["half_extents"])
        assert all(abs(v) < 5.0 for v in s["local_pos"])
    # L/R symmetric pairs share half-extents
    sh = r["shapes"]
    for a, b in [(1, 2), (3, 4), (6, 7), (8, 9)]:
        assert all(abs(x - y) < 0.01 for x, y in zip(sh[a]["half_extents"], sh[b]["half_extents"]))


def test_write_shape_byte_safe():
    d = _data()
    out = charcollision.write_shape(d, 0, half_extents=[0.5, 0.4, 0.3], local_pos=[1.0, 2.0, 3.0])
    assert len(out) == len(d)
    r = charcollision.parse(out)
    assert r["shapes"][0]["half_extents"] == [0.5, 0.4, 0.3]
    assert r["shapes"][0]["local_pos"] == [1.0, 2.0, 3.0]


def test_reject_non_fullcharacter():
    assert not charcollision.is_fullcharacter(b"\x00" * 0xA00)
