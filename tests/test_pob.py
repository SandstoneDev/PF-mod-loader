import struct
import pytest
from pflib import pob


def _make_pob(base=0x210):
    size = base + 0x80
    data = bytearray(size)
    struct.pack_into("<I", data, 0x44, 13)        # type_id
    struct.pack_into("<I", data, 0x50, 0x70)      # header-size sniff
    struct.pack_into("<I", data, 0x54, base)      # model base
    struct.pack_into("<f", data, base - 0x40, 15.0)        # mass
    struct.pack_into("<f", data, base - 0x3C, 1.0 / 15.0)  # inv mass
    struct.pack_into("<f", data, base - 0x18, 0.3)         # friction
    struct.pack_into("<f", data, base - 0x14, 0.3)         # restitution
    struct.pack_into("<3f", data, base - 0x10, 0.27, 0.6, 0.27)  # bbox
    return bytes(data)


def test_parse():
    p = pob.parse(_make_pob())
    assert pob.is_pob(_make_pob())
    assert p["type_id"] == 13 and p["mass"] == 15.0
    assert p["friction"] == 0.3 and p["restitution"] == 0.3
    assert p["bbox"] == [0.27, 0.6, 0.27]


def test_pack_mass_syncs_invmass():
    data = _make_pob()
    out = pob.pack(data, {"mass": 30.0, "friction": 0.5, "bbox": [1.0, 2.0, 3.0]})
    assert len(out) == len(data)
    p = pob.parse(out)
    assert p["mass"] == 30.0
    assert abs(p["inv_mass"] - 1.0 / 30.0) < 1e-4     # auto-synced (parse rounds to 5dp)
    assert p["friction"] == 0.5 and p["bbox"] == [1.0, 2.0, 3.0]


def test_reject_non_pob():
    assert not pob.is_pob(b"\x00" * 0x60)
    with pytest.raises(ValueError):
        pob.parse(b"\x00" * 0x60)
