from pftool import cli
from tests.fixtures import make_iso


def test_cli_open_ls_build(tmp_path, capsys):
    src = tmp_path / "g.iso"
    make_iso(src, {"/PSP_GAME/USRDIR/ALL.PAK": b"ORIG"})
    proj = tmp_path / "p"
    assert cli.main(["open", str(src), str(proj)]) == 0
    assert cli.main(["ls", str(proj)]) == 0
    out = capsys.readouterr().out
    assert "PSP_GAME/USRDIR/ALL.PAK" in out
    assert cli.main(["build", str(proj), str(tmp_path / "new.iso")]) == 0
    assert (tmp_path / "new.iso").exists()
