"""
pflib.pob — Pursuit Force .pob destructible-prop physics (+ embedded .pspp3d model).

A .pob = serialized rigid-body wrapper + an inline .pspp3d model. The physics
scalars sit at fixed offsets relative to BASE = u32 @ +0x54 (the embedded model
offset). All are little-endian float32; editing them is byte-safe (same length).

Layout (relative to BASE):
  -0x40 f32 mass        -0x3C f32 inverse-mass (=1/mass)
  -0x2C f32 / -0x28 f32  linear/angular damping
  -0x18 f32 friction    -0x14 f32 restitution
  -0x10/-0x0C/-0x08 f32  OBB half-extent X/Y/Z
Wrapper: type_id u32 @ +0x44, header-size u32 @ +0x50 (==0x70 sniff).
The model is decoded separately by pflib.model (embedded .pspp3d at BASE).
"""
import struct

_OFF = {"mass": -0x40, "inv_mass": -0x3C, "damping_lin": -0x2C, "damping_ang": -0x28,
        "friction": -0x18, "restitution": -0x14, "bbox_x": -0x10, "bbox_y": -0x0C, "bbox_z": -0x08}


def is_pob(data: bytes) -> bool:
    if len(data) < 0x58:
        return False
    try:
        return struct.unpack_from("<I", data, 0x50)[0] == 0x70
    except struct.error:
        return False


def _base(data):
    base = struct.unpack_from("<I", data, 0x54)[0]
    if not (0x60 <= base < len(data)):
        raise ValueError("bad .pob model base offset")
    return base


def parse(data: bytes) -> dict:
    if not is_pob(data):
        raise ValueError("not a .pob (header-size != 0x70)")
    base = _base(data)
    type_id = struct.unpack_from("<I", data, 0x44)[0]

    def f(off):
        return round(struct.unpack_from("<f", data, base + off)[0], 5)

    return {
        "base": base, "type_id": type_id, "model_offset": base,
        "mass": f(_OFF["mass"]), "inv_mass": f(_OFF["inv_mass"]),
        "damping": [f(_OFF["damping_lin"]), f(_OFF["damping_ang"])],
        "friction": f(_OFF["friction"]), "restitution": f(_OFF["restitution"]),
        "bbox": [f(_OFF["bbox_x"]), f(_OFF["bbox_y"]), f(_OFF["bbox_z"])],
    }


def pack(data: bytes, fields: dict) -> bytes:
    """Patch physics fields in place (same length). mass auto-syncs inverse-mass."""
    if not is_pob(data):
        raise ValueError("not a .pob")
    base = _base(data)
    buf = bytearray(data)

    def setf(off, val):
        struct.pack_into("<f", buf, base + off, float(val))

    if "mass" in fields and fields["mass"] is not None:
        m = float(fields["mass"])
        setf(_OFF["mass"], m)
        setf(_OFF["inv_mass"], (1.0 / m) if m else 0.0)
    if "friction" in fields and fields["friction"] is not None:
        setf(_OFF["friction"], fields["friction"])
    if "restitution" in fields and fields["restitution"] is not None:
        setf(_OFF["restitution"], fields["restitution"])
    bb = fields.get("bbox")
    if bb:
        setf(_OFF["bbox_x"], bb[0]); setf(_OFF["bbox_y"], bb[1]); setf(_OFF["bbox_z"], bb[2])
    dp = fields.get("damping")
    if dp:
        setf(_OFF["damping_lin"], dp[0]); setf(_OFF["damping_ang"], dp[1])
    return bytes(buf)
