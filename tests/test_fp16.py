import struct
from pflib.fp16 import fp16_to_f32, f32_to_fp16

def test_zero():
    assert fp16_to_f32(0x0000) == 0.0

def test_one():
    # 1.0 = exponent 127 -> stored (127-96)=31=0b011111 in bits9-14, mantissa 0, sign 0
    h = (31 << 9)
    assert abs(fp16_to_f32(h) - 1.0) < 1e-6

def test_negative_half():
    # -0.5 = sign1, exp 126 -> 30 in field, mantissa 0
    h = (1 << 15) | (30 << 9)
    assert abs(fp16_to_f32(h) - (-0.5)) < 1e-6

def test_roundtrip_representable():
    for v in (0.0, 1.0, -1.0, 0.5, -0.5, 2.0, 0.25):
        assert abs(fp16_to_f32(f32_to_fp16(v)) - v) < 1e-4
