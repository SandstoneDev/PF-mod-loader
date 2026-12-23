from pflib.project import Project
from pflib import pak
from tests.fixtures import make_game_iso

def test_pak_mount_edit_build(tmp_path):
    src = tmp_path / "game.iso"
    make_game_iso(src, {"Data\\Cars\\civ.txt": b"ORIG", "Data\\B.bin": b"\x01\x02"})
    proj = Project.open(str(src), str(tmp_path / "p"))
    mounted = proj.working / "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Cars/civ.txt"
    assert mounted.read_bytes() == b"ORIG"
    files = proj.list_files()
    assert any(f.endswith("ALL.PAK__unpacked/Data/Cars/civ.txt") for f in files)
    assert not any(f.endswith("USRDIR/ALL.PAK") for f in files)
    proj.replace_file("PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Cars/civ.txt", b"MODDED_CAR")
    out = tmp_path / "out.iso"
    proj.build(str(out))
    proj2 = Project.open(str(out), str(tmp_path / "p2"))
    assert (proj2.working / "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Cars/civ.txt").read_bytes() == b"MODDED_CAR"
    assert (proj2.working / "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/B.bin").read_bytes() == b"\x01\x02"

def test_restore_pak_file(tmp_path):
    src = tmp_path / "game.iso"
    make_game_iso(src, {"Data\\A.txt": b"ORIG"})
    proj = Project.open(str(src), str(tmp_path / "p"))
    rel = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/A.txt"
    proj.replace_file(rel, b"BAD")
    proj.restore(rel)
    assert (proj.working / rel).read_bytes() == b"ORIG"
