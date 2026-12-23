import os
import struct
import wave
import io
import pytest
from pflib import eva


def _make_eva(samples):
    """samples: list of (offset,size,rate). Build a minimal .eva."""
    data = bytearray(8 + len(samples) * eva.STRIDE)
    struct.pack_into("<II", data, 0, len(samples), 8)
    for i, (off, size, rate) in enumerate(samples):
        base = 8 + i * eva.STRIDE
        struct.pack_into("<4I", data, base, 0xFFFFFFFF, off, size, rate)
    return bytes(data)


def test_parse():
    d = _make_eva([(0, 16, 22050), (16, 32, 16000)])
    p = eva.parse(d)
    assert p["count"] == 2
    assert p["samples"][0] == {"index": 0, "offset": 0, "size": 16, "rate": 22050}
    assert p["samples"][1]["rate"] == 16000


def test_extract_decodes():
    d = _make_eva([(0, 16, 22050)])
    vbf = b"\x00" * 16            # one silent PS-ADPCM frame -> 28 samples
    wav = eva.extract(d, vbf, 0)
    assert wav[:4] == b"RIFF"
    w = wave.open(io.BytesIO(wav))
    assert w.getframerate() == 22050 and w.getnframes() == 28


def test_reject_non_eva():
    with pytest.raises(ValueError):
        eva.parse(b"\xff" * 64)


def test_real_eva_pair():
    from tests import gamedata
    e = gamedata.need("Data/Sounds/Vehicles/Pursuit.eva")
    v = gamedata.need("Data/Sounds/Vehicles/Pursuit.vbf")
    ed, vd = open(e, "rb").read(), open(v, "rb").read()
    p = eva.parse(ed)
    assert p["count"] >= 1
    s = p["samples"][-1]
    assert s["offset"] + s["size"] <= len(vd)          # offsets within the .vbf
    wav = eva.extract(ed, vd, 0)
    assert wav[:4] == b"RIFF" and len(wav) > 44
