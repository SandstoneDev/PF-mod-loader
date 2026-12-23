"""Where to install mods, found without asking (pflib.stickfind). Temporary folders only."""
from pathlib import Path

from pflib import stickfind as sf


def _memstick(root, ini=True):
    (root / "PSP" / "SYSTEM").mkdir(parents=True)
    if ini:
        (root / "PSP" / "SYSTEM" / "ppsspp.ini").write_bytes(b"[General]\n")
    return root


def test_portable_installed_txt_and_documents(tmp_path):
    docs = tmp_path / "Documents"
    portable = tmp_path / "ppsspp_portable"
    _memstick(portable / "memstick")
    installed = tmp_path / "ppsspp_installed"
    installed.mkdir()
    (installed / "installed.txt").write_text("")                 # empty: Documents/PPSSPP
    custom = tmp_path / "ppsspp_custom"
    custom.mkdir()
    target = _memstick(tmp_path / "elsewhere", ini=False)
    (custom / "installed.txt").write_text(str(target) + "\n", encoding="utf-8-sig")
    _memstick(docs / "PPSSPP")
    assert sf.memstick_of(portable, docs) == portable / "memstick"
    assert sf.memstick_of(installed, docs) == docs / "PPSSPP"
    assert sf.memstick_of(custom, docs) == target
    places = sf.find_places(exe_dirs=[portable, installed, custom], documents=docs, drives=[], running_dirs=[])
    assert [p["root"] for p in places] == [str(portable / "memstick"), str(docs / "PPSSPP"), str(target)]
    assert [p["evidence"] for p in places] == ["PSP/SYSTEM/ppsspp.ini", "PSP/SYSTEM/ppsspp.ini", "PSP folder"]
    assert all(p["kind"] == "ppsspp" for p in places)


def test_missing_memstick_is_skipped_and_cards_listed(tmp_path):
    exe = tmp_path / "emu"
    exe.mkdir()                                                   # no memstick folder yet
    card = tmp_path / "card"
    (card / "PSP" / "GAME").mkdir(parents=True)
    usb = tmp_path / "usb"
    usb.mkdir()                                                   # removable, but no PSP folder
    places = sf.find_places(exe_dirs=[exe], documents=tmp_path / "nodocs", drives=[card, usb], running_dirs=[])
    assert places == [{"kind": "psp", "source": "card", "root": str(card), "label": "PSP memory stick: %s" % card,
                       "evidence": "PSP folder"}]


def test_order_own_ppsspp_then_cards_then_running(tmp_path):
    docs = tmp_path / "Documents"
    _memstick(docs / "PPSSPP")
    other = tmp_path / "otherproject" / "work" / "emulator"      # a test copy found only because it runs
    _memstick(other / "memstick")
    card = tmp_path / "card"
    (card / "PSP").mkdir(parents=True)
    places = sf.find_places(exe_dirs=[], documents=docs, drives=[card], running_dirs=[other, docs])
    assert [(p["source"], p["root"]) for p in places] == [
        ("documents", str(docs / "PPSSPP")), ("card", str(card)), ("running", str(other / "memstick"))]
    assert places[2]["label"].startswith("PPSSPP running from ")


def test_program_files_scan_only_looks_at_ppsspp_folders(tmp_path):
    pf = tmp_path / "Program Files"
    (pf / "PPSSPP").mkdir(parents=True)
    (pf / "PPSSPP" / "PPSSPPWindows64.exe").write_bytes(b"MZ")
    (pf / "Other").mkdir()
    (pf / "Other" / "PPSSPPWindows64.exe").write_bytes(b"MZ")     # not named like PPSSPP: not scanned
    assert sf.installed_ppsspp_dirs([pf]) == [pf / "PPSSPP"]


def test_real_search_is_read_only_and_well_formed():
    for p in sf.find_places():
        assert p["kind"] in ("ppsspp", "psp") and Path(p["root"]).is_dir() and p["label"]
