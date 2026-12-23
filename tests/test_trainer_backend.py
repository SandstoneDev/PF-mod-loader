import struct
from pftrainer.backend import MockBackend

def test_u32_roundtrip():
    be = MockBackend()
    be.write_u32(0x08900000, 0xDEADBEEF)
    assert be.read_u32(0x08900000) == 0xDEADBEEF

def test_u8_u16_little_endian():
    be = MockBackend()
    be.write_u32(0x100, 0x04030201)
    assert be.read_u8(0x100) == 0x01
    assert be.read_u16(0x102) == 0x0403

def test_float_roundtrip():
    be = MockBackend()
    be.write_f32(0x200, 1.5)
    assert abs(be.read_f32(0x200) - 1.5) < 1e-6

def test_bytes_roundtrip_and_unset_is_zero():
    be = MockBackend()
    be.write_bytes(0x300, b"\xAA\xBB\xCC")
    assert be.read_bytes(0x300, 4) == b"\xAA\xBB\xCC\x00"
