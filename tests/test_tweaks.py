from pflib import tweaks, script
from pflib.project import Project
from tests.fixtures import make_game_iso


def _gamedata_blob():
    root = script.Node("Main")
    gd = script.Node("GameData"); root.children.append(gd)
    gd.values["Generate_Traffic"] = "true"
    gd.values["Game_Mode"] = "0"
    return script.write(root)


def test_set_gamedata_value(tmp_path):
    src = tmp_path / "game.iso"
    make_game_iso(src, {"Data\\GameData.inp": _gamedata_blob()})
    proj = Project.open(str(src), str(tmp_path / "p"))
    tweaks.set_value(proj, "Generate_Traffic", "false")
    rel = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/GameData.inp"
    blob = (proj.working / rel).read_bytes()
    root = script.parse(blob)
    assert script.find(root, "GameData").values["Generate_Traffic"] == "false"


def test_list_presets():
    names = tweaks.list_presets()
    assert "no_traffic" in names
