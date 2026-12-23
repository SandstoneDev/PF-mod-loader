"""Lazy open (index only), extraction on demand, Export data, lazy build. Synthetic images only."""
import hashlib
import json
import os
import shutil
import struct
import threading
import time
import zlib

import pytest

from pflib import cso, imgindex, iso, pak
from pflib.project import Project
from tests.fixtures import make_iso, make_pak
from tests.fixtures_pfej import make_game_iso_pfej, make_main_pak, make_sfo, make_stf


def _pf1_game(tmp_path, name="game.iso"):
    """PF1 USA layout: PARAM.SFO (UCUS98640), ALL.PAK, MusicPSP.pak, loose ISO files."""
    pak_files = {
        "Data\\GameData.inp": b"GAMEDATA" * 40,
        "Data\\Text\\M01_EN.dat": b"text-en" * 30,
        "Data\\Characters\\Hero.chpsp": bytes(range(256)) * 9,
        "Data\\Characters\\Hero.anp": b"A" * 3000,
        "Data\\Vehicles\\Car.psppve": b"V" * 5000,
        "Data\\dup.bin": b"first",
        "..\\Data\\odd.bin": b"dots dropped",
        "Data\\Dup.bin": b"case",        # one file with dup.bin on a case-insensitive disk
    }
    pak_files_list = list(pak_files.items()) + [("Data\\dup.bin", b"second wins")]
    pak_bytes = _make_pak_list(pak_files_list)
    music = make_pak({"Music\\Track01.at3": b"M" * 4100, "Music\\Track02.at3": b"N" * 10})
    src = tmp_path / name
    make_iso(src, {
        "/PSP_GAME/USRDIR/ALL.PAK": pak_bytes,
        "/PSP_GAME/USRDIR/MusicPSP.pak": music,
        "/PSP_GAME/PARAM.SFO": make_sfo("UCUS98640", title="Synthetic"),
        "/PSP_GAME/USRDIR/MOVIES/INTRO.PMF": b"P" * 7000,
        "/UMD_DATA.BIN": b"UCUS-98640|0000000000000000|0001|G",
    })
    return src


def _make_pak_list(items):
    """make_pak for a list (allows a name listed twice)."""
    names = [n for n, _ in items]
    tab, offs = bytearray(), []
    for n in names:
        offs.append(len(tab))
        tab += n.encode("latin1") + b"\0"
    start = (0x8C + 16 * len(items) + len(tab) + 2047) // 2048 * 2048
    ents, blob, pos = bytearray(), bytearray(), start
    for i, (n, d) in enumerate(items):
        ents += struct.pack("<IIII", pos, len(d), 0, offs[i])
        pad = (-len(d)) % 2048
        blob += d + b"\0" * pad
        pos += len(d) + pad
    out = bytearray(b"\x02PAK") + struct.pack("<II", len(items), len(tab))
    out += b"\0" * (0x8C - len(out)) + ents + tab
    out += b"\0" * (start - len(out)) + blob
    return bytes(out)


def _pfej_game(tmp_path):
    files = {
        "Data_PSP\\Surfaces.INP": b"surf" * 100,
        "Data_PSP\\Missions\\M01\\Mission.stf": make_stf({"Data_PSP\\Surfaces.INP": b"surf" * 100}, "head272", "gzip"),
        "Data_PSP\\Frontend\\logo.pspptx": b"T" * 2100,
    }
    src = tmp_path / "pfej.iso"
    make_game_iso_pfej(src, files, pak_bytes=make_main_pak(files, data_order=[2, 0, 1], gap_before=1, gap=2048))
    return src


def _tree(root):
    out = {}
    for dp, _, fs in os.walk(root):
        for f in fs:
            full = os.path.join(dp, f)
            rel = os.path.relpath(full, root).replace("\\", "/")
            with open(full, "rb") as fh:
                out[rel] = hashlib.sha256(fh.read()).hexdigest()
    return out


def _old_eager(src, out, pf1=True):
    """The extraction the project did before (iso.extract + pak.unpack + copytree), as a reference."""
    w = out / "working"
    iso.extract(str(src), str(w))
    paks = []
    for rel in ("PSP_GAME/USRDIR/ALL.PAK", "PSP_GAME/USRDIR/MUSICPSP.PAK", "PSP_GAME/USRDIR/MAIN.PAK"):
        if (w / rel).exists():
            pak.unpack(str(w / rel), str(w / (rel + "__unpacked")))
            paks.append(rel)
    return w, paks


@pytest.mark.parametrize("game", ["pf1", "pfej"])
def test_lazy_open_extracts_nothing_and_lists_the_same_tree(tmp_path, game):
    src = _pf1_game(tmp_path) if game == "pf1" else _pfej_game(tmp_path)
    eager = Project.open(str(src), str(tmp_path / "e"))
    lazy = Project.open(str(src), str(tmp_path / "l"), lazy=True)
    assert lazy.lazy and not eager.lazy
    assert not any(os.scandir(lazy.working))                     # nothing extracted
    assert lazy.list_files() == eager.list_files()
    assert lazy._meta_data()["paks"] == eager._meta_data()["paks"]
    assert lazy.profile.key == eager.profile.key
    assert json.loads(lazy._meta.read_text())["schema"] == 3


@pytest.mark.parametrize("game", ["pf1", "pfej"])
def test_export_and_eager_give_the_old_bytes(tmp_path, game):
    """sha256 of every file: old extraction == new eager open == lazy open + Export data (no PAK copies)."""
    src = _pf1_game(tmp_path) if game == "pf1" else _pfej_game(tmp_path)
    ref_w, ref_paks = _old_eager(src, tmp_path / "ref")
    ref = _tree(ref_w)
    eager = Project.open(str(src), str(tmp_path / "e"))
    assert _tree(eager.working) == ref
    pr = _tree(eager.pristine)
    if game == "pf1":
        assert pr == ref
    else:                                  # PFEJ pristine: no PAK copy, its index instead
        assert {k: v for k, v in pr.items() if not k.endswith(".index.bin")} == {
            k: v for k, v in ref.items() if k not in ref_paks}
    lazy = Project.open(str(src), str(tmp_path / "l"), lazy=True)
    res = lazy.export_all()
    got = _tree(lazy.working)
    assert got == {k: v for k, v in ref.items() if k not in ref_paks}
    assert res["files"] == len(got)
    assert lazy.export_status()["on_disk"] == len(got)
    assert lazy.export_all()["files"] == 0                         # second export: nothing left


def test_duplicate_and_odd_pak_names_follow_unpack(tmp_path):
    src = _pf1_game(tmp_path)
    lazy = Project.open(str(src), str(tmp_path / "l"), lazy=True)
    m = "PSP_GAME/USRDIR/ALL.PAK__unpacked/"
    assert lazy.read_bytes(m + "Data/dup.bin") == b"second wins"
    assert lazy.read_bytes(m + "Data/odd.bin") == b"dots dropped"
    assert not any(os.scandir(lazy.working))


def test_materialize_on_demand(tmp_path):
    src = _pf1_game(tmp_path)
    p = Project.open(str(src), str(tmp_path / "l"), lazy=True)
    rel = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/GameData.inp"
    path = p.wpath(rel)
    assert path.read_bytes() == b"GAMEDATA" * 40
    assert sorted(_tree(p.working)) == [rel]
    # extracted files carry the image time: unedited ones are known without reading them
    assert os.stat(path).st_mtime_ns == os.stat(src).st_mtime_ns and p.same_as_image(rel)
    # case-insensitive, like the Windows file system the eager project relied on
    assert p.wpath(rel.lower()).read_bytes() == b"GAMEDATA" * 40
    # a folder: every file below it
    d = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Characters"
    assert p.isdir(d) and not (p.working / d).exists()
    assert sorted(os.listdir(p.wpath(d))) == ["Hero.anp", "Hero.chpsp"]
    # an edit is never overwritten by a later extraction
    path.write_bytes(b"EDITED")
    p.materialize(rel)
    p.export_all()
    assert path.read_bytes() == b"EDITED"
    assert p.edited_rels() == [rel]
    # originals come from the image
    assert p.ppath(rel).read_bytes() == b"GAMEDATA" * 40
    assert p.read_bytes(rel, pristine=True) == b"GAMEDATA" * 40
    p.restore(rel)
    assert path.read_bytes() == b"GAMEDATA" * 40 and p.edited_rels() == []
    path.write_bytes(b"AGAIN")
    p.restore_all()
    assert not any(os.scandir(p.working)) and p.read_bytes(rel) == b"GAMEDATA" * 40


def test_export_cancel_leaves_no_partial_file_and_resumes(tmp_path):
    src = _pf1_game(tmp_path)
    p = Project.open(str(src), str(tmp_path / "l"), lazy=True)
    ev = threading.Event()
    seen = []

    def cb(m, f):
        seen.append(m)
        if len(seen) == 3:
            ev.set()
    with pytest.raises(imgindex.Cancelled):
        p.export_all(progress=cb, cancel=ev)
    names = [f for _, _, fs in os.walk(p.working) for f in fs]
    assert not any(".part-" in n for n in names)
    assert 0 < p.export_status()["on_disk"] < p.export_status()["files"]
    p.export_all()
    ref_w, ref_paks = _old_eager(src, tmp_path / "ref")
    assert _tree(p.working) == {k: v for k, v in _tree(ref_w).items() if k not in ref_paks}


def test_index_cache_is_reused(tmp_path, monkeypatch):
    src = _pf1_game(tmp_path)
    Project.open(str(src), str(tmp_path / "l"), lazy=True)

    def boom(*a, **k):
        raise AssertionError("index rebuilt")
    monkeypatch.setattr(imgindex, "build", boom)
    p = Project.open(str(src), str(tmp_path / "l"), lazy=True)
    assert len(p.list_files()) > 5
    # another image (other size/mtime) under the same path: rebuilt
    time.sleep(0.01)
    _pf1_game(tmp_path)
    with open(src, "ab") as fh:
        fh.write(b"\0" * 2048)
    with pytest.raises(RuntimeError, match="index rebuilt"):
        Project.open(str(src), str(tmp_path / "l"), lazy=True)


@pytest.mark.parametrize("game", ["pf1", "pfej"])
def test_lazy_build_equals_eager_build(tmp_path, game, monkeypatch):
    """The same edits give the same image from an eager and from a lazy project. pycdlib stamps re-added
    files with the current time, so the clock is fixed for the build."""
    monkeypatch.setattr(time, "time", lambda: 1.7e9)
    src = _pf1_game(tmp_path) if game == "pf1" else _pfej_game(tmp_path)
    mount = "PSP_GAME/USRDIR/ALL.PAK__unpacked/" if game == "pf1" else "PSP_GAME/USRDIR/MAIN.PAK__unpacked/"
    rel = mount + ("Data/Vehicles/Car.psppve" if game == "pf1" else "Data_PSP/Frontend/logo.pspptx")
    outs = []
    for lazy in (False, True):
        p = Project.open(str(src), str(tmp_path / ("l" if lazy else "e")), lazy=lazy)
        p.replace_file(rel, b"NEW BYTES" * 3)
        p.replace_file("PSP_GAME/USRDIR/MOVIES/INTRO.PMF" if game == "pf1" else "UMD_DATA.BIN",
                       b"loose edit")
        out = tmp_path / ("lazy.iso" if lazy else "eager.iso")
        p.build(str(out))
        outs.append(out.read_bytes())
        if lazy:
            assert not (p.root / "_build").exists()
    assert outs[0] == outs[1]


def test_unedited_lazy_build_keeps_the_pak(tmp_path):
    src = _pf1_game(tmp_path)
    p = Project.open(str(src), str(tmp_path / "l"), lazy=True)
    p.wpath("PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/GameData.inp")      # viewed, not edited
    out = tmp_path / "o.iso"
    p.build(str(out))
    a, b = tmp_path / "a", tmp_path / "b"
    iso.extract(str(src), str(a))
    iso.extract(str(out), str(b))
    assert _tree(a) == _tree(b)


def test_lazy_cso_open_inflates_once(tmp_path):
    src = _pf1_game(tmp_path)
    c = tmp_path / "game.cso"
    cso.iso_to_cso(str(src), str(c))
    p = Project.open(str(c), str(tmp_path / "l"), lazy=True)
    meta = p._meta_data()
    assert meta["kind"] == "cso" and meta["image"] == str(c)
    assert open(meta["iso_path"], "rb").read() == src.read_bytes()
    assert p.read_bytes("PSP_GAME/USRDIR/MOVIES/INTRO.PMF") == b"P" * 7000


def _old_iso_to_cso(data, block_size=2048, level=9):
    """The CSO writer before streaming (whole image in memory), as a reference."""
    total = len(data)
    nblocks = (total + block_size - 1) // block_size
    index, pos, blocks = [], 0x18 + (nblocks + 1) * 4, []
    for i in range(nblocks):
        raw = data[i * block_size:(i + 1) * block_size]
        raw = raw + b"\x00" * (block_size - len(raw))
        comp = zlib.compress(raw, level)[2:-4]
        if len(comp) < block_size:
            index.append(pos); blocks.append(comp); pos += len(comp)
        else:
            index.append(pos | 0x80000000); blocks.append(raw); pos += block_size
    index.append(pos)
    out = b"CISO" + struct.pack("<I", 0x18) + struct.pack("<Q", total) + struct.pack("<I", block_size)
    out += bytes([1, 0, 0, 0]) + struct.pack("<%dI" % len(index), *index)
    return out + b"".join(blocks)


def test_streaming_cso_matches_the_old_writer(tmp_path):
    data = os.urandom(5000) + b"\0" * 9000 + os.urandom(100)        # stored + deflated + short tail
    i = tmp_path / "a.iso"
    i.write_bytes(data)
    cso.iso_to_cso(str(i), str(tmp_path / "a.cso"))
    assert (tmp_path / "a.cso").read_bytes() == _old_iso_to_cso(data)
    cso.cso_to_iso(str(tmp_path / "a.cso"), str(tmp_path / "b.iso"))
    assert (tmp_path / "b.iso").read_bytes() == data


def test_copies_find_without_extraction(tmp_path):
    """Copies in mission STF are indexed straight from the image in a lazy project."""
    from pflib import copies
    src = _pfej_game(tmp_path)
    p = Project.open(str(src), str(tmp_path / "l"), lazy=True)
    found = copies.find(p, "data_psp/surfaces.inp")
    assert {c["where"] for c in found} == {"pak", "stf"}
    s = copies.summary(p, "data_psp/surfaces.inp")
    assert s["edited"] == 0
    assert not any(os.scandir(p.working))


def test_web_lazy_open_export_and_info(tmp_path):
    from fastapi.testclient import TestClient
    from web.server import app, STATE, PROGRESS
    src = _pf1_game(tmp_path)
    c = TestClient(app)
    PROGRESS.update(pct=0, msg="idle", busy=False, error=None)
    STATE["project"] = None

    def wait():
        for _ in range(400):
            if not PROGRESS["busy"]:
                return
            time.sleep(0.025)
    assert c.post("/open", json={"image": str(src), "projdir": str(tmp_path / "p")}).status_code == 200
    wait()
    assert PROGRESS["error"] is None
    info = c.get("/project/info").json()
    assert info["lazy"] and info["profile"] == "pf1-usa" and info["disc_id"] == "UCUS98640"
    assert info["iso"] == str(src) and info["export"]["on_disk"] == 0
    files = c.get("/tree").json()["files"]
    rel = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Vehicles/Car.psppve"
    assert rel in files and "PSP_GAME/USRDIR/ALL.PAK" not in files
    assert c.get("/file", params={"rel": rel}).status_code == 200      # extracted on open
    assert c.get("/project/info").json()["export"]["on_disk"] == 1
    assert c.post("/export").json()["started"]
    wait()
    info = c.get("/project/info").json()["export"]
    assert info["on_disk"] == info["files"] and not PROGRESS["cancellable"]
    assert c.post("/export/cancel").json()["ok"] is False
    STATE["project"] = None


def test_surfaces_sync_into_unextracted_stf(tmp_path):
    """copies.sync writes into mission STF that were never extracted (PFEJ)."""
    from pflib import copies, stf, surfaces
    from tests.test_pfej_m1 import MOUNT, _pfej_text_game
    src, _files = _pfej_text_game(tmp_path)
    p = Project.open(str(src), str(tmp_path / "p"), lazy=True)
    rel = MOUNT + "Data_PSP/Surfaces.INP"
    before = p.wpath(rel).read_bytes()
    t = surfaces.read(before)
    t["surfaces"][0]["pairs"][1][1] = "6.0f"
    data = surfaces.rebuild(before, t["surfaces"])
    p.replace_file(rel, data)
    res = copies.sync(p, copies.logical(rel, p.profile), data, source_original=before)
    assert sorted(r["result"] for r in res) == ["already", "written", "written"]
    for m in ("Convicts01_City01", "MPRamJam_B02"):
        blob = p.wpath(MOUNT + "Data_PSP/Missions/%s/Mission.stf" % m).read_bytes()
        assert stf.extract(blob, "Data_PSP\Surfaces.INP") == data
    assert copies.summary(p, copies.logical(rel, p.profile))["edited"] == 3


def test_stf_mount_edit_build_lazy_equals_eager(tmp_path, monkeypatch):
    from pflib import stf
    monkeypatch.setattr(time, "time", lambda: 1.7e9)          # pycdlib dates of re-added files
    files = {"Data\A.inp": b"orig", "B.dat": b"bbbb"}
    src = tmp_path / "g.iso"
    make_iso(src, {"/PSP_GAME/USRDIR/ALL.PAK": make_pak({"Data\Lvl.stf": stf.new(files), "Data\X.bin": b"x" * 99}),
                   "/PSP_GAME/PARAM.SFO": make_sfo("UCUS98640")})
    rel = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Lvl.stf"
    outs = []
    for lazy in (False, True):
        p = Project.open(str(src), str(tmp_path / str(lazy)), lazy=lazy)
        stf.extract_all(p.wpath(rel).read_bytes(), str(p.working / (rel + "__unpacked")))
        (p.working / (rel + "__unpacked") / "Data" / "A.inp").write_bytes(b"MODDED")
        if lazy:
            assert rel + "__unpacked/Data/A.inp" in p.list_files()
            assert rel + "__unpacked/Data/A.inp" in p.edited_rels()
        out = tmp_path / ("%s.iso" % lazy)
        p.build(str(out))
        outs.append(out.read_bytes())
    assert outs[0] == outs[1]


def test_cli_lazy_open_and_export(tmp_path, capsys):
    from pftool import cli
    src = _pf1_game(tmp_path)
    proj = tmp_path / "p"
    assert cli.main(["open", "--lazy", str(src), str(proj)]) == 0
    assert "index only" in capsys.readouterr().out
    assert not any(os.scandir(proj / "working"))
    assert cli.main(["export", str(proj)]) == 0
    out = capsys.readouterr()
    assert "exported" in out.out and "100%" in out.err
    ref_w, ref_paks = _old_eager(src, tmp_path / "ref")
    assert _tree(proj / "working") == {k: v for k, v in _tree(ref_w).items() if k not in ref_paks}
    assert cli.main(["export", str(proj)]) == 0 and "exported 0 files" in capsys.readouterr().out
    eager = tmp_path / "e"
    assert cli.main(["open", str(src), str(eager)]) == 0
    assert cli.main(["export", str(eager)]) == 0 and "already extracted" in capsys.readouterr().out
