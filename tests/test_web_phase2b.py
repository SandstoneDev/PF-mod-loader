import time
from fastapi.testclient import TestClient
from tests.fixtures import make_game_iso, make_pspp3d_min
from pflib import script
from web.server import app, STATE, PROGRESS


def _wait_open(timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not PROGRESS["busy"]:
            return
        time.sleep(0.05)


def _gd():
    root = script.Node("Main"); gd = script.Node("GameData"); root.children.append(gd)
    gd.values["Generate_Traffic"] = "true"
    return script.write(root)

def test_tweaks_inp_model_endpoints(tmp_path):
    src = tmp_path / "g.iso"
    make_game_iso(src, {
        "Data\\GameData.inp": _gd(),
        "Data\\M.pspp3d": make_pspp3d_min([(100, 0, 0), (0, 100, 0), (0, 0, 100)]),
    })
    c = TestClient(app)
    PROGRESS.update(pct=0, msg="idle", busy=False, error=None)
    STATE["project"] = None
    assert c.post("/open", json={"image": str(src), "projdir": str(tmp_path / "p")}).status_code == 200
    _wait_open()
    tw = c.get("/tweaks").json()
    assert "no_traffic" in tw["presets"]
    assert tw["gamedata"]["Generate_Traffic"] == "true"
    assert c.post("/tweak", json={"key": "Generate_Traffic", "value": "false"}).status_code == 200
    assert c.get("/tweaks").json()["gamedata"]["Generate_Traffic"] == "false"
    gd_rel = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/GameData.inp"
    tree = c.get("/file", params={"rel": gd_rel}).json()["root"]
    tree["children"][0]["pairs"] = [["Generate_Traffic", "true"]]   # editor sends ordered pairs
    assert c.post("/inp/save", json={"rel": gd_rel, "root": tree}).status_code == 200
    again = c.get("/file", params={"rel": gd_rel}).json()["root"]
    assert again["children"][0]["values"]["Generate_Traffic"] == "true"
    m_rel = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/M.pspp3d"
    mj = c.get("/model", params={"rel": m_rel}).json()
    assert len(mj["meshes"]) == 1
    assert len(mj["meshes"][0]["verts"]) == 3
    r = c.post("/upload", params={"rel": gd_rel}, files={"file": ("x", b"RAWBYTES")})
    assert r.status_code == 200
    assert (STATE["project"].working / gd_rel).read_bytes() == b"RAWBYTES"
