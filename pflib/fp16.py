"""Custom 16-bit float used by Pursuit Force compressed .anp keyframes.

Layout: sign b15 | 6-bit exponent b9-14 (bias +96) | 9-bit mantissa b0-8.
0x0000 decodes to 0.0 by special case (otherwise exponent would be +96).
"""
import struct


def fp16_to_f32(h: int) -> float:
    h &= 0xFFFF
    if h == 0:
        return 0.0
    bits = ((h & 0x8000) >> 15 << 31) | ((((h & 0x7E00) >> 9) + 96) << 23) | ((h & 0x1FF) << 14)
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def f32_to_fp16(f: float) -> int:
    """Inverse of fp16_to_f32 for representable values (round-trip helper)."""
    if f == 0.0:
        return 0x0000
    bits = struct.unpack("<I", struct.pack("<f", f))[0]
    sign = (bits >> 31) & 1
    exp = ((bits >> 23) & 0xFF) - 96            # undo +96 bias
    mant = (bits >> 14) & 0x1FF
    if exp < 0 or exp > 0x3F:
        raise ValueError(f"value {f} not representable in PF fp16 (exp {exp})")
    return (sign << 15) | (exp << 9) | mant
