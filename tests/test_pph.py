import glob
import math
import os
import pytest
from pflib import stf, pph

from tests import gamedata

BOX = "Data/Objects/StandardBox.pph"
CHAR = "Data/Characters/FullCharacter.pph"
MISSIONS = "Data/missionspp/*/Mission.stf"


def _finite_sane(c):
    return math.isfinite(c) and abs(c) < 1e5


def test_is_pph_reject():
    # sniff must reject obvious non-.pph without throwing
    assert not pph.is_pph(b"\x00" * 64)
    assert not pph.is_pph(b"")
    assert not pph.is_pph(b"FuTS" + b"\x00" * 60)


def test_fullcharacter_is_not_v1():
    # FullCharacter.pph uses the other (pob-style) layout -> rejected, no crash
    d = gamedata.need(CHAR).read_bytes()
    assert pph.is_pph(d) is False
    with pytest.raises(ValueError):
        pph.parse(d)
    # tolerant API still returns empty rather than throwing
    assert pph.lines(d) == []
    assert pph.meshes(d) == []


def test_standardbox():
    d = gamedata.need(BOX).read_bytes()
    assert pph.is_pph(d)
    p = pph.parse(d)
    assert p["count"] == 1
    b = p["bodies"][0]
    assert b["leaf_type"] == pph.LEAF_BOX
    assert b["type"] == "box"
    assert "half_extents" in b and len(b["half_extents"]) == 3
    # a box draws exactly its 12 cube edges
    ln = pph.lines(d)
    assert len(ln) == 12
    assert all(_finite_sane(c) for s in ln for pt in s for c in pt)
    # every segment is a pair of 3D points
    assert all(len(s) == 2 and len(s[0]) == 3 and len(s[1]) == 3 for s in ln)


def _load_walls():
    """Extract a *_walls.pph from City04 if present, else any Mission.stf."""
    stfs = gamedata.glob(MISSIONS)
    if not stfs:
        return None
    stfs.sort(key=lambda p: ("city04" not in p.lower(), p))  # prefer City04
    for sp in stfs:
        data = open(sp, "rb").read()
        try:
            files = stf.list_files(data)
        except Exception:
            continue
        for f in files:
            if f["name"].lower().endswith("walls.pph"):
                d = stf.extract(data, f["name"])
                if pph.is_pph(d):
                    return d
    return None


def test_real_walls():
    wd = _load_walls()
    if wd is None:
        pytest.skip("no walls.pph available")
    assert pph.is_pph(wd)
    p = pph.parse(wd)
    assert p["count"] > 0
    # at least one wall body
    assert any(b["leaf_type"] == pph.LEAF_WALL for b in p["bodies"])

    ln = pph.lines(wd)
    assert len(ln) > 0
    coords = [c for s in ln for pt in s for c in pt]
    assert coords and all(_finite_sane(c) for c in coords)

    # body world positions land in a sane world range (matches land.pspchunk space)
    for b in p["bodies"]:
        if b.get("position"):
            assert all(_finite_sane(c) for c in b["position"])

    # overall bbox is finite and non-degenerate
    inf = pph.info(wd)
    assert inf["bbox"] is not None
    assert all(_finite_sane(c) for c in inf["bbox"])
    mnx, mny, mnz, mxx, mxy, mxz = inf["bbox"]
    assert mxx > mnx and mxz > mnz


def test_info_histogram():
    wd = _load_walls()
    if wd is None:
        pytest.skip("no walls.pph available")
    inf = pph.info(wd)
    assert set(inf) == {"count", "by_type", "n_segments", "bbox"}
    assert isinstance(inf["by_type"], dict)
    assert sum(inf["by_type"].values()) > 0
    assert inf["n_segments"] > 0


def test_parse_lines_never_crash_on_all_real_pph():
    """Across every real .pph (loose + in mission STFs), the tolerant API must
    never throw and never emit a wild coordinate."""
    seen = 0
    paths = gamedata.glob("Data/**/*.pph", recursive=True)
    blobs = [open(p, "rb").read() for p in paths if os.path.isfile(p)]
    for sp in gamedata.glob(MISSIONS):
        try:
            data = open(sp, "rb").read()
            for f in stf.list_files(data):
                if f["name"].lower().endswith(".pph"):
                    blobs.append(stf.extract(data, f["name"]))
        except Exception:
            continue
    if not blobs:
        pytest.skip("no .pph available")
    for d in blobs:
        # is_pph never raises
        ok = pph.is_pph(d)
        # tolerant entry points never raise
        ln = pph.lines(d)
        ms = pph.meshes(d)
        assert all(math.isfinite(c) and abs(c) <= pph.MAX_COORD
                   for s in ln for pt in s for c in pt)
        assert all(math.isfinite(c) for m in ms for v in m["verts"] for c in v)
        if ok:
            seen += 1
            assert pph.parse(d)["count"] >= 0
    assert seen > 0  # at least some valid v1 hulls were exercised
