"""pflib.handling on a synthetic four-wheel object image (no game bytes)."""
import os
import struct

import pytest

from pflib import handling as h

RB = 0xC00


def synthetic(kind=1, mass=1000.0):
    d = bytearray(0x1000)
    struct.pack_into("<III", d, 0, 0xB0, 0x900, 0xA00)   # Vehicle_Main, model, third object
    m = h.MAIN
    struct.pack_into("<II", d, m, 0, kind)                 # id 0, kind
    struct.pack_into("<I", d, m + h.RB_PTR, RB)
    struct.pack_into("<f", d, m + 0x1C, 1.0)
    for name, val in (("grip_lat_road", 1.155), ("grip_scale", 1.0), ("omega_max", 837.758), ("omega_idle", 104.72),
                      ("spin_free", 900.0), ("spin_gear", 600.0), ("final_drive", 2.8), ("max_steer", 0.4189)):
        struct.pack_into("<f", d, m + h.FIELDS[name][0], val)
    struct.pack_into("<f", d, m + h.OMEGA_INV, 1 / 837.758)
    gears = [-3.9, 0.0, 2.7, 2.3, 1.8, 1.45, 1.16]
    for i, g in enumerate(gears):
        struct.pack_into("<f", d, m + h.GEARS + 4 * i, g)
        struct.pack_into("<f", d, m + h.UP + 4 * i, [0, 0, .84, .86, .89, .9, .95][i])
    struct.pack_into("<I", d, m + h.GEAR_COUNT, len(gears))
    for i in range(4):
        w = m + h.WHEEL + h.WHEEL_STEP * i
        struct.pack_into("<f", d, w + h.R_EFF, 0.3354)
        struct.pack_into("<f", d, w + 0x80, 3.0)
        s = m + h.SUSP + h.SUSP_STEP * i
        struct.pack_into("<fff", d, s + 0x60, 25000.0, 2500.0, 0.2)
        struct.pack_into("<f", d, s + h.PRELOAD, mass * 9.81 / 4)
    struct.pack_into("<ff", d, RB + h.RB_MASS, mass, 1 / mass)
    for o in h.RB_INV_INERTIA:
        struct.pack_into("<f", d, RB + o, 0.001)
    return bytes(d)


def test_read_and_vmax():
    f = h.read(synthetic())
    assert f["editable"] and f["gear_count"] == 7 and f["mass"] == 1000.0
    assert abs(f["vmax"] - 837.758 * 0.3354 / (2.8 * 1.16)) < 1e-3


def test_runtime_check_matches_provider_rules():
    d = bytearray(synthetic())
    assert h.check(bytes(d))
    struct.pack_into("<I", d, 4, len(d) + 16)
    assert not h.check(bytes(d))
    d = bytearray(synthetic()); d[0xB4] = 2
    assert not h.check(bytes(d))
    assert not h.check(synthetic()[:0x800])


def test_coupled_edits():
    src = synthetic()
    out = h.edit(src, {"omega_max": 1000.0, "mass": 1500.0, "final_drive": 2.0})
    f = h.read(out)
    assert len(out) == len(src) and f["omega_max"] == 1000.0 and f["final_drive"] == 2.0
    assert abs(struct.unpack_from("<f", out, h.MAIN + h.OMEGA_INV)[0] - 0.001) < 1e-9
    assert abs(struct.unpack_from("<f", out, RB + h.RB_INV_MASS)[0] - 1 / 1500) < 1e-9
    assert abs(struct.unpack_from("<f", out, RB + 0x50)[0] - 0.001 * 1000 / 1500) < 1e-9
    assert abs(sum(f["preload"]) - 1500 * 9.81) < 0.1
    assert abs(f["vmax"] - 1000.0 * 0.3354 / (2.0 * 1.16)) < 1e-3


def test_lists_and_scale():
    out = h.edit(synthetic(), {"brake": [4, 4, 5, 5], "shift_up": [0, 0, .84, .86, .89, .8, .95]}, {"spin_gear": 2})
    f = h.read(out)
    assert f["brake"] == [4, 4, 5, 5] and abs(f["shift_up"][5] - 0.8) < 1e-6 and f["spin_gear"] == 1200.0


def test_refusals():
    with pytest.raises(ValueError):
        h.edit(synthetic(kind=3), {"final_drive": 2.0})       # bike: other layout
    with pytest.raises(ValueError):
        h.edit(synthetic(), {"gears": [1.0, 2.0]})             # wrong gear count
    with pytest.raises(ValueError):
        h.edit(synthetic(), {"shift_up": [0, 0, 1.5, 1, 1, 1, 1]})
    with pytest.raises(ValueError):
        h.edit(synthetic(), {"omega_max": 0})
    with pytest.raises(KeyError):
        h.edit(synthetic(), {"turbo": 2})
    bad = bytearray(synthetic())
    struct.pack_into("<f", bad, h.MAIN + h.SUSP + h.PRELOAD, 1.0)  # preloads no longer match the mass
    with pytest.raises(ValueError):
        h.read(bytes(bad))


def test_package(tmp_path):
    data = h.edit(synthetic(), {"final_drive": 2.0})
    ini = h.package(data, "Pursuit", str(tmp_path), "my-handling", author="me")
    f = tmp_path / "my-handling" / "files" / "data" / "vehicles" / "pursuit.psppve"
    assert f.read_bytes() == data
    assert ini.startswith("PFMOD 1\nid=my-handling\n")
    assert "resource=data/vehicles/pursuit.psppve|files/data/vehicles/pursuit.psppve|%d|%08x\n" % (len(data), h.fnv1a(data)) in ini
    assert (tmp_path / "my-handling" / "mod.ini").read_text() == ini


def test_cli_show_and_make(tmp_path, capsys):
    src = tmp_path / "Pursuit.psppve"
    src.write_bytes(synthetic())
    assert h.main(["show", "--file", str(src)]) == 0
    assert "vmax" in capsys.readouterr().out
    assert h.main(["make", "--file", str(src), "--out", str(tmp_path), "--id", "fast", "--set", "final_drive=2.0",
                   "--scale", "spin_gear=1.5", "--set", "brake=4,4,5,5"]) == 0
    out = capsys.readouterr().out
    assert "vmax 86.5" in out and "resource=data/vehicles/pursuit.psppve" in out
    f = h.read((tmp_path / "fast" / "files" / "data" / "vehicles" / "pursuit.psppve").read_bytes())
    assert f["final_drive"] == 2.0 and f["spin_gear"] == 900.0 and f["brake"] == [4, 4, 5, 5]
    assert os.path.exists(tmp_path / "fast" / "mod.ini")
