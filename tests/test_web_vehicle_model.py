"""/model?variants=1 for a synthetic vehicle: damage states and the crushed morph."""
import time

from fastapi.testclient import TestClient

from tests.fixtures import make_game_iso
from tests.test_vehicle_nodes import _build_states
from web.server import app, STATE, PROGRESS


def _wait_open(timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not PROGRESS["busy"]:
            return
        time.sleep(0.05)


def test_model_variants_endpoint(tmp_path):
    src = tmp_path / "g.iso"
    make_game_iso(src, {"Data\Vehicles\V.psppve": _build_states()})
    c = TestClient(app)
    PROGRESS.update(pct=0, msg="idle", busy=False, error=None)
    STATE["project"] = None
    assert c.post("/open", json={"image": str(src), "projdir": str(tmp_path / "p")}).status_code == 200
    _wait_open()
    rel = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Vehicles/V.psppve"
    plain = c.get("/model", params={"rel": rel}).json()["meshes"]
    assert len(plain) == 1 and "state" not in plain[0] and plain[0]["color"] == [10, 20, 30, 128]
    full = c.get("/model", params={"rel": rel, "variants": 1}).json()["meshes"]
    assert sorted((m["state"], m["default"], m["part"]) for m in full) == [(0, True, 0xA4), (1, False, 0xA4), (2, False, 0xA4)]
    assert all("verts_dmg" not in m for m in full)                     # part 0xA4 has no morph flag
    broken = c.get("/model", params={"rel": rel, "damage": 1.0}).json()["meshes"]
    assert len(broken) == 1 and broken[0]["verts"][0] != plain[0]["verts"][0]       # group 2 drawn
