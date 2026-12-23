from pflib import uitext, textdat
import pytest


def _mk(text_dir, prefix, lang, strings):
    (text_dir / f"{prefix}_{lang}.dat").write_bytes(textdat.build(strings))


def test_group_partitions_and_ignores_junk():
    names = ["FEC_EN.dat", "FEC_FR.dat", "G1_EN.dat", "M10_SP.dat",
             "readme.txt", "FEC_XX.dat", "Common.dat"]
    g = uitext.group(names)
    assert g["FEC"] == {"EN": "FEC_EN.dat", "FR": "FEC_FR.dat"}
    assert g["G1"] == {"EN": "G1_EN.dat"}
    assert g["M10"] == {"SP": "M10_SP.dat"}
    assert "readme.txt" not in g and "FEC_XX.dat" not in str(g) and "Common" not in g


def test_group_accepts_paths_and_lowercase_lang():
    g = uitext.group(["x/y/Data/Text/FEC_en.dat"])
    assert g["FEC"] == {"EN": "FEC_en.dat"}   # key uppercased, filename kept verbatim


def test_category():
    assert uitext.category("FEC") == "Frontend Common"
    assert uitext.category("FE") == "Frontend"
    assert uitext.category("CS") == "Case Select"
    assert uitext.category("G3") == "Gang / game-mode"
    assert uitext.category("M10") == "Mission 10"
    assert uitext.category("Zoo") == "Other"


def test_sort_key_orders_naturally():
    prefixes = ["M10", "M2", "G2", "FEC", "G1", "FE", "CS"]
    ordered = sorted(prefixes, key=uitext.sort_key)
    assert ordered == ["FEC", "FE", "CS", "G1", "G2", "M2", "M10"]


def test_list_groups(tmp_path):
    _mk(tmp_path, "FEC", "EN", ["FIRE", "BRAKE", "SIREN"])
    _mk(tmp_path, "FEC", "FR", ["FEU", "FREIN", "SIRENE"])
    _mk(tmp_path, "M2", "EN", ["a"])
    (tmp_path / "junk.txt").write_text("x")
    groups = uitext.list_groups(tmp_path)
    assert [g["prefix"] for g in groups] == ["FEC", "M2"]   # sort_key order
    fec = groups[0]
    assert fec["category"] == "Frontend Common"
    assert fec["langs"] == ["EN", "FR"]
    assert fec["count"] == 3        # from EN file


def test_load_grid(tmp_path):
    _mk(tmp_path, "FEC", "EN", ["FIRE", "BRAKE"])
    _mk(tmp_path, "FEC", "FR", ["FEU"])          # shorter -> ragged
    grid = uitext.load_grid(tmp_path, "FEC")
    assert grid["langs"] == ["EN", "FR"]
    assert grid["counts"] == {"EN": 2, "FR": 1}
    assert grid["rows"] == [["FIRE", "FEU"], ["BRAKE", None]]
    assert grid["rels"]["EN"] == "FEC_EN.dat"


def test_load_grid_unknown_prefix(tmp_path):
    _mk(tmp_path, "FEC", "EN", ["x"])
    with pytest.raises(KeyError):
        uitext.load_grid(tmp_path, "NOPE")


def test_build_lang_roundtrip_and_count_lock(tmp_path):
    _mk(tmp_path, "FEC", "EN", ["FIRE", "BRAKE"])
    _mk(tmp_path, "FEC", "FR", ["FEU", "FREIN"])
    name, out = uitext.build_lang(tmp_path, "FEC", "FR", ["FEU", "FREIN2"])
    assert name == "FEC_FR.dat"
    assert textdat.read(out)["strings"] == ["FEU", "FREIN2"]
    with pytest.raises(ValueError):                 # count change rejected
        uitext.build_lang(tmp_path, "FEC", "FR", ["only-one"])
