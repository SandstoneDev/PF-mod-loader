import pytest
from pathlib import Path
from pflib.chpsp import parse_header, is_chpsp
from tests.fixtures import make_chpsp_header

def test_is_chpsp():
    assert is_chpsp(make_chpsp_header([0x30]))
    assert not is_chpsp(b"\x01###....")

def test_header_offsets():
    h = parse_header(make_chpsp_header([0x30, 0x10030]))
    assert h["version"] == 1
    assert h["model_offsets"] == [0x30, 0x10030]

from tests import gamedata

@gamedata.requires("Data/Characters/Convicts_Lieutenant.chpsp")
def test_real_convicts():
    data = gamedata.need("Data/Characters/Convicts_Lieutenant.chpsp").read_bytes()
    h = parse_header(data)
    assert h["version"] == 1
    assert h["model_offsets"][0] == 0x30
    assert h["count"] == 3
