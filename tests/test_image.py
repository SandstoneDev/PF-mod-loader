from pflib import image, cso
from tests.fixtures import make_iso

def test_open_iso_and_cso(tmp_path):
    iso = tmp_path / "g.iso"
    make_iso(iso, {"/PSP_GAME/USRDIR/ALL.PAK": b"DATA"})
    # ISO path
    img = image.open_image(str(iso))
    assert img.kind == "iso"
    d = tmp_path / "ex"; img.extract(str(d))
    assert (d / "PSP_GAME/USRDIR/ALL.PAK").read_bytes() == b"DATA"
    # CSO path
    cpath = tmp_path / "g.cso"; cso.iso_to_cso(str(iso), str(cpath))
    img2 = image.open_image(str(cpath))
    assert img2.kind == "cso"
    d2 = tmp_path / "ex2"; img2.extract(str(d2))
    assert (d2 / "PSP_GAME/USRDIR/ALL.PAK").read_bytes() == b"DATA"
