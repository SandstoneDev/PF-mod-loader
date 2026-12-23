from pftool import cli
from tests.fixtures import make_game_iso, make_pspptx
from PIL import Image


def test_cli_replace_and_tweak(tmp_path):
    src = tmp_path / "game.iso"
    from pflib import script
    root = script.Node("Main"); gd = script.Node("GameData"); root.children.append(gd)
    gd.values["Generate_Traffic"] = "true"
    make_game_iso(src, {"Data\\A.txt": b"ORIG", "Data\\GameData.inp": script.write(root)})
    proj = tmp_path / "p"
    assert cli.main(["open", str(src), str(proj)]) == 0
    newf = tmp_path / "new.txt"; newf.write_bytes(b"REPLACED")
    rel = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/A.txt"
    assert cli.main(["replace", str(proj), rel, str(newf)]) == 0
    from pflib.project import Project
    assert (Project(str(proj)).working / rel).read_bytes() == b"REPLACED"
    assert cli.main(["tweak", str(proj), "Generate_Traffic", "false"]) == 0
    gdrel = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/GameData.inp"
    assert script.find(script.parse((Project(str(proj)).working / gdrel).read_bytes()),
                       "GameData").values["Generate_Traffic"] == "false"


def test_cli_tex_encode(tmp_path):
    orig = tmp_path / "orig.pspptx"
    orig.write_bytes(make_pspptx(8, 8, 3, [(1, 2, 3, 255)] * 64))
    png = tmp_path / "new.png"; Image.new("RGBA", (8, 8), (9, 8, 7, 255)).save(png)
    out = tmp_path / "out.pspptx"
    assert cli.main(["tex-encode", str(png), str(orig), str(out)]) == 0
    from pflib import texture
    assert texture.decode_pspptx(out.read_bytes()).getpixel((0, 0)) == (9, 8, 7, 255)
