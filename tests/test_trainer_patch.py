from pftrainer.backend import MockBackend
from pftrainer.patch import CodePatch

def test_apply_then_restore_is_byte_exact():
    be = MockBackend()
    be.write_bytes(0x08900000, b"\x01\x02\x03\x04")
    p = CodePatch(0x08900000, 4)
    p.apply(be, b"\x00\x00\x00\x00")               # NOP
    assert be.read_bytes(0x08900000, 4) == b"\x00\x00\x00\x00"
    assert p.applied
    p.restore(be)
    assert be.read_bytes(0x08900000, 4) == b"\x01\x02\x03\x04"
    assert not p.applied

def test_restore_without_apply_is_noop():
    be = MockBackend()
    be.write_bytes(0x08900000, b"\xAA\xBB")
    p = CodePatch(0x08900000, 2)
    p.restore(be)                                   # nothing saved yet
    assert be.read_bytes(0x08900000, 2) == b"\xAA\xBB"
