import struct, math
from pflib.anim import parse, sample_channel
from tests.fixtures import make_anp_min

def test_parse_animated():
    data = make_anp_min(compressed=False)
    clips = parse(data)
    assert len(clips) == 1
    c = clips[0]
    assert c["channel_count"] == 1
    assert abs(c["duration"] - 10.0) < 1e-4
    kf = c["channels"][0]["keyframes"]
    assert len(kf) == 2
    assert abs(kf[0]["time"] - 0.0) < 1e-4
    assert abs(kf[1]["time"] - 10.0) < 1e-4
    assert [round(x, 3) for x in kf[1]["trans"]] == [1.0, 2.0, 3.0]

def test_parse_compressed():
    data = make_anp_min(compressed=True)
    clips = parse(data)
    kf = clips[0]["channels"][0]["keyframes"]
    assert len(kf) == 2
    assert [round(x, 2) for x in kf[1]["trans"]] == [1.0, 2.0, 0.5]

def test_sample_lerp_midpoint():
    data = make_anp_min(compressed=False)
    ch = parse(data)[0]["channels"][0]
    q, t = sample_channel(ch, 5.0)
    assert [round(x, 3) for x in t] == [0.5, 1.0, 1.5]
    assert abs(math.sqrt(sum(v*v for v in q)) - 1.0) < 1e-4

import pytest
from tests import gamedata

@gamedata.requires("Data/Characters/Male1_OnFoot.anp")
def test_real_male1_onfoot():
    data = gamedata.need("Data/Characters/Male1_OnFoot.anp").read_bytes()
    clips = parse(data)
    assert len(clips) == 126
    assert clips[0]["channel_count"] == 21
    for ch in clips[0]["channels"]:
        assert len(ch["keyframes"]) >= 1
        for kf in ch["keyframes"]:
            assert math.isfinite(kf["time"])

@gamedata.requires("Data/Vehicles/Animation/Salooncar.anp")
def test_real_salooncar():
    data = gamedata.need("Data/Vehicles/Animation/Salooncar.anp").read_bytes()
    clips = parse(data)
    assert len(clips) == 13
    assert all(c["channel_count"] == 1 for c in clips)
