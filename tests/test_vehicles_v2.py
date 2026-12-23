import glob
import os
import pytest
from pflib import vehicles


def test_resolve_adds_driver_and_camera():
    vs = vehicles.list_vehicles()
    if not vs:
        pytest.skip("no vehicle registry")
    r = vehicles.resolve(vs[0]["id"])
    # driver pose (playable) + camera config entry are surfaced
    assert "driver_anp" in r and r["driver_anp"].startswith("Data/Characters/Male1_")
    assert "camera_inp" in r and r["camera_inp"].endswith("CameraEditor.inp")
    assert "camera_entry" in r


def _surfaces_path():
    """PF_GAME_DIR/Data/Surfaces.inp only; no recursive search."""
    from tests import gamedata
    return str(gamedata.need("Data/Surfaces.inp"))


def test_surfaces_read_write_roundtrip():
    p = _surfaces_path()
    data = open(p, "rb").read()
    rows = vehicles.read_surfaces(data)
    assert rows and all("name" in r and "fields" in r for r in rows)
    assert any(r["name"] == "Tarmac" for r in rows)
    # edit a friction value, write back, re-read -> value present
    rows[0]["fields"][0][1] = 9.5
    out = vehicles.write_surfaces(data, rows)
    rows2 = vehicles.read_surfaces(out)
    assert float(rows2[0]["fields"][0][1]) == 9.5
    assert len(rows2) == len(rows)
