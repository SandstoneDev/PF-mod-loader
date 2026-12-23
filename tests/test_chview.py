from pathlib import Path
import pytest
from pflib import chview
from tests.fixtures import make_skin_container, make_chpsp_header


def test_build_synthetic():
    blob, mb = make_skin_container(
        palette=[5, 2],
        verts=[((0, 0, 0), (128, 0)), ((1, 0, 0), (128, 0)),
               ((1, 1, 0), (64, 64)), ((0, 1, 0), (0, 128))])
    hdr = make_chpsp_header([0x30])               # wrap as CHPSP, model at 0x30
    data = bytearray(blob)
    data[0:len(hdr)] = hdr
    v = chview.build(bytes(data))
    assert len(v["submeshes"]) == 1
    s = v["submeshes"][0]
    assert len(s["verts"]) == 4 and len(s["uvs"]) == 4 and len(s["faces"]) == 2
    assert s["tex"] is None                       # synthetic has no valid texref (matref 0)


from tests import gamedata

@gamedata.requires("Data/Characters/Convicts_Lieutenant.chpsp")
def test_build_real_convicts():
    d = gamedata.need("Data/Characters/Convicts_Lieutenant.chpsp").read_bytes()
    v = chview.build(d)
    assert len(v["submeshes"]) >= 1
    textured = [s for s in v["submeshes"] if s["tex"]]
    assert textured                                # at least one submesh has a texture
    t = textured[0]
    assert t["tex"].startswith("data:image/png;base64,")
    assert len(t["verts"]) > 0 and len(t["uvs"]) == len(t["verts"])
    assert all(len(f) == 3 for f in t["faces"])
