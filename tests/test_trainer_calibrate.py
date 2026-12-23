from pftrainer.backend import MockBackend
from pftrainer import addrmap as A
from pftrainer.calibrate import detect_base, probe

def test_detect_base_by_pointer_plausibility():
    be = MockBackend()
    base = 0x08804000
    be.write_u32(base + A.PLAYER_POOL, 0x09000000)   # plausible RAM ptr at the right base
    assert detect_base(be) == base

def test_detect_base_none_when_no_plausible_pointer():
    be = MockBackend()
    assert detect_base(be) is None                    # all reads 0 -> not a RAM ptr

def test_probe_returns_pos_and_health():
    be = MockBackend()
    base = 0x08804000
    arr, obj = 0x09000000, 0x09100000
    be.write_u32(base + A.PLAYER_POOL, arr)
    be.write_u32(arr + 44, obj)
    be.write_f32(obj + A.POS_X, 1.0); be.write_f32(obj + A.POS_Y, 2.0); be.write_f32(obj + A.POS_Z, 3.0)
    be.write_f32(obj + A.HEALTH, 75.0)
    info = probe(be, base)
    assert [round(c, 1) for c in info["pos"]] == [1.0, 2.0, 3.0]
    assert round(info["health"], 1) == 75.0
