import struct
import pytest
from pflib import datstats


def test_detect():
    assert datstats.detect("Data/Frontend/VehicleSelect/VehicleStats.dat")["kind"] == "records"
    assert datstats.detect("x/Results.dat")["kind"] == "columns"
    assert datstats.detect("x/Unknown.dat") is None


def test_vehiclestats_roundtrip():
    data = bytearray(58 * 16)
    struct.pack_into("<4f", data, 0, 0.8, 0.96, 0.66, 0.58)        # record 0
    struct.pack_into("<4f", data, 16 * 52, 1.0, 0.95, 0.79, 0.62)  # record 52
    p = datstats.parse(bytes(data), "VehicleStats.dat")
    assert p["kind"] == "records" and len(p["rows"]) == 58 and len(p["fields"]) == 4
    assert p["rows"][0] == [0.8, 0.96, 0.66, 0.58]
    rows = p["rows"]
    rows[0] = [0.1, 0.2, 0.3, 0.4]
    out = datstats.pack(bytes(data), "VehicleStats.dat", rows=rows)
    assert len(out) == len(data)
    assert datstats.parse(out, "VehicleStats.dat")["rows"][0] == [0.1, 0.2, 0.3, 0.4]


def test_results_columns_roundtrip():
    data = bytearray(248)
    struct.pack_into("<i", data, 0, 5000)        # gold[0]
    struct.pack_into("<i", data, 124, 2000)      # silver[0]
    p = datstats.parse(bytes(data), "Results.dat")
    assert p["kind"] == "columns" and len(p["cols"]) == 2
    assert p["cols"][0]["values"][0] == 5000 and p["cols"][1]["values"][0] == 2000
    cols = [p["cols"][0]["values"], p["cols"][1]["values"]]
    cols[0][0] = 9999
    out = datstats.pack(bytes(data), "Results.dat", cols=cols)
    assert len(out) == 248
    assert datstats.parse(out, "Results.dat")["cols"][0]["values"][0] == 9999


def test_unknown_raises():
    with pytest.raises(ValueError):
        datstats.parse(b"\x00" * 32, "Mystery.dat")


def _lb_rec(a, b, score, name):
    return struct.pack("<III", a, b, score) + name.encode("latin-1").ljust(8, b"\x00")


def test_leaderboard_typed_fields_roundtrip():
    data = _lb_rec(0x08130000, 5, 9110, "Jon") + _lb_rec(1, 0, 0, "")
    p = datstats.parse(data, "LeaderBoard.dat")
    assert p["kind"] == "records"
    assert p["fields"] == ["Config A", "Config B", "Score", "Name"]
    assert p["types"] == ["num", "num", "num", "str"]
    assert p["rows"][0] == [0x08130000, 5, 9110, "Jon"]
    assert p["rows"][1] == [1, 0, 0, ""]
    # unchanged repack is byte-identical (count is locked to schema; only 2 of 558 here)
    assert datstats.pack(data, "LeaderBoard.dat", rows=p["rows"])[: len(data)] == data
    # edit name + score, repack, reparse
    rows = [[0x08130000, 5, 9999, "Neo"], [1, 0, 0, ""]]
    out = datstats.pack(data, "LeaderBoard.dat", rows=rows)
    assert len(out) == len(data)
    p2 = datstats.parse(out, "LeaderBoard.dat")
    assert p2["rows"][0] == [0x08130000, 5, 9999, "Neo"]


def test_leaderboard_name_field_is_fixed_8_bytes():
    z = _lb_rec(1, 0, 0, "")
    # an 8-char name fills the whole field, NO terminator (real file has "Martin H")
    assert datstats.pack(z, "LeaderBoard.dat", rows=[[1, 0, 0, "Martin H"]])[12:20] == b"Martin H"
    # longer than 8 is truncated to 8
    assert datstats.pack(z, "LeaderBoard.dat", rows=[[1, 0, 0, "TOOLONGNAME"]])[12:20] == b"TOOLONGN"
    # a short name is NUL-terminated and round-trips
    o = datstats.pack(z, "LeaderBoard.dat", rows=[[1, 0, 0, "Neo"]])
    assert o[12:15] == b"Neo" and o[15] == 0
    assert datstats.parse(o, "LeaderBoard.dat")["rows"][0][3] == "Neo"


def test_records_types_default_num_for_vehiclestats():
    p = datstats.parse(bytes(58 * 16), "VehicleStats.dat")
    assert p["types"] == ["num", "num", "num", "num"]
