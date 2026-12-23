import glob
import math
import pytest
from pflib import stf, msp
from tests import gamedata


def test_is_msp_reject():
    assert not msp.is_msp(b"\x00" * 64)


def test_real_msp_entities():
    stfs = gamedata.glob("Data/missionspp/*/Mission.stf")
    if not stfs:
        pytest.skip(gamedata.REASON if gamedata.root() is None else "no Mission.stf available")
    data = open(stfs[0], "rb").read()
    mspn = [f["name"] for f in stf.list_files(data) if f["name"].lower().endswith(".msp")]
    if not mspn:
        pytest.skip("no .MSP in stf")
    md = stf.extract(data, mspn[0])
    assert msp.is_msp(md)
    ents = msp.list_entities(md)
    veh = [e for e in ents if e["kind"] == "vehicle"]
    assert len(veh) > 0
    # every placed entity has a finite world position (same space as land.pspchunk)
    assert all(math.isfinite(c) for e in ents for c in e["position"])
    assert all(0 <= e["type_id"] < 64 for e in veh)
    # effects (tag 52) + triggers (tag 84) also surface as placeable gizmos
    kinds = {e["kind"] for e in ents}
    assert "character" in kinds
    fx = [e for e in ents if e["kind"] == "effect"]
    if fx:
        assert all(math.isfinite(c) for e in fx for c in e["position"]) and "name" in fx[0]
    trg = [e for e in ents if e["kind"] == "trigger"]
    if trg:
        assert all(e["position"] and math.isfinite(e["position"][0]) for e in trg)


def test_write_positions_inplace():
    stfs = gamedata.glob("Data/missionspp/*/Mission.stf")
    if not stfs:
        pytest.skip(gamedata.REASON if gamedata.root() is None else "no Mission.stf available")
    data = open(stfs[0], "rb").read()
    mspn = [f["name"] for f in stf.list_files(data) if f["name"].lower().endswith(".msp")][0]
    md = stf.extract(data, mspn)
    out = msp.write_positions(md, [{"kind": "vehicle", "index": 0, "position": [1.0, 2.0, 3.0], "heading": 90.0}])
    assert len(out) == len(md)                       # in-place, length preserved
    v0 = [e for e in msp.list_entities(out) if e["kind"] == "vehicle"][0]
    assert v0["position"] == [1.0, 2.0, 3.0]
    assert abs(v0["heading"] - 90.0) < 0.5
