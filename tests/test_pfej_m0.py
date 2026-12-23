"""M0 of Pursuit Force: Extreme Justice support: game profile, two-layout STF, streaming PAK / ISO,
profile-aware project and copies, /capabilities. Synthetic fixtures only; the corpus test runs when
PFEJ_DATA points at unpacked PFEJ data ($PFEJ_DATA/pak/<key>/...)."""
import gzip
import io
import json
import os
import struct
import zlib

import pytest

from pflib import copies, iso, pak, profile, stf
from pflib.project import Project
from tests.fixtures import make_game_iso, make_iso, make_pak
from tests.fixtures_pfej import (BUILD_PATH, gzip_member, make_game_iso_pfej, make_main_pak, make_sfo,
                                 make_stf, stf_payload)

MAIN = "PSP_GAME/USRDIR/MAIN.PAK"
MOUNT = MAIN + "__unpacked/"


# --- profile ---------------------------------------------------------------------------------

@pytest.mark.parametrize("disc_id,key", [
    ("UCES00694", "pfej-eu"), ("UCUS98703", "pfej-usa"), ("UCET00965", "pfej-review"),
    ("UCUS98718", "pfej-demo")])
def test_detect_pfej_by_sfo(tmp_path, disc_id, key):
    src = tmp_path / "g.iso"
    make_game_iso_pfej(src, {"Data_PSP\\a.bin": b"a"}, disc_id=disc_id)
    prof, facts = profile.detect(str(src))
    assert prof.key == key and prof.game == "pfej"
    assert facts["source"] == "sfo" and facts["disc_id"] == disc_id
    assert prof.paks == (MAIN,) and prof.stf_layout == "head272" and prof.data_roots == ("data_psp",)
    assert {"text", "textures", "audio", "movies", "surfaces", "missions.view"} <= prof.capabilities
    assert not prof.capabilities & {"vehicles", "weapons", "tweaks", "trainer", "patcher", "pfmod"}


@pytest.mark.parametrize("disc_id,key", [("UCUS98640", "pf1-usa"), ("UCES00019", "pf1-eu")])
def test_detect_pf1_by_sfo(tmp_path, disc_id, key):
    src = tmp_path / "g.iso"
    make_game_iso(src, {"Data\\a.bin": b"a"}, extra={"/PSP_GAME/PARAM.SFO": make_sfo(disc_id)})
    prof, facts = profile.detect(str(src))
    assert prof.key == key and prof.game == "pf1" and facts["source"] == "sfo"
    assert prof.paks == ("PSP_GAME/USRDIR/ALL.PAK", "PSP_GAME/USRDIR/MusicPSP.pak")
    assert {"tweaks", "vehicles", "weapons"} <= prof.capabilities
    assert ("patcher" in prof.capabilities) == (key == "pf1-usa")


def test_detect_fallbacks(tmp_path):
    # UMD_DATA.BIN id when there is no PARAM.SFO
    a = tmp_path / "a.iso"
    make_game_iso_pfej(a, {"x": b"x"}, disc_id="UCUS98718", sfo=False)
    prof, facts = profile.detect(str(a))
    assert prof.key == "pfej-demo" and facts["source"] == "umd_data"
    # unknown id + MAIN.PAK -> pfej-unknown with a warning
    b = tmp_path / "b.iso"
    make_game_iso_pfej(b, {"x": b"x"}, disc_id="ULJM99999")
    prof, facts = profile.detect(str(b))
    assert prof.key == "pfej-unknown" and facts["source"] == "structure:MAIN.PAK"
    assert any("ULJM99999" in w for w in facts["warnings"])
    # no ids, only the disc structure (the PF1 test fixture): ALL.PAK -> pf1-unknown
    c = tmp_path / "c.iso"
    make_game_iso(c, {"Data\\a": b"a"})
    prof, facts = profile.detect(str(c))
    assert prof.key == "pf1-unknown" and facts["source"] == "structure:ALL.PAK"
    # the PFEJ build path in a PAK header wins over the file name
    d = tmp_path / "d.iso"
    make_iso(d, {"/PSP_GAME/USRDIR/DATA.PAK": make_main_pak({"x": b"x"})})
    prof, facts = profile.detect(str(d))
    assert prof.key == "pfej-unknown" and facts["source"].startswith("pak-header:")
    e = tmp_path / "e.iso"
    make_iso(e, {"/PSP_GAME/USRDIR/ALL.PAK": make_main_pak({"x": b"x"})})
    assert profile.detect(str(e))[0].game == "pfej"
    # nothing at all -> PF1 default with a warning
    f = tmp_path / "f.iso"
    make_iso(f, {"/README.TXT": b"hi"})
    prof, facts = profile.detect(str(f))
    assert prof.key == "pf1-unknown" and facts["source"] == "default" and facts["warnings"]


def test_detect_cso(tmp_path):
    from pflib import cso
    src = tmp_path / "g.iso"
    make_game_iso_pfej(src, {"x": b"x"}, disc_id="UCUS98703")
    c = tmp_path / "g.cso"
    cso.iso_to_cso(str(src), str(c))
    prof, facts = profile.detect(str(c))
    assert prof.key == "pfej-usa" and facts["kind"] == "cso"


def test_detect_dir_and_by_disc_id(tmp_path):
    w = tmp_path / "w"
    (w / "PSP_GAME" / "USRDIR").mkdir(parents=True)
    (w / "PSP_GAME" / "PARAM.SFO").write_bytes(make_sfo("UCET00965"))
    prof, facts = profile.detect_dir(str(w))
    assert prof.key == "pfej-review" and facts["source"] == "sfo"
    assert profile.by_disc_id("UCES-00694").key == "pfej-eu" and profile.by_disc_id("XXXX00000") is None
    d = profile.get("pfej-eu").to_dict()
    assert d["pak_mounts"] == ["main.pak__unpacked/"] and isinstance(d["capabilities"], list)


def test_profile_of_legacy_projects(tmp_path):
    def legacy(root, sfo=None, main_pak=False):
        (root / "working" / "PSP_GAME" / "USRDIR").mkdir(parents=True)
        if sfo:
            (root / "working" / "PSP_GAME" / "PARAM.SFO").write_bytes(make_sfo(sfo))
        if main_pak:
            (root / "working" / "PSP_GAME" / "USRDIR" / "MAIN.PAK").write_bytes(make_main_pak({"x": b"x"}))
        (root / "project.json").write_text(json.dumps({"kind": "iso", "paks": []}))
        return Project.open_existing(root)
    assert legacy(tmp_path / "a").profile.key == "pf1-usa"                    # old PF1 project
    assert legacy(tmp_path / "b", sfo="UCES00019").profile.key == "pf1-eu"
    assert legacy(tmp_path / "c", sfo="UCES00694").profile.key == "pfej-eu"
    assert legacy(tmp_path / "d", main_pak=True).profile.key == "pfej-unknown"
    p = legacy(tmp_path / "e", sfo="UCES00694")
    p._meta.write_text(json.dumps({"kind": "iso", "paks": [], "profile": "pfej-demo"}))
    assert Project.open_existing(p.root).profile.key == "pfej-demo"            # project.json wins
    assert profile.of(Project.open_existing(p.root)).key == "pfej-demo"


# --- STF -------------------------------------------------------------------------------------

FILES = {"Data_PSP\\Missions\\M01\\Mission.MSDPSP": b"M" * 37, "Data_PSP\\Surfaces.INP": b"\x01INP" + b"s" * 20,
         "Data_PSP\\Text\\A.DATPSP": b"", "Data_PSP\\tex.pspptx": bytes(range(256)) * 3}


@pytest.mark.parametrize("layout", ["head272", "tail276"])
@pytest.mark.parametrize("wrapper", ["gzip", "raw"])
def test_stf_read_both_layouts(tmp_path, layout, wrapper):
    data = make_stf(FILES, layout, wrapper)
    assert stf.is_stf(data)
    assert stf.layout_of(stf._payload(data)) == layout
    lst = stf.list_files(data)
    assert [f["name"] for f in lst] == list(FILES) and [f["size"] for f in lst] == [len(v) for v in FILES.values()]
    assert set(lst[0]) == {"name", "offset", "size"}
    for name, blob in FILES.items():
        assert stf.extract(data, name.lower().replace("\\", "/")) == blob
    assert stf.extract_all(data, str(tmp_path / "x")) == len(FILES)
    assert (tmp_path / "x" / "Data_PSP" / "tex.pspptx").read_bytes() == FILES["Data_PSP\\tex.pspptx"]
    info = stf.list_payload(stf._payload(data))
    assert info["invariant_ok"] and info["layout"] == layout
    m = stf.parse(data)
    assert m["layout"] == layout and [r["blob"] for r in m["records"]] == list(FILES.values())
    assert stf.build_payload(m) == stf._payload(data)
    if wrapper == "raw":
        assert stf.encode(m) == data
    else:
        assert m["gzip"]["fname"] == "Mission.stf"
        assert stf.encode(m).startswith(m["gzip_header"]) and gzip.decompress(stf.encode(m)) == stf._payload(data)


def test_stf_head272_repack_keeps_layout_and_wrapper():
    raw = make_stf(FILES, "head272", "raw")
    assert stf.repack(raw) == raw                                  # raw stays raw, byte for byte
    assert stf.repack(raw, {"data_psp/surfaces.inp": FILES["Data_PSP\\Surfaces.INP"]}) == raw
    gz = make_stf(FILES, "head272", "gzip")
    out = stf.repack(gz)
    hdr = stf.gzip_header(gz)[0]
    assert out.startswith(hdr) and stf._payload(out) == stf._payload(gz)   # same gzip header, same payload
    # replace one member: others byte-identical, layout rules hold, raw records kept
    new = b"NEW-SURFACES" * 5
    out = stf.repack(gz, {"Data_PSP/Surfaces.inp": new})
    assert out.startswith(hdr)
    m0, m1 = stf.parse(gz), stf.parse(out)
    for a, b in zip(m0["records"], m1["records"]):
        assert b["blob"] == (new if a["name"].endswith("Surfaces.INP") else a["blob"])
        assert b["raw"][:0x104] == a["raw"][:0x104] and b["raw"][0x10C:] == a["raw"][0x10C:]
    p = stf._payload(out)
    files = stf.list_payload(p)["files"]
    assert all(f["offset"] % 16 == 0 for f in files) and len(p) % 16 == 0
    assert files[0]["offset"] == 0x10 + len(files) * 272
    end = files[-1]["offset"] + files[-1]["size"]
    assert set(p[end:]) <= {0xBC}
    # gap between members is 0xBC
    f0 = files[0]
    assert set(p[f0["offset"] + f0["size"]:files[1]["offset"]]) <= {0xBC}


def test_stf_repack_add_remove_and_wrapper():
    gz = make_stf(FILES, "head272", "gzip")
    out = stf.repack(gz, add=[("Data_PSP\\New\\Added.bin", b"added!")], remove=["data_psp\\text\\a.datpsp"])
    names = [f["name"] for f in stf.list_files(out)]
    assert names == ["Data_PSP\\Missions\\M01\\Mission.MSDPSP", "Data_PSP\\Surfaces.INP", "Data_PSP\\tex.pspptx",
                     "Data_PSP\\New\\Added.bin"]
    rec = stf.parse(out)["records"][-1]["raw"]
    assert rec[:len("Data_PSP\\New\\Added.bin") + 1].endswith(b"\0") and rec[0x100:0x104] == b"\xBC" * 4
    assert stf.extract(out, "Data_PSP/New/Added.bin") == b"added!"
    with pytest.raises(KeyError):
        stf.repack(gz, add=[("data_psp\\surfaces.inp", b"dup")])
    raw = stf.repack(gz, wrapper="raw")
    assert raw[:4] == b"FuTS" and raw == stf._payload(gz)
    regz = stf.repack(make_stf(FILES, "head272", "raw"), wrapper="gzip")
    assert regz[:2] == b"\x1f\x8b" and stf._payload(regz) == make_stf(FILES, "head272", "raw")
    with pytest.raises(ValueError):
        stf.repack(gz, wrapper="zip")


def _old_pf1_repack(orig_data, replacements=None):
    """pflib.stf.repack before PFEJ support (reference for the PF1 byte-for-byte check)."""
    payload = gzip.decompress(orig_data)
    cat_off, _c2, count = struct.unpack_from("<III", payload, 4)
    files = []
    for i in range(count):
        r = cat_off + i * 276
        files.append((payload[r:r + 256].split(b"\0", 1)[0].decode("latin1"),) +
                     struct.unpack_from("<II", payload, r + 260))
    repl = {k.replace("/", "\\").lower(): v for k, v in (replacements or {}).items()}
    blobs, recs = bytearray(), []
    for name, off, size in files:
        b = repl.get(name.replace("/", "\\").lower())
        if b is None:
            b = payload[off:off + size]
        recs.append((name, 0x10 + len(blobs), len(b)))
        blobs += b
    cat = 0x10 + len(blobs)
    out = bytearray(0x10)
    struct.pack_into("<4sIII", out, 0, b"FuTS", cat, cat, len(files))
    out += blobs
    for name, off, size in recs:
        rec = bytearray(276)
        nb = name.encode("latin1")[:255]
        rec[:len(nb)] = nb
        struct.pack_into("<II", rec, 260, off, size)
        out += rec
    return gzip.compress(bytes(out), mtime=0)


@pytest.mark.parametrize("repl", [None, {}, {"Data_PSP\\Surfaces.INP": b"changed"},
                                  {"data_psp/text/a.datpsp": b"grown" * 99, "missing.bin": b"ignored"}])
def test_stf_pf1_tail276_output_unchanged(repl):
    pf1 = make_stf(FILES, "tail276", "gzip")
    assert stf.repack(pf1, repl) == _old_pf1_repack(pf1, repl)
    assert stf.repack(pf1, repl, wrapper="gzip") == _old_pf1_repack(pf1, repl)


def test_stf_convert_layout():
    gz = make_stf(FILES, "head272", "gzip")
    t = stf.convert_layout(gz, "tail276")
    m = stf.parse(t)
    assert m["layout"] == "tail276" and m["gzip_header"] == stf.gzip_header(gz)[0]
    assert [(r["name"], r["blob"]) for r in m["records"]] == list(FILES.items())
    assert stf.list_payload(stf._payload(t))["invariant_ok"]
    back = stf.convert_layout(t, "head272", wrapper="raw")
    assert stf.layout_of(back) == "head272" and back == make_stf(FILES, "head272", "raw")
    pf1 = stf.convert_layout(stf.convert_layout(gz, "tail276", wrapper="raw"), "tail276", wrapper="gzip")
    assert pf1[:2] == b"\x1f\x8b" and stf.list_files(pf1) == stf.list_files(t)
    with pytest.raises(ValueError):
        stf.convert_layout(gz, "head999")
    # stf.new
    assert stf.new(FILES, "head272", "raw") == make_stf(FILES, "head272", "raw")
    assert stf.layout_of(stf._payload(stf.new(FILES))) == "tail276"


def test_stf_parse_rejects_out_of_range_member():
    p = bytearray(stf_payload({"a.bin": b"abcd"}, "head272"))
    struct.pack_into("<I", p, 0x10 + 0x108, 9999)            # size past the payload end
    with pytest.raises(ValueError, match="out of range"):
        stf.parse(bytes(p))
    with pytest.raises(ValueError):
        stf.repack(bytes(p))


def test_stf_repack_plan():
    gz = make_stf(FILES, "head272", "gzip")
    surf = "Data_PSP/Surfaces.INP"
    m, old, new = stf.repack_plan(gz, {surf: FILES["Data_PSP\\Surfaces.INP"]})
    assert old == new == stf._payload(gz)
    m, old, new = stf.repack_plan(gz, {surf: b"x"})
    assert new != old and stf.wrap_like(m, new) == stf.repack(gz, {surf: b"x"})
    pf1 = make_stf(FILES, "tail276", "gzip")
    m, old, new = stf.repack_plan(pf1, {surf: b"y"})
    assert stf.wrap_like(m, new) == _old_pf1_repack(pf1, {surf: b"y"})


def test_stf_not_futs():
    with pytest.raises(ValueError):
        stf.list_files(b"NOPE" + bytes(32))
    assert not stf.is_stf(b"NOPE")


# --- PAK -------------------------------------------------------------------------------------

PAK_FILES = {"Data_PSP\\Surfaces.INP": b"S" * 3000, "Data_PSP\\Audio\\Music\\A.at3": b"A" * 5000,
             "Data_PSP\\Empty.bin": b"", "Data_PSP\\Text\\B.DATPSP": b"B" * 2048,
             "Data_PSP\\Movies\\Intro.pmf": b"P" * 777}


def _pfej_pak():
    # data order differs from the directory order, one 4-sector gap, a zero-size entry, no tail pad
    return make_main_pak(PAK_FILES, data_order=[0, 2, 1, 4, 3], gap_before=4, gap=4 * 2048)


def test_pak_stream_unpack_and_index(tmp_path, monkeypatch):
    monkeypatch.setattr(pak, "CHUNK", 7)          # exercise the chunked copy
    data = _pfej_pak()
    src = tmp_path / "MAIN.PAK"
    src.write_bytes(data)
    calls = []
    names = pak.unpack(str(src), str(tmp_path / "u"), progress=lambda d, t: calls.append((d, t)),
                       index_out=str(tmp_path / "MAIN.PAK.index.bin"))
    assert names == list(PAK_FILES)
    assert calls[-1] == (5, 5) and [c[0] for c in calls] == [1, 2, 3, 4, 5]
    for n, b in PAK_FILES.items():
        assert (tmp_path / "u" / n.replace("\\", "/")).read_bytes() == b
    idx = pak.read_index_file(str(src))
    assert len(idx) == pak.index_size(data[:12]) and data.startswith(idx)
    assert (tmp_path / "MAIN.PAK.index.bin").read_bytes() == idx == pak.read_index_file(str(tmp_path / "MAIN.PAK.index.bin"))
    assert [e["name"] for e in pak.read_index(idx)] == list(PAK_FILES)


def test_pak_repack_keep_header_from_index(tmp_path, monkeypatch):
    monkeypatch.setattr(pak, "CHUNK", 5)
    data = _pfej_pak()
    src = tmp_path / "MAIN.PAK"
    src.write_bytes(data)
    pak.unpack(str(src), str(tmp_path / "u"), index_out=str(tmp_path / "i.bin"))
    out = tmp_path / "OUT.PAK"
    pak.repack(str(tmp_path / "u"), str(tmp_path / "i.bin"), str(out), keep_header=True)
    assert out.read_bytes() == data                               # unedited -> byte-identical
    pak.repack(str(tmp_path / "u"), str(src), str(out), keep_header=True)
    assert out.read_bytes() == data                               # same from the full PAK
    # edit: one entry grows past its sector; header and string table kept, everything readable
    (tmp_path / "u" / "Data_PSP" / "Audio" / "Music" / "A.at3").write_bytes(b"Z" * 9000)
    pak.repack(str(tmp_path / "u"), str(tmp_path / "i.bin"), str(out), keep_header=True)
    new = out.read_bytes()
    assert new[:0x8C] == data[:0x8C] and BUILD_PATH in new[:0x8C]
    ents = pak.read_index(new)
    got = {e["name"]: new[e["offset"]:e["offset"] + e["size"]] for e in ents}
    assert got["Data_PSP\\Audio\\Music\\A.at3"] == b"Z" * 9000
    assert all(got[n] == b for n, b in PAK_FILES.items() if not n.endswith("A.at3"))
    assert all(e["offset"] % 2048 == 0 and e["misc"] == 0x12F94C for e in ents)


def test_pak_malicious_names_stay_inside(tmp_path):
    files = {r"..\..\evil.txt": b"E", r"C:\abs\x.bin": b"X", r"\lead\y.bin": b"Y",
             r".\ok\.\z.bin": b"Z", "..": b"nothing usable"}
    data = make_main_pak(files)
    src = tmp_path / "in" / "M.PAK"
    src.parent.mkdir()
    src.write_bytes(data)
    out = tmp_path / "in" / "out"
    pak.unpack(str(src), str(out))
    written = sorted(str(x.relative_to(tmp_path)).replace(os.sep, "/") for x in tmp_path.rglob("*") if x.is_file())
    assert written == ["in/M.PAK", "in/out/abs/x.bin", "in/out/evil.txt", "in/out/lead/y.bin", "in/out/ok/z.bin"]
    assert pak._dst(str(out), r"..\..") is None
    # repack reads the same sanitized paths back; the unusable name becomes an empty entry
    pak.repack(str(out), str(src), str(tmp_path / "R.PAK"), keep_header=True)
    got = _pak_entries((tmp_path / "R.PAK").read_bytes())
    assert got[r"..\..\evil.txt"] == b"E" and got[r"C:\abs\x.bin"] == b"X" and got[".."] == b""


def test_pak_repack_default_unchanged_for_pf1(tmp_path):
    original = make_pak({"Data\\A.txt": b"hello", "Data\\B.bin": b"\x01\x02\x03", "Data\\E": b""})
    p = tmp_path / "ALL.PAK"
    p.write_bytes(original)
    pak.unpack(str(p), str(tmp_path / "u"), index_out=str(tmp_path / "ALL.PAK.index.bin"))
    for orig in (p, tmp_path / "ALL.PAK.index.bin"):
        pak.repack(str(tmp_path / "u"), str(orig), str(tmp_path / "R.PAK"))
        assert (tmp_path / "R.PAK").read_bytes() == original
    # PF1 default zeroes the header tail even when the original had one
    pfej = _pfej_pak()
    (tmp_path / "M.PAK").write_bytes(pfej)
    pak.unpack(str(tmp_path / "M.PAK"), str(tmp_path / "m"))
    pak.repack(str(tmp_path / "m"), str(tmp_path / "M.PAK"), str(tmp_path / "R2.PAK"))
    r2 = (tmp_path / "R2.PAK").read_bytes()
    assert r2[12:0x8C] == bytes(0x8C - 12) and len(r2) % 2048 == 0


# --- ISO -------------------------------------------------------------------------------------

def test_iso_rebuild_streaming(tmp_path, monkeypatch):
    monkeypatch.setattr(iso, "CHUNK", 3)
    src = tmp_path / "src.iso"
    make_iso(src, {"/A.BIN": b"AAAAAAAA", "/B.BIN": b"BBBBBBBB", "/C.BIN": b"CCCC", "/D/E.BIN": b"EE"})
    wd = tmp_path / "wd"
    (wd / "D").mkdir(parents=True)
    (wd / "A.BIN").write_bytes(b"AAAAAAAA")          # same
    (wd / "B.BIN").write_bytes(b"BBBBXBBB")          # same size, other bytes
    (wd / "C.BIN").write_bytes(b"CCCC-LONGER")       # other size
    out = tmp_path / "out.iso"
    iso.rebuild(str(src), str(wd), str(out))
    for f in ("A.BIN", "B.BIN", "C.BIN"):
        os.remove(wd / f)                            # handles were closed (Windows would refuse)
    iso.extract(str(out), str(tmp_path / "v"))
    v = tmp_path / "v"
    assert (v / "A.BIN").read_bytes() == b"AAAAAAAA" and (v / "B.BIN").read_bytes() == b"BBBBXBBB"
    assert (v / "C.BIN").read_bytes() == b"CCCC-LONGER" and (v / "D" / "E.BIN").read_bytes() == b"EE"


def test_iso_rebuild_closes_files_when_close_fails(tmp_path, monkeypatch):
    src = tmp_path / "src.iso"
    make_iso(src, {"/A.BIN": b"AAAA"})
    wd = tmp_path / "wd"
    wd.mkdir()
    (wd / "A.BIN").write_bytes(b"CHANGED")
    real_close = iso.pycdlib.PyCdlib.close

    def bad_close(self):
        real_close(self)
        raise RuntimeError("close failed")
    monkeypatch.setattr(iso.pycdlib.PyCdlib, "close", bad_close)
    with pytest.raises(RuntimeError, match="close failed"):
        iso.rebuild(str(src), str(wd), str(tmp_path / "out.iso"))
    os.remove(wd / "A.BIN")                          # still closed


def test_project_unedited_pf1_mount_not_rewritten(tmp_path):
    files = {r"Data\A.inp": b"orig", "B.dat": b"bbbb"}
    plain = stf.new(files)                              # records as the PF1 repack writes them
    tooled = make_stf(files, "tail276", "gzip")         # records with tool flag / runtime words
    src = tmp_path / "g.iso"
    make_game_iso(src, {r"Data\Plain.stf": plain, r"Data\Tooled.stf": tooled})
    p = Project.open(str(src), str(tmp_path / "p"))
    base = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/"
    for name in ("Plain.stf", "Tooled.stf"):
        stf.extract_all((p.working / base / name).read_bytes(), str(p.working / base / (name + "__unpacked")))
    p._repack_stfs()
    # same payload -> file untouched; a payload the PF1 repack writes differently -> the old output
    assert (p.working / base / "Plain.stf").read_bytes() == plain
    assert (p.working / base / "Tooled.stf").read_bytes() == _old_pf1_repack(tooled, files)
    (p.working / base / "Plain.stf__unpacked" / "Data" / "A.inp").write_bytes(b"MOD")
    p._repack_stfs()
    assert (p.working / base / "Plain.stf").read_bytes() == _old_pf1_repack(plain, {"Data/A.inp": b"MOD"})


# --- project ---------------------------------------------------------------------------------

def _inp(tag):
    return b"\x01INP-" + tag + b"-" * 40


def _pfej_game(tmp_path, disc_id="UCES00694"):
    files = {
        "Data_PSP\\Surfaces.INP": _inp(b"pak"),
        "Data_PSP\\Missions\\M01\\Mission.stf": make_stf(
            {"Data_PSP\\Surfaces.INP": _inp(b"pak"), "Data_PSP\\Missions\\M01\\M01.MSDPSP": b"MSD" * 30},
            "head272", "gzip"),
        "Data_PSP\\StaticData.STF": make_stf(
            {"Data_PSP\\Text\\Main_EN.DATPSP": b"\xff\xfeE\x00N\x00", "Data_PSP\\Fonts\\F.pspfnt": b"F" * 50},
            "head272", "raw"),
        "Data_PSP\\Frontend\\logo.pspptx": b"T" * 2100,
    }
    src = tmp_path / "game.iso"
    pak_bytes = make_game_iso_pfej(src, files, disc_id=disc_id, pak_bytes=make_main_pak(
        files, data_order=[3, 0, 2, 1], gap_before=1, gap=2048))
    return src, files, pak_bytes


def _pak_entries(blob):
    return {e["name"]: blob[e["offset"]:e["offset"] + e["size"]] for e in pak.read_index(blob)}


def _iso_file(path, rel, tmp):
    iso.extract(str(path), str(tmp))
    return (tmp / rel).read_bytes()


def test_project_open_build_pfej(tmp_path):
    src, files, pak_bytes = _pfej_game(tmp_path)
    p = Project.open(str(src), str(tmp_path / "p"))
    meta = json.loads(p._meta.read_text())
    assert meta["profile"] == "pfej-eu" and meta["disc_id"] == "UCES00694" and meta["schema"] == 2
    assert meta["paks"] == [MAIN] and p.profile.key == "pfej-eu"
    assert (p.working / MOUNT / "Data_PSP" / "Frontend" / "logo.pspptx").read_bytes() == b"T" * 2100
    # pristine: the mount and the PAK index, not a second PAK
    assert not (p.pristine / MAIN).exists()
    assert (p.pristine / (MAIN + ".index.bin")).read_bytes() == pak_bytes[:pak.index_size(pak_bytes[:12])]
    assert (p.pristine / MOUNT / "Data_PSP" / "Surfaces.INP").exists()
    assert not any(f.endswith("MAIN.PAK") or f.endswith(".index.bin") for f in p.list_files())
    # build without edits: MAIN.PAK byte-identical, so the ISO keeps it
    out = tmp_path / "same.iso"
    p.build(str(out))
    assert _iso_file(out, MAIN, tmp_path / "x0") == pak_bytes
    # a mounted but unedited PFEJ STF keeps its bytes (no new deflate stream)
    st_rel = MOUNT + "Data_PSP/Missions/M01/Mission.stf"
    stf.extract_all((p.working / st_rel).read_bytes(), str(p.working / (st_rel + "__unpacked")))
    p.build(str(out))
    assert _iso_file(out, MAIN, tmp_path / "x1") == pak_bytes


def test_project_build_pfej_with_edits(tmp_path):
    src, files, pak_bytes = _pfej_game(tmp_path)
    p = Project.open(str(src), str(tmp_path / "p"))
    # gzip head272 mission STF: edit one member
    ms = MOUNT + "Data_PSP/Missions/M01/Mission.stf"
    stf.extract_all((p.working / ms).read_bytes(), str(p.working / (ms + "__unpacked")))
    (p.working / (ms + "__unpacked") / "Data_PSP" / "Surfaces.INP").write_bytes(_inp(b"MISSION-EDIT"))
    # raw head272 STF mounted with an upper-case suffix (.STF__unpacked)
    sd = MOUNT + "Data_PSP/StaticData.STF"
    stf.extract_all((p.working / sd).read_bytes(), str(p.working / (sd + "__unpacked")))
    (p.working / (sd + "__unpacked") / "Data_PSP" / "Text" / "Main_EN.DATPSP").write_bytes(b"\xff\xfeX\x00")
    # a plain PAK file
    p.replace_file(MOUNT + "Data_PSP/Frontend/logo.pspptx", b"N" * 4500)
    out = tmp_path / "out.iso"
    p.build(str(out))
    new_pak = _iso_file(out, MAIN, tmp_path / "x")
    assert new_pak[:0x8C] == pak_bytes[:0x8C]
    ents = _pak_entries(new_pak)
    old = _pak_entries(pak_bytes)
    assert ents["Data_PSP\\Frontend\\logo.pspptx"] == b"N" * 4500
    assert ents["Data_PSP\\Surfaces.INP"] == old["Data_PSP\\Surfaces.INP"]
    m = ents["Data_PSP\\Missions\\M01\\Mission.stf"]
    assert m.startswith(stf.gzip_header(files["Data_PSP\\Missions\\M01\\Mission.stf"])[0])   # gzip header kept
    assert stf.extract(m, "Data_PSP\\Surfaces.INP") == _inp(b"MISSION-EDIT")
    assert stf.extract(m, "Data_PSP\\Missions\\M01\\M01.MSDPSP") == b"MSD" * 30
    s = ents["Data_PSP\\StaticData.STF"]
    assert s[:4] == b"FuTS" and stf.layout_of(s) == "head272"                               # raw stays raw
    assert stf.extract(s, "Data_PSP\\Text\\Main_EN.DATPSP") == b"\xff\xfeX\x00"
    assert stf.extract(s, "Data_PSP\\Fonts\\F.pspfnt") == b"F" * 50
    # the rebuilt image opens again as PFEJ
    p2 = Project.open(str(out), str(tmp_path / "p2"))
    assert p2.profile.key == "pfej-eu"
    assert (p2.working / MOUNT / "Data_PSP" / "Frontend" / "logo.pspptx").read_bytes() == b"N" * 4500


def test_project_restore_all_pfej(tmp_path):
    src, _files, pak_bytes = _pfej_game(tmp_path)
    p = Project.open(str(src), str(tmp_path / "p"))
    p.replace_file(MOUNT + "Data_PSP/Frontend/logo.pspptx", b"BAD")
    p.restore(MOUNT + "Data_PSP/Frontend/logo.pspptx")
    assert (p.working / MOUNT / "Data_PSP" / "Frontend" / "logo.pspptx").read_bytes() == b"T" * 2100
    p.restore_all()
    assert not (p.working / (MAIN + ".index.bin")).exists()
    out = tmp_path / "r.iso"
    p.build(str(out))
    assert _iso_file(out, MAIN, tmp_path / "x") == pak_bytes


def test_project_known_profile_unpack_error_is_fatal(tmp_path):
    src = tmp_path / "bad.iso"
    make_game_iso_pfej(src, {}, pak_bytes=b"\x02PAK" + struct.pack("<II", 5, 999) + bytes(20))
    with pytest.raises(RuntimeError, match="MAIN.PAK"):
        Project.open(str(src), str(tmp_path / "p"))
    assert not (tmp_path / "p" / "working").exists() and not (tmp_path / "p" / "project.json").exists()
    # re-opening a bad image over an existing project: the fresh working/ is dropped, the old
    # pristine/ and project.json are left as they were
    good, _f, _b = _pfej_game(tmp_path)
    old = Project.open(str(good), str(tmp_path / "q"))
    meta_before = old._meta.read_bytes()
    pristine_before = sorted(str(x.relative_to(old.pristine)) for x in old.pristine.rglob("*"))
    with pytest.raises(RuntimeError):
        Project.open(str(src), str(tmp_path / "q"))
    assert not old.working.exists()
    assert old._meta.read_bytes() == meta_before
    assert sorted(str(x.relative_to(old.pristine)) for x in old.pristine.rglob("*")) == pristine_before
    # an unrecognised disc keeps the old lenient behaviour
    src2 = tmp_path / "bad2.iso"
    make_iso(src2, {"/PSP_GAME/USRDIR/ALL.PAK": b"ORIG"})
    p = Project.open(str(src2), str(tmp_path / "p2"))
    assert json.loads(p._meta.read_text())["paks"] == []


def test_project_pf1_meta_and_pristine_unchanged(tmp_path):
    src = tmp_path / "g.iso"
    make_game_iso(src, {"Data\\A.txt": b"ORIG"})
    p = Project.open(str(src), str(tmp_path / "p"))
    meta = json.loads(p._meta.read_text())
    assert meta["paks"] == ["PSP_GAME/USRDIR/ALL.PAK"] and meta["profile"] == "pf1-unknown"
    assert (p.pristine / "PSP_GAME/USRDIR/ALL.PAK").exists()            # PF1 keeps the full copy
    assert not (p.pristine / "PSP_GAME/USRDIR/ALL.PAK.index.bin").exists()


# --- copies ----------------------------------------------------------------------------------

def test_copies_pfej_data_psp(tmp_path):
    src, files, _ = _pfej_game(tmp_path)
    p = Project.open(str(src), str(tmp_path / "p"))
    assert copies.logical(MOUNT + "Data_PSP/Surfaces.INP") == "data_psp/surfaces.inp"
    assert copies.logical("Data_PSP\\Surfaces.INP", p.profile) == "data_psp/surfaces.inp"
    assert copies.logical(MOUNT + "Data_PSP/Missions/M01/Mission.stf__unpacked/Data_PSP/Surfaces.INP") == \
        "data_psp/surfaces.inp"
    assert copies.scope(MOUNT + "Data_PSP/Missions/M01/Mission.stf", p.profile) == "M01 Mission"
    assert copies.scope(MOUNT + "Data_PSP/StaticData.STF") == "StaticData (global)"
    s = copies.summary(p, "Data_PSP/Surfaces.INP")
    where = sorted((c["where"], c["scope"]) for c in s["copies"])
    assert where == [("pak", "MAIN.PAK (missions without their own copy)"), ("stf", "M01 Mission")]
    assert s["edited"] == 0
    # write the new content into every copy; the mission STF keeps the PFEJ layout and gzip header
    res = copies.sync(p, "data_psp/surfaces.inp", _inp(b"SYNC"), source_original=_inp(b"pak"))
    assert sorted(r["result"] for r in res) == ["written", "written"]
    m = (p.working / MOUNT / "Data_PSP" / "Missions" / "M01" / "Mission.stf").read_bytes()
    assert m.startswith(stf.gzip_header(files["Data_PSP\\Missions\\M01\\Mission.stf"])[0])
    assert stf.layout_of(stf._payload(m)) == "head272"
    assert stf.extract(m, "Data_PSP\\Surfaces.INP") == _inp(b"SYNC")
    assert (p.working / MOUNT / "Data_PSP" / "Surfaces.INP").read_bytes() == _inp(b"SYNC")


def test_copies_pf1_paths_unchanged():
    pak_mount = "PSP_GAME/USRDIR/ALL.PAK__unpacked/"
    assert copies.logical(pak_mount + "Data/Weapons/Weapons.inp") == "data/weapons/weapons.inp"
    assert copies.logical("PSP_GAME/SYSDIR/EBOOT.BIN") is None
    assert copies.scope(pak_mount + "Data/missionspp/City02/Mission.stf") == "City02 Mission"
    assert copies.scope(pak_mount + "Data/missionspp/City02/Mission.stf", profile.get("pf1-usa")) == "City02 Mission"
    # PFEJ paths are not mission bundles under the PF1 profile
    assert copies.scope(MOUNT + "Data_PSP/Missions/M01/Mission.stf", profile.get("pf1-usa")) == "Mission"


# --- web -------------------------------------------------------------------------------------

def test_web_capabilities(tmp_path):
    from fastapi.testclient import TestClient
    from web.server import app, STATE
    c = TestClient(app)
    saved = STATE["project"]
    try:
        STATE["project"] = None
        j = c.get("/capabilities").json()
        assert j["open"] is False and j["capabilities"] == []
        assert c.get("/profile").status_code == 409
        src, _f, _b = _pfej_game(tmp_path, disc_id="UCUS98703")
        STATE["project"] = Project.open(str(src), str(tmp_path / "p"))
        j = c.get("/capabilities").json()
        assert j["open"] and j["profile"] == "pfej-usa" and j["game"] == "pfej"
        assert "text" in j["capabilities"] and "tweaks" not in j["capabilities"]
        pr = c.get("/profile").json()
        assert pr["key"] == "pfej-usa" and pr["disc_id"] == "UCUS98703" and pr["paks"] == [MAIN]
        g = tmp_path / "pf1.iso"
        make_game_iso(g, {"Data\\a": b"a"}, extra={"/PSP_GAME/PARAM.SFO": make_sfo("UCUS98640")})
        STATE["project"] = Project.open(str(g), str(tmp_path / "p1"))
        j = c.get("/capabilities").json()
        assert j["profile"] == "pf1-usa" and {"tweaks", "vehicles", "weapons", "missions.edit"} <= set(j["capabilities"])
    finally:
        STATE["project"] = saved


# --- CLI -------------------------------------------------------------------------------------

def test_cli_pfej_cmds(tmp_path, capsys):
    from pftool import pfej_cmds
    src, files, _ = _pfej_game(tmp_path, disc_id="UCET00965")
    assert pfej_cmds.main(["profile", str(src)]) == 0
    assert capsys.readouterr().out.startswith("pfej-review")
    p = Project.open(str(src), str(tmp_path / "p"))
    assert pfej_cmds.main(["profile", str(p.root), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["profile"]["key"] == "pfej-review"
    s = tmp_path / "Mission.stf"
    s.write_bytes(files["Data_PSP\\Missions\\M01\\Mission.stf"])
    assert pfej_cmds.main(["stf-ls", str(s), "--json"]) == 0
    j = json.loads(capsys.readouterr().out)
    assert j["layout"] == "head272" and j["wrapper"] == "gzip" and j["count"] == 2
    assert pfej_cmds.main(["stf-unpack", str(s), str(tmp_path / "d")]) == 0
    (tmp_path / "d" / "Data_PSP" / "Surfaces.INP").write_bytes(b"CLI")
    (tmp_path / "d" / "Data_PSP" / "Extra.bin").write_bytes(b"EXTRA")
    assert pfej_cmds.main(["stf-pack", str(s), str(tmp_path / "d"), str(tmp_path / "o.stf"), "--add-new", "--raw"]) == 0
    o = (tmp_path / "o.stf").read_bytes()
    assert o[:4] == b"FuTS" and stf.extract(o, "Data_PSP/Surfaces.INP") == b"CLI"
    assert stf.extract(o, "Data_PSP/Extra.bin") == b"EXTRA"
    capsys.readouterr()
    assert pfej_cmds.main(["stf-pack", str(s), str(tmp_path / "d"), str(tmp_path / "o2.stf"),
                           "--remove", "data_psp/surfaces.inp", "--remove", r"Data_PSP\NotThere.bin"]) == 0
    assert "(1 replaced, 0 added, 1 removed)" in capsys.readouterr().out
    assert [f["name"] for f in stf.list_files((tmp_path / "o2.stf").read_bytes())] == \
        [r"Data_PSP\Missions\M01\M01.MSDPSP"]
    assert pfej_cmds.main(["stf-convert", str(s), str(tmp_path / "t.stf"), "--to", "tail276", "--gzip"]) == 0
    t = (tmp_path / "t.stf").read_bytes()
    assert t[:2] == b"\x1f\x8b" and stf.layout_of(stf._payload(t)) == "tail276"
    capsys.readouterr()


# --- corpus (optional) -----------------------------------------------------------------------

def _corpus_stf():
    root = os.environ.get("PFEJ_DATA")
    if not root:
        return []
    out = []
    base = os.path.join(root, "pak")
    if not os.path.isdir(base):
        return []
    for key in sorted(os.listdir(base)):
        for dp, dirs, fs in os.walk(os.path.join(base, key)):
            dirs[:] = [d for d in dirs if "__unpacked" not in d.lower()]
            out += [os.path.join(dp, f) for f in fs if f.lower().endswith(".stf")]
    return sorted(out)


@pytest.mark.skipif(not _corpus_stf(), reason="set PFEJ_DATA to unpacked PFEJ data ($PFEJ_DATA/pak/<key>/...)")
def test_corpus_stf_round_trip():
    n = 0
    for f in _corpus_stf():
        with open(f, "rb") as fh:
            raw = fh.read()
        m = stf.parse(raw)
        p = stf._payload(raw)
        assert stf.build_payload(m) == p, f
        if m["gzip_header"] is None:
            assert stf.repack(raw) == raw, f
        else:
            r = stf.repack(raw)
            assert r.startswith(m["gzip_header"]) and stf._payload(r) == p, f
        assert [x["name"] for x in stf.list_files(raw)] == [r["name"] for r in m["records"]]
        n += 1
    assert n
