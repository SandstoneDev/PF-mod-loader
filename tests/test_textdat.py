import glob
import struct
import pytest
from pflib import textdat


def _make(strings):
    return textdat.build(strings)


def test_roundtrip():
    strs = ["Disk Error. Please Insert Disk.", "Start", "Café", "Press \xa5 to accept"]
    data = _make(strs)
    assert textdat.is_textdat(data)
    p = textdat.read(data)
    assert p["strings"] == strs
    assert p["version"] == 2 and p["flags"] == 0x29


def test_edit_rebuild():
    data = _make(["one", "two", "three"])
    p = textdat.read(data)
    p["strings"][1] = "TWO MUCH LONGER NOW"        # length change → full rebuild handles it
    out = textdat.build(p["strings"])
    assert textdat.read(out)["strings"] == ["one", "TWO MUCH LONGER NOW", "three"]


def test_reject_non_textdat():
    assert not textdat.is_textdat(b"\x00" * 32)
    with pytest.raises(ValueError):
        textdat.read(b"\x00" * 32)


def test_real_textdat_byte_exact():
    from tests import gamedata
    fs = gamedata.glob("Data/Text/*.dat")
    if not fs:
        pytest.skip(gamedata.REASON if gamedata.root() is None else "no Text/*.dat available")
    data = open(fs[0], "rb").read()
    if not textdat.is_textdat(data):
        pytest.skip("not a string table")
    p = textdat.read(data)
    assert len(p["strings"]) > 0
    assert textdat.build(p["strings"]) == data       # canonical round-trip is byte-exact
