import pytest, struct
from pathlib import Path
from pflib.rig import parse_skeleton
from tests.fixtures import make_skeleton_section

def test_two_bone_chain():
    data, model_base = make_skeleton_section([
        {"id": -1, "parent": None, "world_t": (0, 0, 0)},
        {"id": 0,  "parent": 0,    "world_t": (0, 1, 0)},
    ])
    bones = parse_skeleton(data, model_base)
    assert len(bones) == 2
    assert bones[0]["parent_index"] == -1
    assert bones[1]["parent_index"] == 0
    assert bones[0]["id"] == -1 and bones[1]["id"] == 0
    assert [round(bones[1]["matrix_world"][i], 3) for i in (12, 13, 14)] == [0.0, 1.0, 0.0]

from tests import gamedata

@gamedata.requires("Data/Characters/Convicts_Lieutenant.chpsp")
def test_real_convicts_skeleton():
    from pflib.chpsp import parse_header
    data = gamedata.need("Data/Characters/Convicts_Lieutenant.chpsp").read_bytes()
    mb = parse_header(data)["model_offsets"][0]
    bones = parse_skeleton(data, mb)
    assert len(bones) == 21
    assert bones[0]["parent_index"] == -1
    for b in bones:
        assert -1 <= b["parent_index"] < len(bones)
