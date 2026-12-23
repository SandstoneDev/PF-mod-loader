import pytest
from pflib.project import Project
from tests.fixtures import make_iso, make_game_iso


def test_open_existing_reattaches(tmp_path):
    """After Project.open, open_existing on the same folder works without re-extracting."""
    src = tmp_path / "g.iso"
    make_game_iso(src, {"Data\\hello.txt": b"hi"})
    proj_dir = tmp_path / "proj"
    Project.open(str(src), str(proj_dir))
    p2 = Project.open_existing(str(proj_dir))
    assert any(f.endswith("hello.txt") for f in p2.list_files())


def test_open_existing_rejects_non_project(tmp_path):
    with pytest.raises(FileNotFoundError):
        Project.open_existing(str(tmp_path))


def test_build_repacks_edited_stf(tmp_path):
    """Editing an extracted .stf file then repacking writes it back into the .stf."""
    import gzip, struct
    from pflib import stf as _stf
    files = {"Data\\A.inp": b"orig", "B.dat": b"bbbb"}
    blobs = bytearray(); recs = []; base = 0x10
    for name, b in files.items():
        recs.append((name, base + len(blobs), len(b))); blobs += b
    cat = base + len(blobs)
    payload = bytearray(0x10); struct.pack_into("<4sIII", payload, 0, b"FuTS", cat, cat, len(files))
    payload += blobs
    for name, off, size in recs:
        rec = bytearray(276); nb = name.encode("latin1"); rec[:len(nb)] = nb
        struct.pack_into("<II", rec, 260, off, size); payload += rec
    stf_bytes = gzip.compress(bytes(payload), mtime=0)

    src = tmp_path / "g.iso"
    make_game_iso(src, {"Bundle.stf": stf_bytes})
    p = Project.open(str(src), str(tmp_path / "proj"))
    stf_rel = [f for f in p.list_files() if f.endswith("Bundle.stf")][0]
    stf_path = p.working / stf_rel
    mount = p.working / (stf_rel + "__unpacked")
    _stf.extract_all(stf_path.read_bytes(), str(mount))
    (mount / "Data" / "A.inp").write_bytes(b"MODDED!")
    p._repack_stfs()
    assert _stf.extract(stf_path.read_bytes(), "Data\\A.inp") == b"MODDED!"
    assert _stf.extract(stf_path.read_bytes(), "B.dat") == b"bbbb"

def test_open_progress(tmp_path):
    """Project.open progress callback fires with distinct msgs; final call is ('Done', 1.0)."""
    src = tmp_path / "g.iso"
    make_game_iso(src, {"Data\\file.txt": b"hello"})
    proj_dir = tmp_path / "proj"
    calls = []
    Project.open(str(src), str(proj_dir), progress=lambda m, f: calls.append((m, f)))
    assert calls, "progress was never called"
    # final call must be ("Done", 1.0)
    assert calls[-1] == ("Done", 1.0)
    # must have at least 2 distinct messages
    msgs = [c[0] for c in calls]
    assert len(set(msgs)) >= 2


def test_open_restore_build(tmp_path):
    src = tmp_path / "g.iso"
    make_iso(src, {"/PSP_GAME/USRDIR/ALL.PAK": b"ORIG", "/UMD_DATA.BIN": b"u"})
    proj_dir = tmp_path / "proj"
    p = Project.open(str(src), str(proj_dir))
    pak = p.working / "PSP_GAME/USRDIR/ALL.PAK"
    assert pak.read_bytes() == b"ORIG"
    pak.write_bytes(b"BROKEN")
    p.restore("PSP_GAME/USRDIR/ALL.PAK")
    assert pak.read_bytes() == b"ORIG"
    pak.write_bytes(b"BROKEN2")
    p.restore_all()
    assert pak.read_bytes() == b"ORIG"
    out = tmp_path / "out.iso"
    p.build(str(out))
    assert out.exists()
