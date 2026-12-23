"""Runtime loader as a plugin on a memory stick (pflib.loader_install via pflib.memstick). Synthetic kit and folders."""
import hashlib
import json
import re

import pytest

from pflib import loader_install as li
from pflib import memstick as ms

FORBIDDEN_WORDS = ["extreme justice", "pfej"]       # names that must not be in the bundled mods
FORBIDDEN = re.compile("|".join(FORBIDDEN_WORDS), re.I)


def _kit(tmp_path, pfk=True):
    d = tmp_path / "kit"
    d.mkdir()
    blobs = {"pfmods": b"\x7fELF" + b"M" * 60, "sdbg": b"\x7fELF" + b"S" * 28, "pfbase": b"\x7fELF" + b"B" * 12,
             "bootstrap": b"\0" * 16}
    names = {"pfmods": "PFMODS.PRX", "sdbg": "SDBG.PRX", "pfbase": "PFBASE.PRX", "bootstrap": "bootstrap.bin"}
    files = []
    for role, data in blobs.items():
        (d / names[role]).write_bytes(data)
        files.append({"role": role, "path": names[role], "bytes": len(data),
                      "sha256": hashlib.sha256(data).hexdigest()})
    meta = {"format": "pf-patch-kit 1", "disc_id": "UCUS98640", "build": 66, "files": files}
    if pfk:
        data = b"\x7fELF" + b"K" * 20
        (d / "PFK.PRX").write_bytes(data)
        meta["extra_files"] = [{"role": "pfk", "path": "PFK.PRX", "bytes": len(data),
                                "sha256": hashlib.sha256(data).hexdigest()}]
    (d / "kit.json").write_text(json.dumps(meta))
    return d / "kit.json", blobs


def _stick(tmp_path):
    root = tmp_path / "stick"
    (root / "PSP").mkdir(parents=True)
    return root


def test_ppsspp_install_disable_and_idempotent(tmp_path):
    kit, blobs = _kit(tmp_path)
    root = _stick(tmp_path)
    res = ms.apply(root, {"loader": {"target": "ppsspp", "enabled": True, "kit": str(kit)}})
    assert res["ok"] and not res["conflicts"]
    d = root / li.PPSSPP_DIR
    assert (d / "PFMODS.PRX").read_bytes() == blobs["pfmods"] and (d / "SDBG.PRX").read_bytes() == blobs["sdbg"]
    assert (d / "plugin.ini").read_bytes() == li.plugin_ini(True)
    ini = (d / "plugin.ini").read_text()
    assert "UCUS98640 = true" in ini and "memory = 64" in ini and "filename = PFMODS.PRX" in ini
    assert ms.read_state(root)["loader"]["ppsspp"] == {"installed": True, "plugin_ini": "on"}
    actions, conflicts = ms.plan(root, {"loader": {"target": "ppsspp", "enabled": True, "kit": str(kit)}})
    assert actions == [] and conflicts == []
    assert ms.apply(root, {"loader": {"target": "ppsspp", "enabled": False}})["ok"]
    assert (d / "plugin.ini").read_bytes() == li.plugin_ini(False)
    assert (d / "plugin.bak").read_bytes() == li.plugin_ini(True)
    assert (d / "PFMODS.PRX").exists()          # turning off deletes nothing
    assert ms.read_state(root)["loader"]["ppsspp"]["plugin_ini"] == "off"


def test_ppsspp_foreign_files_are_conflicts(tmp_path):
    kit, _blobs = _kit(tmp_path)
    root = _stick(tmp_path)
    d = root / li.PPSSPP_DIR
    d.mkdir(parents=True)
    (d / "plugin.ini").write_bytes(b"[options]\nversion=1\n")
    (d / "PFMODS.PRX").write_bytes(b"someone else's")
    res = ms.apply(root, {"loader": {"target": "ppsspp", "enabled": True, "kit": str(kit)}})
    assert not res["ok"] and len(res["conflicts"]) == 2 and not res["written"]
    assert (d / "plugin.ini").read_bytes() == b"[options]\nversion=1\n"
    res = ms.apply(root, {"loader": {"target": "ppsspp", "enabled": True, "kit": str(kit)}}, force=True)
    assert res["ok"] and (d / "PFMODS.old").exists() is False and (d / "PFMODS.PRX.old").read_bytes() == b"someone else's"
    assert (d / "plugin.old").read_bytes() == b"[options]\nversion=1\n"


def test_disable_without_install_writes_nothing(tmp_path):
    root = _stick(tmp_path)
    for target in li.TARGETS:
        assert ms.plan(root, {"loader": {"target": target, "enabled": False}}) == ([], [])


def test_cfw_install_keeps_other_lines(tmp_path):
    kit, blobs = _kit(tmp_path)
    root = _stick(tmp_path)
    lst = root / li.CFW_LIST
    lst.parent.mkdir(parents=True)
    lst.write_bytes(b"vsh, ms0:/SEPLUGINS/other.prx, on\r\n# comment\r\n")
    res = ms.apply(root, {"loader": {"target": "cfw", "enabled": True, "kit": str(kit)}})
    assert res["ok"] and not res["conflicts"]
    d = root / li.CFW_DIR
    for name, role in (("PFK.PRX", None), ("PFMODS.PRX", "pfmods"), ("SDBG.PRX", "sdbg")):
        assert (d / name).is_file() and (role is None or (d / name).read_bytes() == blobs[role])
    assert not (d / "PFBASE.PRX").exists()                     # listed by this older kit, not installed
    assert lst.read_bytes() == (b"vsh, ms0:/SEPLUGINS/other.prx, on\r\n# comment\r\n"
                                b"UCUS98640, ms0:/SEPLUGINS/pfmods/PFK.PRX, on\r\n")
    assert (root / "SEPLUGINS/PLUGINS.bak").read_bytes().startswith(b"vsh,")
    st = ms.read_state(root)["loader"]["cfw"]
    assert st["installed"] and st["enabled"]
    # off: same line, in place; other lines untouched
    assert ms.apply(root, {"loader": {"target": "cfw", "enabled": False}})["ok"]
    assert lst.read_bytes().endswith(b"# comment\r\nUCUS98640, ms0:/SEPLUGINS/pfmods/PFK.PRX, off\r\n")
    assert lst.read_bytes().count(b"PFK.PRX") == 1
    assert not ms.read_state(root)["loader"]["cfw"]["enabled"]


def test_cfw_new_list_ef0_and_line_replaced(tmp_path):
    kit, _blobs = _kit(tmp_path)
    root = _stick(tmp_path)
    assert ms.apply(root, {"loader": {"target": "cfw", "enabled": True, "kit": str(kit), "device": "ef0"}})["ok"]
    assert (root / li.CFW_LIST).read_bytes() == b"UCUS98640, ef0:/SEPLUGINS/pfmods/PFK.PRX, on\r\n"
    data, line = li.list_with_line(b"game, ms0:/SEPLUGINS/pfmods/pfk.prx, off\n", "ms0", True)
    assert data == b"UCUS98640, ms0:/SEPLUGINS/pfmods/PFK.PRX, on\n"
    with pytest.raises(ms.StickError):
        ms.apply(root, {"loader": {"target": "cfw", "enabled": True, "kit": str(kit), "device": "disc0"}})


def test_cfw_needs_pfk_and_valid_kit(tmp_path):
    kit, _blobs = _kit(tmp_path, pfk=False)
    root = _stick(tmp_path)
    with pytest.raises(ms.StickError, match="PFK"):
        ms.apply(root, {"loader": {"target": "cfw", "enabled": True, "kit": str(kit)}})
    (kit.parent / "SDBG.PRX").write_bytes(b"\x7fELF changed")
    with pytest.raises(ms.StickError):
        ms.apply(root, {"loader": {"target": "ppsspp", "enabled": True, "kit": str(kit)}})
    with pytest.raises(ms.StickError):
        ms.apply(root, {"loader": {"target": "other", "enabled": True, "kit": str(kit)}})
    assert not (root / li.PPSSPP_DIR).exists() and not (root / li.CFW_DIR).exists()


def test_no_private_names_in_module():
    src = open(li.__file__, encoding="utf-8").read()
    assert not FORBIDDEN.search(src)


def test_web_apply_passes_loader(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from web import server
    kit, _blobs = _kit(tmp_path)
    root = _stick(tmp_path)
    c = TestClient(server.app)
    j = c.post("/memstick/apply", json={"root": str(root),
                                         "loader": {"target": "ppsspp", "enabled": True, "kit": str(kit)}}).json()
    assert j["ok"] and (root / li.PPSSPP_DIR / "PFMODS.PRX").is_file()
    st = c.get("/memstick/state", params={"root": str(root)}).json()
    assert st["loader"]["ppsspp"]["plugin_ini"] == "on"
    assert c.post("/memstick/apply", json={"root": str(root), "loader": {"target": "x"}}).status_code == 400
