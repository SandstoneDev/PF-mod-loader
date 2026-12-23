from fastapi.testclient import TestClient
from pflib import textdat
from pflib.project import Project
from web.server import app, STATE


def _mkproj(tmp):
    root = tmp / "proj"
    td = root / "working" / "Data" / "Text"
    td.mkdir(parents=True)
    (root / "project.json").write_text("{}")
    (td / "FEC_EN.dat").write_bytes(textdat.build(["FIRE", "BRAKE"]))
    (td / "FEC_FR.dat").write_bytes(textdat.build(["FEU", "FREIN"]))
    return Project.open_existing(str(root))


def test_uitext_endpoints(tmp_path):
    STATE["project"] = _mkproj(tmp_path)
    c = TestClient(app)

    g = c.get("/uitext/groups").json()
    assert g["groups"][0]["prefix"] == "FEC"
    assert g["groups"][0]["count"] == 2
    assert g["groups"][0]["langs"] == ["EN", "FR"]

    grid = c.get("/uitext/grid?prefix=FEC").json()
    assert grid["rows"] == [["FIRE", "FEU"], ["BRAKE", "FREIN"]]

    # save FR change (same count) -> persists
    r = c.post("/uitext/save", json={"prefix": "FEC", "lang": "FR",
                                     "strings": ["FEU", "FREIN2"]})
    assert r.status_code == 200 and r.json()["ok"]
    grid2 = c.get("/uitext/grid?prefix=FEC").json()
    assert grid2["rows"][1] == ["BRAKE", "FREIN2"]

    # count change rejected
    bad = c.post("/uitext/save", json={"prefix": "FEC", "lang": "FR",
                                       "strings": ["one"]})
    assert bad.status_code == 400

    # unknown prefix -> 404
    assert c.get("/uitext/grid?prefix=ZZ").status_code == 404


def test_uitext_no_project(tmp_path):
    STATE["project"] = None
    c = TestClient(app)
    assert c.get("/uitext/groups").status_code == 409
