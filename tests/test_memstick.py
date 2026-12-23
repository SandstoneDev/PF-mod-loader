"""Runtime settings and bundled mods on a memory stick (pflib.memstick). Synthetic folders only."""
import re

import pytest

from pflib import memstick as ms

MODS = ms.MODS_DIR
FORBIDDEN_WORDS = ["extreme justice", "pfej"]       # names that must not be in the bundled mods
FORBIDDEN = re.compile("|".join(FORBIDDEN_WORDS), re.I)


def _stick(tmp_path):
    (tmp_path / "PSP").mkdir()
    return tmp_path


def test_fps_exact_bytes_and_backup(tmp_path):
    root = _stick(tmp_path)
    assert ms.read_state(root)["fps"] == "30" and ms.read_state(root)["fps_file"] == "missing"
    assert ms.apply(root, {"fps": "60"})["ok"]
    f = root / ms.PROBE_DIR / "fps.ini"
    assert f.read_bytes() == b"SGP_FPS 1\nfps=60\n"
    assert ms.apply(root, {"fps": "unlimited"})["ok"]
    assert f.read_bytes() == b"SGP_FPS 1\nfps=unlimited\n"
    assert (root / ms.PROBE_DIR / "fps.bak").read_bytes() == b"SGP_FPS 1\nfps=60\n"
    assert not (root / ms.PROBE_DIR / "fps.tmp").exists()
    assert ms.read_state(root)["fps"] == "unlimited"
    with pytest.raises(ms.StickError):
        ms.apply(root, {"fps": "45"})
    # CRLF is not what the runtime parser accepts for fps.ini
    assert ms.parse_fps(b"SGP_FPS 1\r\nfps=60\r\n") is None


def test_settings_keep_other_packages_and_order(tmp_path):
    root = _stick(tmp_path)
    s = root / MODS / "settings.ini"
    s.parent.mkdir(parents=True)
    s.write_bytes(b"PFMODSET 1\r\nmaps=1\r\ngraphics=0\r\n")
    res = ms.apply(root, {"mods": {"graphics": {"enabled": True, "values": {"draw-dist": 640}},
                                   "vehicle-exit": {"enabled": False}}})
    assert res["ok"] and not res["conflicts"]
    assert s.read_bytes() == b"PFMODSET 1\nmaps=1\ngraphics=1\nvehicle-exit=0\n"
    assert (root / MODS / "settings.bak").read_bytes() == b"PFMODSET 1\r\nmaps=1\r\ngraphics=0\r\n"
    feat = (root / MODS / "features" / "graphics.ini").read_bytes()
    assert feat == b"PFFEATURESET 1\nfeature=graphics\nschema=1\nvalue.draw-dist=640\nvalue.fog-mode=0\nvalue.curve-quality=0\n"
    assert (root / MODS / "graphics" / "mod.ini").exists()
    assert not (root / MODS / "vehicle-exit").exists()          # off: package not written
    st = ms.read_state(root)
    assert st["mods"]["graphics"] == {"package": "same", "enabled": True,
                                      "values": {"draw-dist": 640, "fog-mode": 0, "curve-quality": 0},
                                      "values_source": "file"}
    assert st["other_packages"] == ["maps"]
    # nothing changes: nothing written
    assert ms.apply(root, {"mods": {"graphics": {"enabled": True, "values": {"draw-dist": 640}}}})["written"] == []


def test_feature_values_checked_against_the_schema(tmp_path):
    root = _stick(tmp_path)
    with pytest.raises(ms.StickError):
        ms.apply(root, {"mods": {"game-limits": {"enabled": True, "values": {"jump-zone-pct": 4001}}}})
    assert not (root / MODS).exists()
    good = ms.feature_bytes("game-limits", {"jump-any-vehicle": 1, "range-pct": 250})
    assert ms.parse_feature("game-limits", good)["range-pct"] == 250
    assert ms.parse_feature("game-limits", good.replace(b"\n", b"\r\n")) is not None
    assert ms.parse_feature("game-limits", good + b"# note\n") is None          # strict: no comments
    assert ms.parse_feature("game-limits", good.replace(b"schema=4", b"schema=3")) is None
    assert ms.parse_feature("game-limits", good.replace(b"value.range-pct=250\n", b"")) is None
    assert ms.parse_feature("game-limits", good[:-1]) is None                    # last line end needed


def test_skip_intro_files_as_the_runtime_expects(tmp_path):
    root = _stick(tmp_path)
    assert ms.apply(root, {"mods": {"quick-start": {"enabled": True, "values": {"skip-intro": 1}}}})["ok"]
    assert (root / MODS / "features" / "quick-start.ini").read_bytes() == (
        b"PFFEATURESET 1\nfeature=quick-start\nschema=1\nvalue.skip-intro=1\n")
    assert (root / MODS / "settings.ini").read_bytes() == b"PFMODSET 1\nquick-start=1\n"
    assert (root / MODS / "quick-start" / "mod.ini").read_bytes().startswith(b"PFMOD 2\nid=quick-start\n")


def test_conflicts_need_force_and_keep_the_old_files(tmp_path):
    root = _stick(tmp_path)
    m = root / MODS
    (m / "game-limits").mkdir(parents=True)
    (m / "game-limits" / "mod.ini").write_bytes(b"PFMOD 2\nid=game-limits\n# the user's own\n")
    (m / "settings.ini").write_bytes(b"not a settings file\n")
    (m / "features").mkdir()
    (m / "features" / "game-limits.ini").write_bytes(b"garbage\n")
    want = {"mods": {"game-limits": {"enabled": True}}}
    res = ms.apply(root, want)
    assert not res["ok"] and res["written"] == [] and len(res["conflicts"]) == 3
    assert (m / "settings.ini").read_bytes() == b"not a settings file\n"
    res = ms.apply(root, want, force=True)
    assert res["ok"]
    assert (m / "game-limits" / "mod.ini.old").read_bytes().endswith(b"the user's own\n")
    assert (m / "settings.old").read_bytes() == b"not a settings file\n"
    assert (m / "features" / "game-limits.old").read_bytes() == b"garbage\n"
    assert ms.read_state(root)["mods"]["game-limits"]["package"] == "same"


def test_backup_values_are_read_when_the_file_is_damaged(tmp_path):
    root = _stick(tmp_path)
    f = root / MODS / "features"
    f.mkdir(parents=True)
    (f / "graphics.bak").write_bytes(ms.feature_bytes("graphics", {"fog-mode": 2}))
    (f / "graphics.ini").write_bytes(b"PFFEATURESET 1\n")
    st = ms.read_state(root)["mods"]["graphics"]
    assert st["values"]["fog-mode"] == 2 and st["values_source"] == "backup"


def test_bundled_packages_are_valid_and_neutral():
    for mod_id, spec in ms.BUILTIN.items():
        files = dict(ms.package_files(mod_id))
        man = files["mod.ini"]
        lines = ms._ascii_text(man, 1024)
        assert lines and lines[0] == "PFMOD 2", mod_id
        kv = dict(ln.split("=", 1) for ln in lines[1:] if ln)
        assert kv["id"] == mod_id and kv["feature"] == mod_id and kv["disc"] == ms.GAME
        assert int(kv["settings-schema"]) == spec["schema"]
        if "icon" in kv:
            assert kv["icon"] in files
        for rel, data in files.items():
            assert not FORBIDDEN.search(rel)
            if rel.endswith(".ini"):
                assert not FORBIDDEN.search(data.decode("utf-8")), (mod_id, rel)
        for f in spec["fields"]:
            assert f["min"] <= f["default"] <= f["max"]
    assert not any(FORBIDDEN.search(m) for m in ms.BUILTIN)


def test_root_must_exist(tmp_path):
    with pytest.raises(ms.StickError):
        ms.read_state(tmp_path / "nope")


def test_web_memstick_endpoints(tmp_path):
    from fastapi.testclient import TestClient
    from web.server import app
    c = TestClient(app)
    cat = c.get("/memstick/catalog").json()
    assert set(cat["mods"]) == set(ms.BUILTIN) and cat["fps_modes"] == ["30", "60", "unlimited"]
    root = _stick(tmp_path)
    assert c.get("/memstick/state", params={"root": str(tmp_path / "nope")}).status_code == 400
    want = {"root": str(root), "fps": "60",
            "mods": {"vehicle-exit": {"enabled": True}, "quick-start": {"enabled": True, "values": {"skip-intro": 1}}}}
    j = c.post("/memstick/apply", json=want).json()
    assert j["ok"] and len(j["written"]) >= 5
    st = c.get("/memstick/state", params={"root": str(root)}).json()
    assert st["fps"] == "60" and st["mods"]["vehicle-exit"]["package"] == "same"
    assert st["mods"]["quick-start"]["values"] == {"skip-intro": 1}
    bad = dict(want, mods={"graphics": {"enabled": True, "values": {"draw-dist": 99}}})
    assert c.post("/memstick/apply", json=bad).status_code == 400


def test_remove_takes_off_only_our_package_files(tmp_path):
    root = _stick(tmp_path)
    m = root / MODS
    (m / "settings.ini").parent.mkdir(parents=True)
    (m / "settings.ini").write_bytes(b"PFMODSET 1\nmaps=1\n")
    assert ms.apply(root, {"mods": {"graphics": {"enabled": True}, "vehicle-exit": {"enabled": True}}})["ok"]
    (m / "vehicle-exit" / "lang" / "ru.ini").write_bytes(b"PFLANG 1\n# mine\n")        # a file the user changed
    (m / "vehicle-exit" / "notes.txt").write_bytes(b"user file")                      # not part of the package
    res = ms.apply(root, {"remove": ["graphics", "vehicle-exit"]})
    assert res["ok"] and not (m / "graphics").exists()
    assert sorted(p.name for p in (m / "vehicle-exit").rglob("*") if p.is_file()) == ["notes.txt", "ru.ini"]
    assert len(res["kept"]) == 1 and res["kept"][0].endswith("ru.ini")
    assert (m / "settings.ini").read_bytes() == b"PFMODSET 1\nmaps=1\n"
    assert (m / "features" / "graphics.ini").exists()                                  # settings stay
    with pytest.raises(ms.StickError):
        ms.apply(root, {"mods": {"graphics": {"enabled": True}}, "remove": ["graphics"]})
    with pytest.raises(ms.StickError):
        ms.apply(root, {"remove": ["not-a-bundled-mod"]})
