"""pflib.copies + pflib.pfmod on a synthetic project (no game bytes)."""
import gzip
import json
import shutil
import struct

import pytest

from pflib import copies, pfmod, script, stf
from pflib.project import Project

PAK = "PSP_GAME/USRDIR/ALL.PAK__unpacked/"


def inp(value):
    root = script.Node("Main"); w = script.Node("Handgun")
    w.pairs = [["MaxRange", value]]; root.children.append(w)
    return script.serialize(root)


def make_stf(members):
    """members: {name: bytes} -> gzip FuTS."""
    blobs = bytearray(); recs = []
    for name, data in members.items():
        recs.append((name, 0x10 + len(blobs), len(data))); blobs += data
    cat = 0x10 + len(blobs)
    out = bytearray(struct.pack("<4sIII", b"FuTS", cat, cat, len(members))) + blobs
    for name, off, size in recs:
        r = bytearray(stf.REC); nb = name.encode("latin1"); r[:len(nb)] = nb
        struct.pack_into("<II", r, 260, off, size); out += r
    return gzip.compress(bytes(out), mtime=0)


@pytest.fixture
def project(tmp_path):
    w = tmp_path / "working"
    orig, variant = inp("50.0f"), inp("55.0f")
    files = {
        PAK + "Data/Weapons/Weapons.inp": orig,
        PAK + "Data/missionspp/City02/Mission.stf": make_stf({"data\\weapons\\Weapons.inp": orig, "data\\other.bin": b"x" * 8}),
        PAK + "Data/missionspp/City03/Mission.stf": make_stf({"Data\\Weapons\\weapons.inp": variant}),
        PAK + "Data/missionspp/City04/Race.stf": make_stf({"data\\weapons\\Weapons.inp": orig}),
        PAK + "Data/missionspp/City05/Mission.stf": make_stf({"data\\surfaces.inp": inp("1.0f")}),
        # same tree as ALL.PAK, other bytes (like the USA mission STF layout of Weapons.inp)
        PAK + "Data/missionspp/City07/Mission.stf": make_stf({"data\\weapons\\Weapons.inp": orig + bytes(8)}),
    }
    for rel, data in files.items():
        p = w / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
    # City04 Race.stf is mounted (as /stf/mount does)
    m = w / (PAK + "Data/missionspp/City04/Race.stf__unpacked/data/weapons/Weapons.inp")
    m.parent.mkdir(parents=True); m.write_bytes(orig)
    shutil.copytree(w, tmp_path / "pristine")
    (tmp_path / "project.json").write_text(json.dumps({"kind": "iso", "paks": ["PSP_GAME/USRDIR/ALL.PAK"]}))
    return Project.open_existing(tmp_path)


def test_logical_and_scope():
    assert copies.logical(PAK + "Data/Weapons/Weapons.inp") == "data/weapons/weapons.inp"
    assert copies.logical(PAK + "Data/missionspp/City04/Race.stf__unpacked/data/weapons/Weapons.inp") == "data/weapons/weapons.inp"
    assert copies.logical("data\\Weapons\\Weapons.inp") == "data/weapons/weapons.inp"
    assert copies.logical("PSP_GAME/SYSDIR/EBOOT.BIN") is None
    assert copies.scope(PAK + "Data/missionspp/City02/Mission.stf") == "City02 Mission"
    assert copies.scope(PAK + "Data/StaticData.stf") == "StaticData (global)"


def test_find_and_summary(project):
    s = copies.summary(project, "Data/Weapons/Weapons.inp")
    where = sorted((c["where"], c["scope"]) for c in s["copies"])
    assert where == [("pak", "ALL.PAK (missions without their own copy)"), ("stf", "City02 Mission"),
                     ("stf", "City03 Mission"), ("stf", "City04 Race"), ("stf", "City07 Mission")]
    assert sorted(s["variants"].values()) == [1, 4] and sorted(s["byte_variants"].values()) == [1, 1, 3]
    assert s["edited"] == 0
    mounted = [c for c in s["copies"] if c["scope"] == "City04 Race"][0]
    assert mounted["mounted"] and mounted["rel"].endswith("Race.stf__unpacked/data/weapons/Weapons.inp")
    assert (project.root / copies.INDEX).exists()


def test_sync_skips_variants_and_respects_mounts(project):
    orig, new = inp("50.0f"), inp("88.0f")
    project.replace_file(PAK + "Data/Weapons/Weapons.inp", new)       # the hub edits the PAK copy
    res = copies.sync(project, "data/weapons/weapons.inp", new, source_original=orig)
    by = {r["scope"]: r["result"] for r in res}
    assert by["ALL.PAK (missions without their own copy)"] == "already"
    assert by["City02 Mission"] == "written"
    assert by["City03 Mission"] == "skipped: other content"
    assert by["City07 Mission"] == "written"          # same INP tree, other byte layout
    assert by["City04 Race"] == "written (mounted)"
    w = project.working
    assert stf.extract((w / (PAK + "Data/missionspp/City02/Mission.stf")).read_bytes(), "data\\weapons\\Weapons.inp") == new
    assert stf.extract((w / (PAK + "Data/missionspp/City02/Mission.stf")).read_bytes(), "data\\other.bin") == b"x" * 8
    assert stf.extract((w / (PAK + "Data/missionspp/City03/Mission.stf")).read_bytes(), "Data\\Weapons\\weapons.inp") == inp("55.0f")
    assert (w / (PAK + "Data/missionspp/City04/Race.stf__unpacked/data/weapons/Weapons.inp")).read_bytes() == new
    s = copies.summary(project, "data/weapons/weapons.inp")
    assert s["edited"] == 4
    # with include_variants the last copy follows too
    res = copies.sync(project, "data/weapons/weapons.inp", new, source_original=orig, include_variants=True)
    assert {r["scope"]: r["result"] for r in res}["City03 Mission"] == "written"
    assert copies.summary(project, "data/weapons/weapons.inp")["edited"] == 5


def test_index_cache_refreshes_after_change(project):
    first = copies.stf_index(project)
    rel = PAK + "Data/missionspp/City05/Mission.stf"
    project.replace_file(rel, make_stf({"data\\surfaces.inp": inp("1.0f"), "data\\weapons\\weapons.inp": inp("50.0f")}))
    second = copies.stf_index(project)
    assert len(second[rel]) == 2 and len(first[rel]) == 1
    assert len(copies.find(project, "data/weapons/weapons.inp")) == 6


def test_content_key():
    a = inp("50.0f")
    assert copies.content_key("data/x.inp", a) == copies.content_key("data/x.inp", a + bytes(8))
    assert copies.content_key("data/x.inp", a) != copies.content_key("data/x.inp", inp("51.0f"))
    assert copies.content_key("data/x.bin", a) != copies.content_key("data/x.bin", a + bytes(8))


def test_pfmod_rules():
    assert pfmod.mod_id("my-mod_1") and not pfmod.mod_id("My") and not pfmod.mod_id("a" * 40)
    assert pfmod.logical_path("Data\\Weapons\\Weapons.inp") == "data/weapons/weapons.inp"
    assert pfmod.logical_path("data/../x.inp") is None and pfmod.logical_path("data/a b.inp") is None
    assert pfmod.kind("data/weapons/weapons.inp", 100) == "inp"
    assert pfmod.kind("data/vehicles/pursuit.psppve", 156416) == "vehicle"
    assert pfmod.kind("data/other/pursuit.psppve", 156416) is None
    assert pfmod.kind("data/osd/osd_main.pspptx", 66592) == "hud" and pfmod.kind("data/osd/osd_main.pspptx", 100) is None
    assert pfmod.kind("data/a.bin", 100) is None and pfmod.kind("data/x.inp", pfmod.FILE_MAX + 1) is None
    assert pfmod.valid("data/x.inp", inp("1.0f"))[0]
    assert not pfmod.valid("data/x.inp", b"\0" * 64)[0]
    tex = bytearray(0x60 + 64 * 64 // 2)
    struct.pack_into("<IIIHHH", tex, 0, 0x60, 0x20, 0xCCCCCCCC, 64, 64, 64); tex[0x12], tex[0x13] = 4, 3
    assert pfmod.valid("data/osd/icons.pspptx", bytes(tex))[0]
    tex[0x13] = 2
    assert not pfmod.valid("data/osd/icons.pspptx", bytes(tex))[0]


def test_pfmod_export(tmp_path):
    data = inp("88.0f")
    r = pfmod.export(str(tmp_path), "weapons-88", [("Data\\Weapons\\Weapons.inp", data)], author="me",
                     description="Handgun range 88", priority=20)
    ini = (tmp_path / "weapons-88" / "mod.ini").read_text()
    assert ini == r["manifest"] and ini.startswith("PFMOD 1\nid=weapons-88\n") and "priority=20\n" in ini
    line = "resource=data/weapons/weapons.inp|files/data/weapons/weapons.inp|%d|%08x\n" % (len(data), pfmod.fnv1a(data))
    assert line in ini
    assert (tmp_path / "weapons-88" / "files" / "data" / "weapons" / "weapons.inp").read_bytes() == data
    m = pfmod.parse_manifest(ini)
    assert m["id"] == "weapons-88" and m["priority"] == 20 and m["resources"][0][2] == len(data)
    assert any("do not publish" in w for w in r["warnings"])


@pytest.mark.parametrize("bad", [
    dict(pid="Bad Id"), dict(name="é"), dict(priority=1000), dict(version="x" * 24),
    dict(resources=[("data/a.bin", b"\1" * 64)]),
    dict(resources=[("data/x.inp", b"\0" * 64)]),
    dict(resources=[("data/x.inp", inp("1"))] * 2),
    dict(resources=[("data/%d.inp" % i, inp("1")) for i in range(5)]),
])
def test_pfmod_export_refusals(tmp_path, bad):
    args = dict(pid="ok", resources=[("data/x.inp", inp("1"))])
    args.update(bad)
    pid, res = args.pop("pid"), args.pop("resources")
    with pytest.raises(ValueError):
        pfmod.export(str(tmp_path), pid, res, **args)
