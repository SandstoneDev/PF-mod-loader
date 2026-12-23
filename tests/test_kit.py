"""pflib.kit: the mod runtime kit for the plugin install (synthetic binaries, no game bytes) and the
Install mods part of the Mod patch dialog (web)."""
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from pflib import kit as K


def _kit(tmp_path, name="kit", loader=True, pfk=True, roles=("pfmods", "sdbg", "pfbase"), build="70"):
    d = tmp_path / name
    d.mkdir(parents=True)
    blobs = {"pfmods": b"\x7fELF" + (K.LOADER_MARK + build.encode() if loader else b"") + b"m" * 900,
             "sdbg": b"\x7fELF" + b"s" * 300, "pfbase": b"\x7fELF" + b"b" * 200}
    files = []
    for role in roles:
        nm = K.KIT_ROLES[role]
        (d / nm).write_bytes(blobs[role])
        files.append({"role": role, "path": nm, "bytes": len(blobs[role]),
                      "sha256": hashlib.sha256(blobs[role]).hexdigest()})
    meta = {"format": K.KIT_FORMAT, "disc_id": K.DISC_ID, "build": build, "files": files}
    if pfk:
        data = b"\x7fELF" + b"k" * 100
        (d / "PFK.PRX").write_bytes(data)
        meta["extra_files"] = [{"role": "pfk", "path": "PFK.PRX", "bytes": len(data),
                                "sha256": hashlib.sha256(data).hexdigest()}]
    (d / "kit.json").write_text(json.dumps(meta), encoding="utf-8")
    return d / "kit.json"


def test_plugin_kit_needs_only_pfmods_and_sdbg(tmp_path):
    k = K.load_kit(_kit(tmp_path, roles=("pfmods", "sdbg"), pfk=False))
    assert set(k.blobs) == {"pfmods", "sdbg"} and k.title == "mod runtime v70"
    with pytest.raises(K.KitError, match="roles"):
        K.load_kit(_kit(tmp_path, name="k2", roles=("pfmods",), pfk=False))


def test_kit_refuses_tampering_escape_and_game_files(tmp_path):
    kj = _kit(tmp_path)
    (kj.parent / "SDBG.PRX").write_bytes(b"\x7fELF changed")
    with pytest.raises(K.KitError, match="does not match"):
        K.load_kit(kj)
    kj = _kit(tmp_path, name="k2")
    meta = json.loads(kj.read_text())
    meta["files"][0]["path"] = "../x.prx"
    kj.write_text(json.dumps(meta))
    with pytest.raises(K.KitError, match="escapes"):
        K.load_kit(kj)
    kj = _kit(tmp_path, name="k3")
    sha = json.loads(kj.read_text())["files"][0]["sha256"]
    with pytest.raises(K.KitError, match="game file"):
        K.load_kit(kj, forbidden={sha})
    kj = _kit(tmp_path, name="k4")
    meta = json.loads(kj.read_text())
    meta["disc_id"] = "OTHER0000"
    kj.write_text(json.dumps(meta))
    with pytest.raises(K.KitError, match="not UCUS98640"):
        K.load_kit(kj)


def test_default_kit_order(tmp_path, monkeypatch):
    monkeypatch.setenv("PF_PATCH_KIT", "x/kit.json")
    assert K.default_kit() == "x/kit.json"
    monkeypatch.delenv("PF_PATCH_KIT")
    monkeypatch.setenv("PF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(K, "FALLBACKS", [])
    assert K.default_kit(bundled=tmp_path / "none" / "kit.json") is None
    (tmp_path / "data" / "kit").mkdir(parents=True)
    (tmp_path / "data" / "kit" / "kit.json").write_text("{}")
    assert K.default_kit(bundled=tmp_path / "none" / "kit.json") == str(tmp_path / "data" / "kit" / "kit.json")
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "kit.json").write_text("{}")
    assert K.default_kit(bundled=tmp_path / "b" / "kit.json") == str(tmp_path / "b" / "kit.json")


def test_plugin_support_comes_from_the_kit(tmp_path):
    s = K.plugin_support(None)
    assert s == {"ppsspp": False, "cfw": False, "reason": s["reason"]} and s["reason"]
    s = K.plugin_support(str(_kit(tmp_path, name="old", loader=False)))
    assert not s["ppsspp"] and "no plugin loading" in s["reason"]
    s = K.plugin_support(str(_kit(tmp_path, name="nopfk", pfk=False)))
    assert s["ppsspp"] and not s["cfw"] and "PFK" in s["reason"]
    s = K.plugin_support(str(_kit(tmp_path, name="nobase", roles=("pfmods", "sdbg"))))
    assert s["ppsspp"] and s["cfw"]                            # release kit: no PFBASE, no bootstrap
    s = K.plugin_support(str(_kit(tmp_path, name="full")))
    assert s["ppsspp"] and s["cfw"]


def test_web_install_mods_with_the_plugin(tmp_path, monkeypatch):
    from web.server import app
    from pflib import stickfind
    c = TestClient(app)
    stick = tmp_path / "memstick"
    (stick / "PSP" / "SYSTEM").mkdir(parents=True)
    (stick / "PSP" / "SYSTEM" / "ppsspp.ini").write_bytes(b"[General]\n")
    monkeypatch.setattr(stickfind, "find_places", lambda: [
        {"kind": "ppsspp", "root": str(stick), "label": "PPSSPP: x", "evidence": "PSP/SYSTEM/ppsspp.ini"}])
    monkeypatch.setenv("PF_PATCH_KIT", str(_kit(tmp_path, name="old", loader=False)))
    o = c.get("/patch/options").json()
    assert o["kit"]["build"] == "70" and o["kit_error"] is None and not o["kit_given"]
    pl = o["plugin"]
    assert pl["ready"] is False and "cannot install" in pl["note"].lower() and pl["places"][0]["ready"] is False
    r = c.post("/patch/install", json={"root": str(stick), "kind": "ppsspp"})
    assert r.status_code == 409 and not (stick / "PSP" / "PLUGINS").exists()
    monkeypatch.setenv("PF_PATCH_KIT", str(_kit(tmp_path, pfk=False)))
    pl = c.get("/patch/options").json()["plugin"]
    assert pl["ready"] and pl["ppsspp"] and not pl["cfw"] and pl["places"][0]["ready"]
    assert c.post("/patch/install", json={"root": str(stick), "kind": "psp"}).status_code == 409
    j = c.post("/patch/install", json={"root": str(stick), "kind": "ppsspp",
                                       "mods": {"graphics": {"enabled": True, "values": {"draw-dist": 640}},
                                                "quick-start": {"enabled": True, "values": {"skip-intro": 1}}}}).json()
    plug = stick / "PSP" / "PLUGINS" / "pfmods"
    assert j["ok"] and (plug / "PFMODS.PRX").read_bytes().find(K.LOADER_MARK) > 0
    assert (plug / "plugin.ini").read_bytes().startswith(b"[options]")
    mods = stick / "PSP" / "MODS" / "UCUS98640"
    assert (mods / "settings.ini").read_bytes() == b"PFMODSET 1\ngraphics=1\nquick-start=1\n"
    assert b"value.draw-dist=640" in (mods / "features" / "graphics.ini").read_bytes()
    j = c.post("/patch/install", json={"root": str(stick), "kind": "ppsspp", "remove": ["graphics"],
                                       "mods": {"quick-start": {"enabled": True, "values": {"skip-intro": 1}}}}).json()
    assert j["ok"] and j["removed"] and not (mods / "graphics").exists()
    assert (mods / "settings.ini").read_bytes() == b"PFMODSET 1\nquick-start=1\n"


def test_resolve_folder_nested_folder_kit_json_and_zip(tmp_path, monkeypatch):
    import zipfile
    monkeypatch.setenv("PF_DATA_DIR", str(tmp_path / "data"))
    kj = _kit(tmp_path, name="rel/pf-mod-runtime")
    assert K.resolve(kj) == str(kj)
    assert K.resolve(kj.parent) == str(kj)
    assert K.resolve(tmp_path / "rel") == str(kj)                    # unpacked archive with one subfolder
    with pytest.raises(K.KitError, match="kit folder"):
        K.resolve(kj.parent / "PFMODS.PRX")
    with pytest.raises(K.KitError, match="no kit.json"):
        K.resolve(tmp_path)
    z = tmp_path / "kit.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for f in kj.parent.iterdir():
            zf.write(f, "pf-mod-runtime/" + f.name)
        zf.writestr("pf-mod-runtime/licenses/x-LICENSE.txt", "MIT")
        zf.writestr("../evil.txt", "x")
    got = K.resolve(z)
    assert got.startswith(str(tmp_path / "data" / "kits")) and K.load_kit(got).build == "70"
    assert any((tmp_path / "data" / "kits").glob("*/licenses/x-LICENSE.txt"))
    assert not (tmp_path / "data" / "evil.txt").exists() and not (tmp_path / "evil.txt").exists()
    assert K.resolve(z) == got                                         # unpacked once
    (tmp_path / "bad.zip").write_bytes(b"not a zip")
    with pytest.raises(K.KitError, match="not a valid"):
        K.resolve(tmp_path / "bad.zip")
    z2 = tmp_path / "nokit.zip"
    with zipfile.ZipFile(z2, "w") as zf:
        zf.writestr("readme.txt", "x")
    with pytest.raises(K.KitError, match="no kit.json"):
        K.resolve(z2)


def test_web_without_kit_and_with_a_chosen_folder(tmp_path, monkeypatch):
    from web.server import app
    from pflib import stickfind
    c = TestClient(app)
    monkeypatch.delenv("PF_PATCH_KIT", raising=False)
    monkeypatch.setenv("PF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(K, "BUNDLED_KIT", tmp_path / "none" / "kit.json")
    monkeypatch.setattr(K, "FALLBACKS", [])
    import web.server as srv
    monkeypatch.setattr(srv, "_default_kit", lambda: K.default_kit() or "")
    monkeypatch.setattr(stickfind, "find_places", lambda: [])
    o = c.get("/patch/options").json()
    assert o["kit"] is None and o["kit_error"] == K.NO_KIT and o["plugin"]["note"] == K.NO_KIT
    stick = tmp_path / "ms"
    (stick / "PSP").mkdir(parents=True)
    r = c.post("/patch/install", json={"root": str(stick), "kind": "ppsspp"})
    assert r.status_code == 409 and "Releases" in r.json()["error"]
    kj = _kit(tmp_path, pfk=False)
    o = c.get("/patch/options", params={"kit": str(kj.parent)}).json()
    assert o["kit"]["build"] == "70" and o["kit_given"] and o["kit_path"] == str(kj) and o["plugin"]["ppsspp"]
    o = c.get("/patch/options", params={"kit": str(tmp_path / "nothing")}).json()
    assert o["kit"] is None and "not found" in o["kit_error"]
    j = c.post("/patch/install", json={"root": str(stick), "kind": "ppsspp", "kit": str(kj.parent)}).json()
    assert j["ok"] and (stick / "PSP" / "PLUGINS" / "pfmods" / "PFMODS.PRX").is_file()


def test_release_kit_without_pfbase_installs_on_psp_and_ppsspp(tmp_path):
    """The release kit has pfmods, sdbg and extra pfk only: both targets install exactly their files."""
    from pflib import loader_install as li, memstick as ms
    kj = _kit(tmp_path, roles=("pfmods", "sdbg"))
    assert set(K.load_kit(kj).blobs) == {"pfmods", "sdbg"}
    assert set(li.load_files(str(kj), "cfw")) == {"PFK.PRX", "PFMODS.PRX", "SDBG.PRX"}
    assert set(li.load_files(str(kj), "ppsspp")) == {"PFMODS.PRX", "SDBG.PRX"}
    for target, sub in (("cfw", "SEPLUGINS/pfmods"), ("ppsspp", "PSP/PLUGINS/pfmods")):
        root = tmp_path / ("stick-" + target)
        (root / "PSP").mkdir(parents=True)
        assert ms.apply(root, {"loader": {"target": target, "enabled": True, "kit": str(kj)}})["ok"]
        got = sorted(p.name for p in (root / sub).iterdir())
        assert "PFBASE.PRX" not in got and {"PFMODS.PRX", "SDBG.PRX"} <= set(got)
        assert ("PFK.PRX" in got) == (target == "cfw")
