from pftrainer.backend import MockBackend
from pftrainer.freeze import FreezeManager

def test_step_reapplies_frozen_values():
    be = MockBackend()
    fm = FreezeManager()
    fm.set_f32(0x09000000, 100.0)
    fm.set_u32(0x09000004, 7)
    be.write_f32(0x09000000, 5.0)        # game overwrote it
    be.write_u32(0x09000004, 0)
    fm.step(be)                           # re-apply
    assert be.read_f32(0x09000000) == 100.0
    assert be.read_u32(0x09000004) == 7

def test_clear_stops_reapply():
    be = MockBackend()
    fm = FreezeManager()
    fm.set_f32(0x09000000, 100.0)
    fm.clear(0x09000000)
    be.write_f32(0x09000000, 5.0)
    fm.step(be)
    assert be.read_f32(0x09000000) == 5.0

def test_keys_lists_frozen_addresses():
    fm = FreezeManager()
    fm.set_f32(0x1, 1.0); fm.set_u32(0x2, 2)
    assert set(fm.keys()) == {0x1, 0x2}
