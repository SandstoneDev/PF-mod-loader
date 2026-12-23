import time
from fastapi.testclient import TestClient
from tests.fixtures import make_iso
from web.server import app, STATE, PROGRESS


def _wait_open(c, timeout=10.0):
    """Poll /progress until not busy (open completed in background thread)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not PROGRESS["busy"]:
            return
        time.sleep(0.05)


def test_web_open_tree_restore(tmp_path):
    src = tmp_path / "g.iso"
    make_iso(src, {"/PSP_GAME/USRDIR/ALL.PAK": b"ORIG"})
    c = TestClient(app)
    PROGRESS.update(pct=0, msg="idle", busy=False, error=None)
    STATE["project"] = None
    assert c.post("/open", json={"image": str(src), "projdir": str(tmp_path / "p")}).status_code == 200
    _wait_open(c)
    tree = c.get("/tree").json()
    assert "PSP_GAME/USRDIR/ALL.PAK" in tree["files"]
    # /open is lazy: the file is extracted on first use (wpath), then edited
    STATE["project"].wpath("PSP_GAME/USRDIR/ALL.PAK").write_bytes(b"BAD")
    assert c.post("/restore", json={"rel": "PSP_GAME/USRDIR/ALL.PAK"}).status_code == 200
    assert (STATE["project"].working / "PSP_GAME/USRDIR/ALL.PAK").read_bytes() == b"ORIG"
