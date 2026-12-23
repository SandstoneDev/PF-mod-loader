import json
from pfmcp import core
from pflib import script
from tests.fixtures import make_game_iso, make_pspp3d_min

def _gd():
    root = script.Node("Main"); gd = script.Node("GameData"); root.children.append(gd)
    gd.values["Generate_Traffic"] = "true"
    return script.write(root)

def test_core_open_list_read_tweak_build(tmp_path):
    src = tmp_path / "g.iso"
    make_game_iso(src, {
        "Data\\GameData.inp": _gd(),
        "Data\\M.pspp3d": make_pspp3d_min([(100, 0, 0), (0, 100, 0), (0, 0, 100)]),
    })
    core.STATE["project"] = None
    r = core.pf_open(str(src), str(tmp_path / "p"))
    assert r["ok"] is True
    files = core.pf_list()
    gd_rel = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/GameData.inp"
    assert gd_rel in files
    rt = core.pf_read_text(gd_rel)
    assert rt["type"] == "inp"
    assert rt["root"]["children"][0]["values"]["Generate_Traffic"] == "true"
    mj = core.pf_decode_model("PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/M.pspp3d")
    assert len(mj["meshes"]) == 1 and len(mj["meshes"][0]["verts"]) == 3
    core.pf_tweak("Generate_Traffic", "false")
    assert core.pf_read_text(gd_rel)["root"]["children"][0]["values"]["Generate_Traffic"] == "false"
    assert "no_traffic" in core.pf_list_presets()
    nf = tmp_path / "n.bin"; nf.write_bytes(b"NEWDATA")
    core.pf_replace(gd_rel, str(nf))
    assert core.pf_read_text(gd_rel)["text"] is not None
    out = tmp_path / "out.iso"
    core.pf_build(str(out))
    assert out.exists()

def test_core_requires_open():
    core.STATE["project"] = None
    try:
        core.pf_list()
        assert False, "should raise"
    except RuntimeError:
        pass
