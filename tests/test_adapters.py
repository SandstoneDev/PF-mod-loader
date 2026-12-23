"""Game adapters (pflib.adapters) and registered profiles: a game whose archives are not the Pursuit Force
PAK/STF (another game) plugs into GameProfile with `adapter`, without changes to the core. Synthetic only."""
import json
import os

import pytest

from pflib import adapters, copies, profile
from pflib.project import Project
from tests.fixtures import make_iso
from tests.fixtures_pfej import make_game_iso_pfej, make_sfo


class FakeAdapter:
    def __init__(self):
        self.calls = []

    def mount(self, project, progress):
        self.calls.append("mount")
        mount = project.working / "PSP_GAME/USRDIR/DATA.ARC__unpacked"
        mount.mkdir(parents=True)
        (mount / "a.txt").write_bytes(b"A")
        import shutil
        shutil.copytree(project.working, project.pristine)
        (project.pristine / "cache.bin").write_bytes(b"pristine only")
        return ["PSP_GAME/USRDIR/DATA.ARC"]

    def build(self, project, out_iso, progress):
        self.calls.append("build")
        with open(out_iso, "wb") as f:
            f.write((project.working / "PSP_GAME/USRDIR/DATA.ARC__unpacked/a.txt").read_bytes())

    def restore_paths(self, project):
        return {"cache.bin"}

    def logical(self, rel):
        return "fake/" + rel.rsplit("/", 1)[-1].lower()

    def find(self, project, target, progress=None):
        return [{"where": "pak", "rel": "x", "stf": None, "member": None, "mounted": False, "scope": "fake"}]

    def sync(self, project, target, data, source_original=None, include_variants=False, progress=None):
        return [{"scope": "fake", "result": "written", "data": data}]


FAKE = profile.GameProfile(
    key="fake-eu", game="fake", disc_ids=("ULES99999",), paks=("PSP_GAME/USRDIR/DATA.ARC",),
    data_roots=("data",), stf_layout="none", stf_wrappers=(), stf_scope_re="", inp_flavor="none",
    text_codec="none", text_langs=(), audio_langs=(), movie_root="", pmf_track_langs=(), mission_codec="none",
    capabilities=frozenset(), eboot_literals="", title="Fake game", adapter="fake")


@pytest.fixture
def fake(monkeypatch):
    # monkeypatch restores the registries, so profiles of installed game packages stay intact
    ad = FakeAdapter()
    monkeypatch.setitem(profile.PROFILES, FAKE.key, FAKE)
    monkeypatch.setitem(profile._BY_DISC, "ULES99999", FAKE)
    monkeypatch.setitem(adapters._ADAPTERS, "fake", ad)
    return ad


def test_register_profile_and_adapter(fake):
    assert profile.get("fake-eu") is FAKE and profile.by_disc_id("ULES-99999") is FAKE
    assert profile.by_game("fake") is FAKE and adapters.of(FAKE) is fake
    assert adapters.of(profile.get("pf1-usa")) is None and adapters.of(profile.get("pfej-eu")) is None
    assert adapters.method(FAKE, "restore_paths") is not None and adapters.method(FAKE, "nope") is None
    with pytest.raises(TypeError):
        profile.register({"key": "x"})


def test_register_adds_profile_and_disc(monkeypatch):
    monkeypatch.setattr(profile, "PROFILES", dict(profile.PROFILES))
    monkeypatch.setattr(profile, "_BY_DISC", dict(profile._BY_DISC))
    other = profile.GameProfile(**dict(FAKE.__dict__, key="fake-us", disc_ids=("ULUS99999",)))
    assert profile.register(other) is other
    assert profile.get("fake-us") is other and profile.by_disc_id("ULUS-99999") is other
    with pytest.raises(KeyError):
        adapters.get("no-such-adapter")
    assert FAKE.to_dict()["adapter"] == "fake" and profile.get("pf1-usa").adapter == ""


def test_project_open_build_restore_through_adapter(tmp_path, fake):
    src = tmp_path / "g.iso"
    make_iso(src, {"/PSP_GAME/PARAM.SFO": make_sfo("ULES99999"), "/PSP_GAME/USRDIR/DATA.ARC": b"ARC" * 10})
    p = Project.open(str(src), str(tmp_path / "p"))
    meta = json.loads(p._meta.read_text())
    assert meta["profile"] == "fake-eu" and meta["paks"] == ["PSP_GAME/USRDIR/DATA.ARC"] and fake.calls == ["mount"]
    assert (p.pristine / "cache.bin").exists()
    # build goes to the adapter, not to the PAK/ISO code
    p.replace_file("PSP_GAME/USRDIR/DATA.ARC__unpacked/a.txt", b"EDIT")
    out = tmp_path / "out.iso"
    p.build(str(out))
    assert out.read_bytes() == b"EDIT" and fake.calls == ["mount", "build"]
    # restore_all skips the adapter's restore_paths
    p.restore_all()
    assert (p.working / "PSP_GAME/USRDIR/DATA.ARC__unpacked/a.txt").read_bytes() == b"A"
    assert not (p.working / "cache.bin").exists()
    # re-attach: profile from project.json
    assert Project.open_existing(str(tmp_path / "p")).profile is FAKE


def test_copies_delegate_to_adapter(tmp_path, fake):
    src = tmp_path / "g.iso"
    make_iso(src, {"/PSP_GAME/PARAM.SFO": make_sfo("ULES99999"), "/PSP_GAME/USRDIR/DATA.ARC": b"x"})
    p = Project.open(str(src), str(tmp_path / "p"))
    assert copies.logical("A/B/C.TXT", p.profile) == "fake/c.txt"
    assert copies.find(p, "fake/c.txt")[0]["scope"] == "fake"
    assert copies.sync(p, "fake/c.txt", b"D")[0]["data"] == b"D"
    # profile-less and built-in callers are unchanged
    assert copies.logical("PSP_GAME/USRDIR/MAIN.PAK__unpacked/Data_PSP/Surfaces.INP") == "data_psp/surfaces.inp"


def test_known_adapter_failure_is_fatal(tmp_path, fake):
    def boom(project, progress):
        raise ValueError("bad archive")
    fake.mount = boom
    src = tmp_path / "g.iso"
    make_iso(src, {"/PSP_GAME/PARAM.SFO": make_sfo("ULES99999"), "/PSP_GAME/USRDIR/DATA.ARC": b"x"})
    with pytest.raises(RuntimeError, match="bad archive"):
        Project.open(str(src), str(tmp_path / "p"))
    assert not (tmp_path / "p" / "working").exists() and not (tmp_path / "p" / "project.json").exists()


def test_legacy_game_key_alias(tmp_path, fake):
    proj = tmp_path / "old"
    (proj / "working").mkdir(parents=True)
    (proj / "project.json").write_text(json.dumps({"kind": "iso", "paks": [], "game": "fake"}))
    assert Project.open_existing(str(proj)).profile is FAKE
    (proj / "project.json").write_text(json.dumps({"kind": "iso", "paks": []}))
    assert Project.open_existing(str(proj)).profile.key == "pf1-usa"     # old PF1 projects stay PF1


def _usrdir(tmp_path, files):
    w = tmp_path / "w"
    u = w / "PSP_GAME" / "USRDIR"
    u.mkdir(parents=True)
    for n, b in files.items():
        (u / n).write_bytes(b)
    return w




def test_empty_scope_pattern_matches_nothing(monkeypatch):
    monkeypatch.setitem(profile.PROFILES, "fake-eu", FAKE)          # stf_scope_re == ''
    assert copies.scope("PSP_GAME/USRDIR/MAIN.PAK__unpacked/Data_PSP/StaticData.STF") == "StaticData (global)"


def test_load_known_ignores_missing_modules(monkeypatch):
    monkeypatch.setattr(adapters, "KNOWN_MODULES", ("pflib.no_such_game_module",))
    monkeypatch.setattr(adapters, "_loaded", False)
    adapters.load_known()
    assert adapters._loaded is True
    assert "fake" not in adapters.names()


def test_pfej_and_pf1_open_unchanged(tmp_path):
    src = tmp_path / "e.iso"
    make_game_iso_pfej(src, {"Data_PSP\\a.bin": b"a" * 100})
    p = Project.open(str(src), str(tmp_path / "pe"))
    assert p.profile.key == "pfej-eu" and (p.pristine / "PSP_GAME/USRDIR/MAIN.PAK.index.bin").exists()
    assert not (p.pristine / "PSP_GAME/USRDIR/MAIN.PAK").exists()
