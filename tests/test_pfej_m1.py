"""M1 of Pursuit Force: Extreme Justice support: .datpsp text grid, Surfaces.INP (PFEJ writer, copies),
movie subtitles .sub, web /text /surfaces /sub, CLI text-*/sub*/inp-*/surfaces-sync. Synthetic fixtures
only; the corpus test runs when PFEJ_DATA points at unpacked PFEJ data ($PFEJ_DATA/pak/<key>/...)."""
import json
import os
import struct
import time

import pytest

from pflib import copies, datpsp, inp_pfej, pspfnt, script, stf, sub, surfaces, textdat, textgrid
from pflib.project import Project
from tests.fixtures import make_game_iso
from tests.fixtures_pfej import (make_datpsp, make_game_iso_pfej, make_pspfnt, make_sfo, make_stf,
                                 make_sub)

MAIN = "PSP_GAME/USRDIR/MAIN.PAK"
MOUNT = MAIN + "__unpacked/"

# Main {Name=A, K=1} in the PFEJ byte layout, laid out by hand (see pflib.inp_pfej)
PFEJ_TINY = bytes.fromhex(
    "01bcbcbc08000000"                                   # header: flag, 0xBC filler, root at 8
    "00000000" "00000000" "1c000000" "00000000" "24000000"  # node @8: parent, next, name@28, child, values@36
    "4d61696e00bcbcbc"                                   # @28 'Main' + align
    "30000000" "3c000000" "44000000"                     # value @36: next@48, key@60, val@68
    "00000000" "48000000" "4c000000"                     # value @48: next 0, key@72, val@76
    "4e616d6500bcbcbc"                                   # @60 'Name'
    "4100bcbc" "4b00bcbc" "3100bcbc")                    # @68 'A', @72 'K', @76 '1'


def _surf_tree(rows):
    root = script.Node("Main")
    root.pairs = [[k, v] for r in rows for k, v in r]
    return root


SURF_ROWS = [[("Name", "Tarmac"), ("SidewaysFriction", "5.0f"), ("SkidSampleIndex", "13")],
             [("Name", "Water"), ("SidewaysFriction", "5.0f")]]


# --- datpsp ----------------------------------------------------------------------------------

def test_datpsp_layout_and_round_trip():
    raw = make_datpsp(["START", "", "Héllo™"])
    assert raw[:16] == struct.pack("<4I", 0, 3, 0x10, 0x1C)
    d = datpsp.read(raw)
    assert d["strings"] == ["START", "", "Héllo™"] and d["pooling"] == "none" and d["offsets"] == [0, 6, 7]
    assert datpsp.encode(d) == raw and datpsp.build(d["strings"]) == raw
    pooled = make_datpsp(["A", "B", "A"], dedup=True)
    d = datpsp.read(pooled)
    assert d["pooling"] == "dedup" and d["offsets"] == [0, 2, 0] and datpsp.encode(d) == pooled
    # 'custom' offsets (not 'none' nor 'dedup') are kept for unchanged input
    custom = struct.pack("<4I", 0, 2, 0x10, 0x18) + struct.pack("<2I", 2, 0) + "X\0Y\0".encode("utf-16-le")
    d = datpsp.read(custom)
    assert d["pooling"] == "custom" and d["strings"] == ["Y", "X"] and datpsp.encode(d) == custom
    assert datpsp.is_datpsp(raw) and not datpsp.is_datpsp(b"\0" * 8) and not datpsp.is_datpsp(textdat.build(["a"]))


def test_datpsp_rebuild():
    raw = make_datpsp(["A", "B", "A"], dedup=True)
    assert datpsp.rebuild(raw, ["A", "B", "A"]) == raw            # unchanged: same bytes
    new = datpsp.rebuild(raw, ["A", "Bee", "A"])
    assert new == make_datpsp(["A", "Bee", "A"], dedup=True)     # pooling mode kept
    with pytest.raises(ValueError):
        datpsp.rebuild(raw, ["A"])
    assert datpsp.lang_of("x/Mission1_FE_EN.DATPSP") == ("Mission1_FE", "EN")
    assert datpsp.lang_of("Common_am.datpsp") == ("Common", "AM") and datpsp.lang_of("a.datpsp") is None


# --- sub -------------------------------------------------------------------------------------

def test_sub_layout_round_trip_and_srt():
    raw = make_sub([(0.5, 2.25, 0, "Hello"), (3.0, 4.0, 2, "CREDITS\nline")])
    d = sub.read(raw)
    assert [(r["start"], r["end"], r["style"], r["text"]) for r in d["records"]] == \
        [(0.5, 2.25, 0, "Hello"), (3.0, 4.0, 2, "CREDITS\nline")]
    assert sub.encode(d) == raw and sub.rebuild(raw, d["records"]) == raw
    assert d["ptr_fill"] == (0xBCBCBCBC, 0xBCBCBCBC)
    srt = sub.to_srt(d)
    assert "00:00:00,500 --> 00:00:02,250\nHello" in srt and "{style=2}CREDITS\nline" in srt
    back = sub.from_srt(srt)
    assert back == [{"start": 0.5, "end": 2.25, "style": 0, "text": "Hello"},
                    {"start": 3.0, "end": 4.0, "style": 2, "text": "CREDITS\nline"}]
    assert sub.rebuild(raw, back) == raw
    new = sub.rebuild(raw, [{"start": 1, "end": 2, "style": 0, "text": "Hi"}])
    assert new == make_sub([(1.0, 2.0, 0, "Hi")])
    with pytest.raises(ValueError):
        sub.read(raw[:-2])


# --- INP writer ------------------------------------------------------------------------------

def test_inp_pfej_writer_layout():
    root = script.parse(PFEJ_TINY)
    assert root.name == "Main" and root.pairs == [["Name", "A"], ["K", "1"]]
    assert inp_pfej.write(root) == PFEJ_TINY
    assert inp_pfej.layout_flavor(PFEJ_TINY) == "pfej"
    assert inp_pfej.serialize_like(PFEJ_TINY, root) == PFEJ_TINY
    pf1 = script.serialize(root)
    assert inp_pfej.layout_flavor(pf1) == "pf1" and inp_pfej.serialize_like(pf1, root) == pf1
    # children, siblings and repeated strings (no pooling) parse back to the same tree
    t = script.Node("Root")
    t.pairs = [["a", "x"], ["b", "x"]]
    for n in ("C1", "C2"):
        c = script.Node(n)
        c.pairs = [["k", n]]
        c.children = [script.Node("Leaf")]
        t.children.append(c)
    data = inp_pfej.write(t)
    assert script.parse(data).to_dict() == t.to_dict()
    assert data.count(b"x\x00") == 2 and len(data) % 4 == 0


# --- surfaces --------------------------------------------------------------------------------

def test_surfaces_rows_both_games():
    pfej = inp_pfej.write(_surf_tree(SURF_ROWS))
    t = surfaces.read(pfej)
    assert t["node"] == "Main" and [s["name"] for s in t["surfaces"]] == ["Tarmac", "Water"]
    assert t["keys"] == ["Name", "SidewaysFriction", "SkidSampleIndex"]
    assert surfaces.rebuild(pfej, t["surfaces"]) == pfej
    t["surfaces"][1]["pairs"][1][1] = "2.5f"
    new = surfaces.rebuild(pfej, t["surfaces"])
    assert inp_pfej.layout_flavor(new) == "pfej" and surfaces.read(new)["surfaces"][1]["pairs"][1] == ["SidewaysFriction", "2.5f"]
    # PF1: Main/SurfaceList
    root = script.Node("Main")
    root.children = [_surf_tree(SURF_ROWS)]
    root.children[0].name = "SurfaceList"
    pf1 = script.serialize(root)
    t = surfaces.read(pf1)
    assert t["node"] == "SurfaceList" and len(t["surfaces"]) == 2 and surfaces.rebuild(pf1, t["surfaces"]) == pf1
    with pytest.raises(ValueError):
        surfaces.rebuild(pfej, [{"name": "X", "pairs": [["Grip", "1"]]}])
    assert surfaces.is_surfaces(MOUNT + "Data_PSP/Surfaces.INP") and not surfaces.is_surfaces("a/MySurfaces.inp")


# --- project fixture -------------------------------------------------------------------------

FONT_CHARS = "".join(chr(c) for c in range(0x20, 0x7F)) + "éÉ™"


def _pfej_text_game(tmp_path, disc_id="UCES00694", langs=("EN", "FR")):
    surf = inp_pfej.write(_surf_tree(SURF_ROWS))
    files = {"Data_PSP\\Surfaces.INP": surf,
             "Data_PSP\\Movies\\Intro_%s.sub" % langs[0]: make_sub([(1.0, 2.0, 0, "Go!")]),
             "Data_PSP\\StaticData.STF": make_stf({"data_psp\\fonts\\Common.pspfnt": make_pspfnt(FONT_CHARS),
                                                   "data_psp\\fonts\\Menu.pspfnt": make_pspfnt(FONT_CHARS + "Ä")},
                                                  "head272", "raw")}
    for i, m in enumerate(("Convicts01_City01", "MPRamJam_B02")):
        files["Data_PSP\\Missions\\%s\\Mission.stf" % m] = make_stf(
            {"Data_PSP\\Surfaces.INP": surf, "Data_PSP\\Missions\\%s\\M.MSDPSP" % m: b"M" * 40}, "head272", "gzip")
    for l in langs:
        files["Data_PSP\\Text\\Common_%s.DATPSP" % l] = make_datpsp(["START %s" % l, "QUIT", "QUIT"], dedup=True)
        files["Data_PSP\\Missions\\Convicts01_City01\\Text\\Mission1_%s.DATPSP" % l] = make_datpsp(["Catch %s" % l])
        files["Data_PSP\\Chains\\Act1\\Text\\Act1_%s.DATPSP" % l] = make_datpsp(["Act %s µ" % l, ""])
    src = tmp_path / "game.iso"
    make_game_iso_pfej(src, files, disc_id=disc_id)
    return src, files


def test_textgrid_pfej_project(tmp_path):
    src, files = _pfej_text_game(tmp_path)
    p = Project.open(str(src), str(tmp_path / "p"))
    assert textgrid.codec(p) == "datpsp"
    gs = textgrid.list_groups(p)
    assert [(g["category"], g["name"], g["langs"], g["count"]) for g in gs] == [
        ("Common", "Common", ["EN", "FR"], 3), ("Chains Act1", "Act1", ["EN", "FR"], 2),
        ("Mission Convicts01_City01", "Mission1", ["EN", "FR"], 1)]
    key = gs[0]["key"]
    assert key == MOUNT + "Data_PSP/Text/Common"
    g = textgrid.load_grid(p, key)
    assert g["rows"] == [["START EN", "START FR"], ["QUIT", "QUIT"], ["QUIT", "QUIT"]]
    assert g["rels"]["FR"] == MOUNT + "Data_PSP/Text/Common_FR.DATPSP" and g["counts"] == {"EN": 3, "FR": 3}
    # unchanged save: same bytes; edit: rewritten with the pooling mode kept
    rel = textgrid.save_lang(p, key, "en", ["START EN", "QUIT", "QUIT"])
    assert (p.working / rel).read_bytes() == files["Data_PSP\\Text\\Common_EN.DATPSP"]
    textgrid.save_lang(p, key, "EN", ["PRESS START", "QUIT", "QUIT"])
    assert (p.working / rel).read_bytes() == make_datpsp(["PRESS START", "QUIT", "QUIT"], dedup=True)
    with pytest.raises(ValueError):
        textgrid.build_lang(p, key, "EN", ["one"])
    with pytest.raises(KeyError):
        textgrid.build_lang(p, key, "GE", ["a", "b", "c"])
    with pytest.raises(KeyError):
        textgrid.load_grid(p, "nope")
    # fonts: characters every font draws (from StaticData.STF, cached)
    cs = textgrid.font_charset(p)
    assert set(cs["chars"]) == set(FONT_CHARS + "Äµ") and cs["from_text"] == "µ"
    assert cs["fonts"] == {"Common.pspfnt": len(FONT_CHARS), "Menu.pspfnt": len(FONT_CHARS) + 1}
    assert (p.root / textgrid.FONT_CACHE).exists() and textgrid.font_charset(p) == cs
    assert textgrid.missing_chars(["Привет é", "Ä\n"], cs) == ["П", "в", "е", "и", "р", "т"]
    # flat rows round trip
    rows = textgrid.export_rows(p)
    assert (key, 0, "EN", "PRESS START") in rows and len(rows) == 12
    written = textgrid.import_rows(p, [(gs[2]["key"], 0, "fr", "Attrapez-le"), (key, 0, "EN", "PRESS START")])
    assert written == [MOUNT + "Data_PSP/Missions/Convicts01_City01/Text/Mission1_FR.DATPSP"]
    with pytest.raises(ValueError):
        textgrid.import_rows(p, [(key, 9, "EN", "x")])
    # the edit reaches the built image
    out = tmp_path / "out.iso"
    p.build(str(out))
    from pflib import iso, pak
    iso.extract(str(out), str(tmp_path / "x"))
    blob = (tmp_path / "x" / MAIN).read_bytes()
    ents = {e["name"]: blob[e["offset"]:e["offset"] + e["size"]] for e in pak.read_index(blob)}
    assert datpsp.read(ents["Data_PSP\\Text\\Common_EN.DATPSP"])["strings"][0] == "PRESS START"
    assert ents["Data_PSP\\Text\\Common_FR.DATPSP"] == files["Data_PSP\\Text\\Common_FR.DATPSP"]


def test_textgrid_pf1_project(tmp_path):
    g = tmp_path / "pf1.iso"
    make_game_iso(g, {"Data\\Text\\FE_EN.dat": textdat.build(["Start", "Quit"]),
                      "Data\\Text\\FE_FR.dat": textdat.build(["Début", "Quitter"]),
                      "Data\\Text\\M1_EN.dat": textdat.build(["Go"])},
                  extra={"/PSP_GAME/PARAM.SFO": make_sfo("UCUS98640")})
    p = Project.open(str(g), str(tmp_path / "p"))
    assert textgrid.codec(p) == "textdat" and textgrid.font_charset(p) is None
    gs = textgrid.list_groups(p)
    assert [(x["key"], x["langs"], x["count"]) for x in gs] == [("FE", ["EN", "FR"], 2), ("M1", ["EN"], 1)]
    assert textgrid.load_grid(p, "FE")["rows"] == [["Start", "Début"], ["Quit", "Quitter"]]
    rel = textgrid.save_lang(p, "FE", "EN", ["Press start", "Quit"])
    assert textdat.read((p.working / rel).read_bytes())["strings"] == ["Press start", "Quit"]
    with pytest.raises(ValueError):
        textgrid.build_lang(p, "FE", "EN", ["Привет", "Quit"])


def test_surfaces_sync_pfej_project(tmp_path):
    src, files = _pfej_text_game(tmp_path)
    p = Project.open(str(src), str(tmp_path / "p"))
    rel = MOUNT + "Data_PSP/Surfaces.INP"
    before = (p.working / rel).read_bytes()
    t = surfaces.read(before)
    t["surfaces"][0]["pairs"][1][1] = "6.0f"
    data = surfaces.rebuild(before, t["surfaces"])
    p.replace_file(rel, data)
    res = copies.sync(p, copies.logical(rel, p.profile), data, source_original=before)
    assert sorted(r["result"] for r in res) == ["already", "written", "written"]
    for m in ("Convicts01_City01", "MPRamJam_B02"):
        blob = (p.working / MOUNT / "Data_PSP" / "Missions" / m / "Mission.stf").read_bytes()
        assert stf.extract(blob, "Data_PSP\\Surfaces.INP") == data
        assert stf.extract(blob, "Data_PSP\\Missions\\%s\\M.MSDPSP" % m) == b"M" * 40   # other members unchanged
        assert stf.layout_of(stf._payload(blob)) == "head272"


# --- web -------------------------------------------------------------------------------------

def _wait_idle(c):
    for _ in range(200):
        pr = c.get("/progress").json()
        if not pr.get("busy"):
            return pr
        time.sleep(0.05)
    raise AssertionError("background job did not finish")


def test_web_text_surfaces_sub(tmp_path):
    from fastapi.testclient import TestClient
    from web.server import app, STATE
    c = TestClient(app)
    saved = STATE["project"]
    try:
        STATE["project"] = None
        assert c.get("/text/groups").status_code == 409 and c.get("/surfaces").status_code == 409
        src, files = _pfej_text_game(tmp_path, disc_id="UCUS98703", langs=("AM", "FR"))
        p = Project.open(str(src), str(tmp_path / "p"))
        STATE["project"] = p
        j = c.get("/text/groups").json()
        assert j["codec"] == "datpsp" and j["langs"][0] == "AM" and len(j["groups"]) == 3
        key = j["groups"][0]["key"]
        g = c.get("/text/grid", params={"key": key}).json()
        assert g["langs"] == ["AM", "FR"] and g["rows"][0] == ["START AM", "START FR"]
        assert "é" in g["charset"] and g["missing"] == {"AM": [], "FR": []}
        assert c.get("/text/grid", params={"key": "nope"}).status_code == 404
        r = c.post("/text/save", json={"key": key, "lang": "AM", "strings": ["Пуск", "QUIT", "QUIT"]}).json()
        assert r["ok"] and r["missing"] == ["П", "к", "с", "у"]
        assert datpsp.read((p.working / r["rel"]).read_bytes())["strings"][0] == "Пуск"
        assert c.post("/text/save", json={"key": key, "lang": "AM", "strings": ["x"]}).status_code == 400
        # surfaces: table, save + sync in the background
        s = c.get("/surfaces").json()
        assert s["rel"] == MOUNT + "Data_PSP/Surfaces.INP" and s["copies"] == 3 and s["edited"] == 0
        assert [x["name"] for x in s["surfaces"]] == ["Tarmac", "Water"]
        s["surfaces"][1]["pairs"][1][1] = "1.5f"
        r = c.post("/surfaces/save", json={"surfaces": s["surfaces"], "sync": True}).json()
        assert r["changed"] and r["started"]
        pr = _wait_idle(c)
        assert pr.get("error") is None and sorted(x["result"] for x in pr["result"]) == ["already", "written", "written"]
        s2 = c.get("/surfaces").json()
        assert s2["edited"] == 3 and s2["surfaces"][1]["pairs"][1] == ["SidewaysFriction", "1.5f"]
        assert c.post("/surfaces/save", json={"surfaces": [{"pairs": [["Grip", "1"]]}]}).status_code == 400
        # subtitles
        m = c.get("/sub/list").json()["movies"]
        assert m == [{"movie": "Intro", "langs": ["AM"], "rels": {"AM": MOUNT + "Data_PSP/Movies/Intro_AM.sub"}}]
        rel = m[0]["rels"]["AM"]
        d = c.get("/sub", params={"rel": rel}).json()
        assert d["records"] == [{"start": 1.0, "end": 2.0, "style": 0, "text": "Go!"}]
        assert c.post("/sub/save", json={"rel": rel, "records": d["records"]}).json()["changed"] is False
        d["records"][0]["text"] = "Go go!"
        assert c.post("/sub/save", json={"rel": rel, "records": d["records"]}).json()["changed"] is True
        srt = c.get("/sub/srt", params={"rel": rel}).text
        assert "Go go!" in srt and "00:00:01,000 --> 00:00:02,000" in srt
        r = c.post("/sub/srt", json={"rel": rel, "srt": srt.replace("Go go!", "Run!")}).json()
        assert r["records"] == 1 and sub.read((p.working / rel).read_bytes())["records"][0]["text"] == "Run!"
        assert c.get("/sub", params={"rel": "../../x.sub"}).status_code == 400
        assert c.get("/sub", params={"rel": MOUNT + "Data_PSP/Surfaces.INP"}).status_code == 400
    finally:
        STATE["project"] = saved


# --- CLI -------------------------------------------------------------------------------------

def test_cli_m1(tmp_path, capsys):
    from pftool import pfej_cmds
    src, files = _pfej_text_game(tmp_path)
    proj = tmp_path / "p"
    p = Project.open(str(src), str(proj))
    tsv = tmp_path / "t.tsv"
    assert pfej_cmds.main(["text-export", str(proj), str(tsv)]) == 0
    lines = tsv.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "key\tid\tlang\ttext" and len(lines) == 13
    tsv.write_text("key\tid\tlang\ttext\n%sData_PSP/Text/Common\t0\tEN\tLine1\\nLine2\n" % MOUNT, encoding="utf-8")
    assert pfej_cmds.main(["text-import", str(proj), str(tsv)]) == 0
    got = datpsp.read((p.working / MOUNT / "Data_PSP/Text/Common_EN.DATPSP").read_bytes())["strings"]
    assert got[0] == "Line1\nLine2"
    assert pfej_cmds.main(["text-groups", str(proj)]) == 0
    assert "Mission Convicts01_City01" in capsys.readouterr().out
    # subtitles
    s = tmp_path / "a.sub"
    s.write_bytes(make_sub([(1.0, 2.0, 0, "Go!")]))
    assert pfej_cmds.main(["sub2srt", str(s), str(tmp_path / "a.srt")]) == 0
    (tmp_path / "b.srt").write_text((tmp_path / "a.srt").read_text(encoding="utf-8").replace("Go!", "Stop"), encoding="utf-8")
    assert pfej_cmds.main(["srt2sub", str(s), str(tmp_path / "b.srt"), str(tmp_path / "b.sub")]) == 0
    assert (tmp_path / "b.sub").read_bytes() == make_sub([(1.0, 2.0, 0, "Stop")])
    # inp dump / write in both layouts
    i = tmp_path / "s.inp"
    i.write_bytes(PFEJ_TINY)
    assert pfej_cmds.main(["inp-dump", str(i), str(tmp_path / "s.json")]) == 0
    assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["flavor"] == "pfej"
    assert pfej_cmds.main(["inp-write", str(tmp_path / "s.json"), str(tmp_path / "o.inp")]) == 0
    assert (tmp_path / "o.inp").read_bytes() == PFEJ_TINY
    assert pfej_cmds.main(["inp-write", str(tmp_path / "s.json"), str(tmp_path / "o1.inp"), "--flavor", "pf1"]) == 0
    assert (tmp_path / "o1.inp").read_bytes() == script.serialize(script.parse(PFEJ_TINY))
    # surfaces-sync: data PAK copy -> mission STF copies
    rel = MOUNT + "Data_PSP/Surfaces.INP"
    t = surfaces.read((p.working / rel).read_bytes())
    t["surfaces"][0]["pairs"][2][1] = "99"
    new = surfaces.rebuild((p.working / rel).read_bytes(), t["surfaces"])
    p.replace_file(rel, new)
    capsys.readouterr()
    assert pfej_cmds.main(["surfaces-sync", str(proj)]) == 0
    assert "written 2" in capsys.readouterr().out
    blob = (p.working / MOUNT / "Data_PSP/Missions/MPRamJam_B02/Mission.stf").read_bytes()
    assert stf.extract(blob, "Data_PSP\\Surfaces.INP") == new


# --- corpus (optional) -----------------------------------------------------------------------

def _corpus(suffix):
    root = os.environ.get("PFEJ_DATA")
    base = os.path.join(root, "pak") if root else None
    if not base or not os.path.isdir(base):
        return []
    out = []
    for key in sorted(os.listdir(base)):
        for dp, dirs, fs in os.walk(os.path.join(base, key)):
            dirs[:] = [d for d in dirs if "__unpacked" not in d.lower()]
            out += [os.path.join(dp, f) for f in fs if f.lower().endswith(suffix)]
    return sorted(out)


@pytest.mark.skipif(not _corpus(".datpsp"), reason="set PFEJ_DATA to unpacked PFEJ data ($PFEJ_DATA/pak/<key>/...)")
def test_corpus_text_sub_surfaces():
    n = 0
    for f in _corpus(".datpsp"):
        raw = open(f, "rb").read()
        d = datpsp.read(raw)
        assert datpsp.encode(d) == raw and datpsp.rebuild(raw, d["strings"]) == raw, f
        n += 1
    for f in _corpus(".sub"):
        raw = open(f, "rb").read()
        d = sub.read(raw)
        assert sub.encode(d) == raw and sub.rebuild(raw, d["records"]) == raw, f
        back = sub.from_srt(sub.to_srt(d))
        assert [(r["text"], r["style"]) for r in back] == [(r["text"], r["style"]) for r in d["records"]], f
        n += 1
    for f in _corpus("surfaces.inp"):
        raw = open(f, "rb").read()
        assert inp_pfej.write(script.parse(raw)) == raw and surfaces.rebuild(raw, surfaces.read(raw)["surfaces"]) == raw, f
        n += 1
    assert n
