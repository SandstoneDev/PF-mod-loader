"""Tests for native file/folder pick dialogs and threaded /open with progress."""
import time
import web.server as _srv
from fastapi.testclient import TestClient
from tests.fixtures import make_game_iso
from web.server import app, STATE, PROGRESS


def test_pick_file(monkeypatch):
    monkeypatch.setattr(_srv, "_run_dialog", lambda k: "C:/x.iso" if k == "file" else "C:/out")
    c = TestClient(app)
    resp = c.get("/pick-file")
    assert resp.status_code == 200
    assert resp.json() == {"path": "C:/x.iso"}


def test_pick_folder(monkeypatch):
    monkeypatch.setattr(_srv, "_run_dialog", lambda k: "C:/x.iso" if k == "file" else "C:/out")
    c = TestClient(app)
    resp = c.get("/pick-folder")
    assert resp.status_code == 200
    assert resp.json() == {"path": "C:/out"}


def test_open_and_progress(tmp_path):
    """POST /open returns {started:True}; polling /progress eventually shows pct==100, no error."""
    src = tmp_path / "game.iso"
    make_game_iso(src, {"Data\\file.txt": b"hello"})
    proj_dir = tmp_path / "proj"

    # Reset PROGRESS state before test
    PROGRESS.update(pct=0, msg="idle", busy=False, error=None)
    STATE["project"] = None

    c = TestClient(app)
    resp = c.post("/open", json={"image": str(src), "projdir": str(proj_dir)})
    assert resp.status_code == 200
    assert resp.json() == {"started": True}

    # Poll /progress until not busy (up to ~10 s)
    deadline = time.time() + 10.0
    while time.time() < deadline:
        prog = c.get("/progress").json()
        if not prog["busy"]:
            break
        time.sleep(0.1)

    prog = c.get("/progress").json()
    assert prog["error"] is None, f"unexpected error: {prog['error']}"
    assert prog["pct"] == 100
    assert STATE["project"] is not None


def test_audio_vag_endpoint(tmp_path):
    """Open a project containing a .VAG; /audio decodes it to WAV for playback."""
    import struct
    hdr = bytearray(0x30); hdr[0:4] = b"VAGp"; struct.pack_into(">I", hdr, 0x10, 22050)
    vag = bytes(hdr) + b"\x00" * 16
    src = tmp_path / "game.iso"
    make_game_iso(src, {"Sounds\\Test.VAG": vag})
    PROGRESS.update(pct=0, msg="idle", busy=False, error=None)
    STATE["project"] = None
    c = TestClient(app)
    c.post("/open", json={"image": str(src), "projdir": str(tmp_path / "proj")})
    deadline = time.time() + 10.0
    while time.time() < deadline and c.get("/progress").json()["busy"]:
        time.sleep(0.1)
    rels = [f for f in c.get("/tree").json()["files"] if f.lower().endswith(".vag")]
    assert rels, "no .vag in unpacked tree"
    r = c.get("/audio", params={"rel": rels[0]})
    assert r.status_code == 200
    assert "wav" in r.headers["content-type"]
    assert r.content[:4] == b"RIFF"


def test_open_folder_reattaches(tmp_path):
    """POST /open-folder loads an already-unpacked project without re-extracting."""
    src = tmp_path / "game.iso"
    make_game_iso(src, {"Sounds\\x.txt": b"hi"})
    proj_dir = tmp_path / "proj"
    PROGRESS.update(pct=0, msg="idle", busy=False, error=None)
    STATE["project"] = None
    c = TestClient(app)
    # first unpack
    c.post("/open", json={"image": str(src), "projdir": str(proj_dir)})
    deadline = time.time() + 10.0
    while time.time() < deadline and c.get("/progress").json()["busy"]:
        time.sleep(0.1)
    STATE["project"] = None                      # detach
    r = c.post("/open-folder", json={"projdir": str(proj_dir)})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert STATE["project"] is not None
    assert c.get("/tree").json()["files"]        # tree populated, no re-extract


def test_open_folder_rejects_bad_dir(tmp_path):
    STATE["project"] = None
    c = TestClient(app)
    r = c.post("/open-folder", json={"projdir": str(tmp_path / "nope")})
    assert r.status_code == 400


def test_pspprt_endpoints(tmp_path):
    """GET /pspprt parses an effect; POST /pspprt/save edits it in place."""
    import struct
    size = 0x60 + 0xA0 + 8
    buf = bytearray(size)
    struct.pack_into("<I", buf, 0x50, size - 8)          # sniff invariant
    struct.pack_into("<I", buf, size - 4, 1)             # 1 emitter
    buf[0x60 + 0x3C: 0x60 + 0x40] = bytes([1, 2, 3, 4])  # colorStart
    src = tmp_path / "game.iso"
    make_game_iso(src, {"Effects\\e.pspppprt": bytes(buf)})
    PROGRESS.update(pct=0, msg="idle", busy=False, error=None)
    STATE["project"] = None
    c = TestClient(app)
    c.post("/open", json={"image": str(src), "projdir": str(tmp_path / "proj")})
    deadline = time.time() + 10.0
    while time.time() < deadline and c.get("/progress").json()["busy"]:
        time.sleep(0.1)
    rel = [f for f in c.get("/tree").json()["files"] if f.endswith(".pspppprt")][0]
    j = c.get("/pspprt", params={"rel": rel}).json()
    assert j["editable"] is True and j["emitters"][0]["colorStart"] == [1, 2, 3, 4]
    r = c.post("/pspprt/save", json={"rel": rel, "emitters": [{"colorStart": [9, 9, 9, 9]}]})
    assert r.status_code == 200 and r.json()["ok"] is True
    j2 = c.get("/pspprt", params={"rel": rel}).json()
    assert j2["emitters"][0]["colorStart"] == [9, 9, 9, 9]


def test_dat_endpoints(tmp_path):
    """GET /dat parses VehicleStats; POST /dat/save edits a record in place."""
    import struct
    blob = bytearray(58 * 16)
    struct.pack_into("<4f", blob, 0, 0.8, 0.9, 0.6, 0.5)
    src = tmp_path / "game.iso"
    make_game_iso(src, {"Frontend\\VehicleStats.dat": bytes(blob)})
    PROGRESS.update(pct=0, msg="idle", busy=False, error=None)
    STATE["project"] = None
    c = TestClient(app)
    c.post("/open", json={"image": str(src), "projdir": str(tmp_path / "proj")})
    deadline = time.time() + 10.0
    while time.time() < deadline and c.get("/progress").json()["busy"]:
        time.sleep(0.1)
    rel = [f for f in c.get("/tree").json()["files"] if f.endswith("VehicleStats.dat")][0]
    j = c.get("/dat", params={"rel": rel}).json()
    assert j["kind"] == "records" and len(j["rows"]) == 58
    assert j["rows"][0] == [0.8, 0.9, 0.6, 0.5]
    rows = j["rows"]; rows[0] = [1.0, 1.0, 1.0, 1.0]
    r = c.post("/dat/save", json={"rel": rel, "rows": rows})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert c.get("/dat", params={"rel": rel}).json()["rows"][0] == [1.0, 1.0, 1.0, 1.0]


def test_clean_strips_nonfinite():
    """_clean replaces NaN/Inf with 0.0 (cooked meshes can decode to NaN UVs -> 500)."""
    import math
    from web.server import _clean
    out = _clean({"meshes": [{"uvs": [[float("nan"), 1.0], [float("inf"), 0.5]]}]})
    vals = out["meshes"][0]["uvs"]
    assert vals == [[0.0, 1.0], [0.0, 0.5]]
    assert all(math.isfinite(v) for uv in vals for v in uv)


def test_stf_list_and_mount(tmp_path):
    """/stf/list lists embedded files; /stf/mount extracts them into the tree."""
    import gzip, struct
    # minimal gzip(FuTS) with two files
    files = {"Data\\A.inp": b"\x01###x", "B.dat": b"bbbb"}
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

    src = tmp_path / "game.iso"
    make_game_iso(src, {"Bundle.stf": stf_bytes})
    PROGRESS.update(pct=0, msg="idle", busy=False, error=None)
    STATE["project"] = None
    c = TestClient(app)
    c.post("/open", json={"image": str(src), "projdir": str(tmp_path / "proj")})
    deadline = time.time() + 10.0
    while time.time() < deadline and c.get("/progress").json()["busy"]:
        time.sleep(0.1)
    rel = [f for f in c.get("/tree").json()["files"] if f.endswith("Bundle.stf")][0]
    lst = c.get("/stf/list", params={"rel": rel}).json()
    assert len(lst["files"]) == 2
    m = c.post("/stf/mount", json={"rel": rel})
    assert m.status_code == 200 and m.json()["count"] == 2
    mounted = [f for f in c.get("/tree").json()["files"] if "Bundle.stf__unpacked" in f]
    assert any(f.endswith("A.inp") for f in mounted)


def test_js_served_as_module_mime():
    """Static .js must be served with a JS MIME or browsers refuse <script type=module>.
    Windows' registry often maps .js->text/plain; server.py registers it explicitly."""
    c = TestClient(app)
    resp = c.get("/app.js")
    assert resp.status_code == 200
    ct = resp.headers["content-type"].split(";")[0].strip()
    assert ct in ("text/javascript", "application/javascript"), ct
