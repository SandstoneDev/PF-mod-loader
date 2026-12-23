import io
import pycdlib
import pycdlib.pycdlib as _pyc
from pflib import iso
from tests.fixtures import make_iso


def test_rebuild_preserves_nonconformant_names(tmp_path):
    """The PSP game ISO carries lowercase/long filenames (e.g. MusicPSP.pak) that
    pycdlib tolerates on open but rejects on add_fp. rebuild() must re-add a CHANGED
    such file without the 'A-Z, 0-9, and _' error (regression)."""
    src = tmp_path / "src.iso"
    cd = pycdlib.PyCdlib()
    cd.new(interchange_level=3)
    _o = _pyc._check_d1_characters
    _pyc._check_d1_characters = lambda *a, **k: None      # bypass to author a non-conformant name
    try:
        cd.add_fp(io.BytesIO(b"ORIGINAL"), 8, "/MusicPSP.pak;1")
        cd.write(str(src))
    finally:
        _pyc._check_d1_characters = _o
        cd.close()
    wd = tmp_path / "wd"
    wd.mkdir()
    (wd / "MusicPSP.pak").write_bytes(b"MODDED-LONGER")    # changed + different length
    out = tmp_path / "out.iso"
    iso.rebuild(str(src), str(wd), str(out))               # must not raise
    iso.extract(str(out), str(tmp_path / "v"))
    assert (tmp_path / "v" / "MusicPSP.pak").read_bytes() == b"MODDED-LONGER"
    # validator restored after rebuild
    assert _pyc._check_d1_characters is _o


def test_extract_and_rebuild(tmp_path):
    src = tmp_path / "game.iso"
    make_iso(src, {"/PSP_GAME/USRDIR/ALL.PAK": b"ORIGINAL", "/UMD_DATA.BIN": b"x"})
    out_dir = tmp_path / "extract"
    files = iso.extract(str(src), str(out_dir))
    assert (out_dir / "PSP_GAME/USRDIR/ALL.PAK").read_bytes() == b"ORIGINAL"
    (out_dir / "PSP_GAME/USRDIR/ALL.PAK").write_bytes(b"MODDED!!")
    new = tmp_path / "new.iso"
    iso.rebuild(str(src), str(out_dir), str(new))
    files2 = iso.extract(str(new), str(tmp_path / "verify"))
    assert (tmp_path / "verify/PSP_GAME/USRDIR/ALL.PAK").read_bytes() == b"MODDED!!"
