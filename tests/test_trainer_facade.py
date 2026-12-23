from pftrainer.backend import MockBackend
from pftrainer import addrmap as A
from pftrainer.trainer import Trainer

def _seed(be, base=0x08804000):
    arr, obj = 0x09000000, 0x09100000
    be.write_u32(base + A.PLAYER_POOL, arr)
    be.write_u32(arr + 44, obj)
    be.write_f32(obj + A.HEALTH, 50.0)
    return obj

def test_calibrate_and_state():
    be = MockBackend(); obj = _seed(be)
    t = Trainer(be); assert t.calibrate() == 0x08804000
    assert round(t.state()["health"], 1) == 50.0

def test_set_health_writes_live():
    be = MockBackend(); obj = _seed(be)
    t = Trainer(be); t.calibrate()
    t.set_health(999.0)
    assert round(be.read_f32(obj + A.HEALTH), 1) == 999.0

def test_god_reapplies_on_tick():
    be = MockBackend(); obj = _seed(be)
    t = Trainer(be); t.calibrate()
    t.god(True)
    be.write_f32(obj + A.HEALTH, 1.0)
    t.tick()
    assert be.read_f32(obj + A.HEALTH) > 1.0

def test_write_refused_without_calibration():
    be = MockBackend(); _seed(be)
    t = Trainer(be)
    try:
        t.set_health(10.0)
        assert False, "should refuse"
    except RuntimeError:
        pass

def test_freecam_patches_and_restores():
    be = MockBackend(); _seed(be)
    base = 0x08804000
    be.write_bytes(base + A.CAM_WRITER, b"\x11\x22\x33\x44")   # pretend instruction
    t = Trainer(be); t.calibrate()
    t.freecam(True)
    assert be.read_bytes(base + A.CAM_WRITER, 4) == b"\x00\x00\x00\x00"
    t.freecam(False)
    assert be.read_bytes(base + A.CAM_WRITER, 4) == b"\x11\x22\x33\x44"

def test_god_reresolves_player_each_tick():
    be = MockBackend(); base = 0x08804000
    arr, obj1, obj2 = 0x09000000, 0x09100000, 0x09300000
    be.write_u32(base + A.PLAYER_POOL, arr); be.write_u32(arr + 44, obj1)
    be.write_f32(obj1 + A.HEALTH, 50.0)
    t = Trainer(be); t.calibrate(); t.god(True)
    be.write_u32(arr + 44, obj2)              # pool re-points (level reload)
    be.write_f32(obj2 + A.HEALTH, 1.0)
    t.tick()
    assert be.read_f32(obj2 + A.HEALTH) > 1.0  # god applied to NEW obj, not stale obj1

def test_set_skin_refused_without_calibration():
    import pytest
    be = MockBackend(); _seed(be)
    t = Trainer(be)
    with pytest.raises(RuntimeError):
        t.set_skin(3)

def test_disconnect_cleanup_restores_and_clears():
    be = MockBackend(); _seed(be); base = 0x08804000
    be.write_bytes(base + A.CAM_WRITER, b"\x11\x22\x33\x44")
    t = Trainer(be); t.calibrate()
    t.freecam(True); t.god(True)
    t.disconnect_cleanup()
    assert be.read_bytes(base + A.CAM_WRITER, 4) == b"\x11\x22\x33\x44"
    assert t._god is False
