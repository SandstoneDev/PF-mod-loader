import glob
import os
import struct
import pytest
from pflib import model

from tests import gamedata


def _find(name):
    fs = gamedata.glob("Data/Vehicles/**/" + name, recursive=True)
    if not fs:
        pytest.skip(gamedata.REASON if gamedata.root() is None else "no " + name)
    return open(fs[0], "rb").read()


def _bbox(ms):
    pts = [v for m in ms for v in m["verts"]]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]; zs = [p[2] for p in pts]
    return min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)


def test_va_decode_posed_vehicle():
    # decode_va now poses .psppve parts by their scene-graph node WORLD matrix and
    # keeps only the primary LOD (RE-verified: CivSUV node8 wheel -> (-0.78,0.41,1.69)).
    # Parts spread into real vehicle extents instead of overlapping at the origin.
    for nm, minv in (("ArmyTransport.psppve", 1500), ("ArmyJeep.psppve", 1500)):
        d = _find(nm)
        ms = model.decode_va(d)
        assert sum(len(m["verts"]) for m in ms) >= minv
        b = _bbox(ms)
        # posed: spans beyond the unit cube (length/wheels), not crammed at origin
        assert max(abs(c) for c in b) > 1.3
        # each submesh stays locally coherent (one part = small local spread, no scramble)
        spreads = [max(v[0] for v in m["verts"]) - min(v[0] for v in m["verts"]) for m in ms]
        assert sorted(spreads)[len(spreads) // 2] < 1.2
        # parts occupy distinct positions along the vehicle (posing actually applied)
        cz = [sum(v[2] for v in m["verts"]) / len(m["verts"]) for m in ms]
        assert max(cz) - min(cz) > 1.5


def test_va_decode_recovers_more_than_prelist():
    d = _find("CarTrailer_Hi.pspp3d")
    old = sum(len(m["verts"]) for m in model.decode(d))
    ms = model.decode_va(d)
    assert sum(len(m["verts"]) for m in ms) > old      # 530 vs 206


def test_textured_maps_embedded_textures():
    d = _find("ArmyJeep.psppve")
    tx = model.textured(d)
    assert tx and sum(1 for m in tx if m["tex"]) > 0    # >=1 submesh textured
    # each textured mesh has UVs + a PNG data URL
    for m in tx:
        if m["tex"]:
            assert m["tex"].startswith("data:image/png") and len(m["uvs"]) > 0


def test_pob_textured():
    pobs = gamedata.glob("Data/Objects/*.pob")
    if not pobs:
        pytest.skip(gamedata.REASON if gamedata.root() is None else "no .pob")
    d = open(pobs[0], "rb").read()
    base = struct.unpack_from("<I", d, 0x54)[0]
    tx = model.textured(d, base, 0)
    assert tx and any(m["tex"] for m in tx)
