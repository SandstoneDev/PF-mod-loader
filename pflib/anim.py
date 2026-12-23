"""Parser + sampler for Pursuit Force .anp skeletal animation.

A clip is an array of channels; a channel (≈ one bone) is a keyframe stream.
Offsets are file-relative from the start of the blob.
"""
import struct, math
from .fp16 import fp16_to_f32

_u32 = lambda d, o: struct.unpack_from("<I", d, o)[0]
_f32 = lambda d, o: struct.unpack_from("<f", d, o)[0]


def _animated_kf(d, o):
    q = struct.unpack_from("<4f", d, o)
    t = struct.unpack_from("<3f", d, o + 16)
    tm = _f32(d, o + 28)
    return {"quat": list(q), "trans": list(t), "time": tm}


def _compressed_kf(d, o):
    vals = [fp16_to_f32(struct.unpack_from("<H", d, o + 2 * i)[0]) for i in range(8)]
    return {"quat": vals[0:4], "trans": vals[4:7], "time": vals[7]}


def parse(data: bytes) -> list:
    """Return list of clips: {duration, channel_count, channels:[{format, keyframes:[{quat,trans,time}]}]}."""
    if _u32(data, 0) != 0xF0F0F0F0:
        raise ValueError("not a .anp (missing 0xF0F0F0F0 header)")
    clip_count = _u32(data, 4)
    clips = []
    for ci in range(clip_count):
        co = 0x10 + ci * 32
        chan_ptr = _u32(data, co + 0)
        chan_count = _u32(data, co + 4)
        duration = _f32(data, co + 16)
        channels = []
        for hi in range(chan_count):
            ho = chan_ptr + hi * 16
            kf_ptr = _u32(data, ho + 0)
            kf_count = _u32(data, ho + 4)
            fmt = _u32(data, ho + 8)
            size = 32 if fmt != 0 else 16
            reader = _animated_kf if fmt != 0 else _compressed_kf
            kfs = [reader(data, kf_ptr + k * size) for k in range(kf_count)]
            channels.append({"format": "animated" if fmt != 0 else "compressed",
                             "keyframes": kfs})
        clips.append({"duration": duration, "channel_count": chan_count, "channels": channels})
    return clips


def _slerp(a, b, f):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    dot = ax*bx + ay*by + az*bz + aw*bw
    if dot < 0.0:
        bx, by, bz, bw, dot = -bx, -by, -bz, -bw, -dot
    if dot > 0.9995:
        rx, ry, rz, rw = (ax+f*(bx-ax), ay+f*(by-ay), az+f*(bz-az), aw+f*(bw-aw))
    else:
        th0 = math.acos(max(-1.0, min(1.0, dot)))
        th = th0 * f
        s0 = math.sin(th0 - th) / math.sin(th0)
        s1 = math.sin(th) / math.sin(th0)
        rx, ry, rz, rw = (s0*ax+s1*bx, s0*ay+s1*by, s0*az+s1*bz, s0*aw+s1*bw)
    n = math.sqrt(rx*rx+ry*ry+rz*rz+rw*rw) or 1.0
    return [rx/n, ry/n, rz/n, rw/n]


def sample_channel(channel: dict, time: float):
    """Return (quat[xyzw], trans[xyz]) at `time` (SLERP rotation, LERP translation)."""
    kfs = channel["keyframes"]
    if not kfs:
        return [0, 0, 0, 1], [0, 0, 0]
    if time <= kfs[0]["time"] or len(kfs) == 1:
        return list(kfs[0]["quat"]), list(kfs[0]["trans"])
    if time >= kfs[-1]["time"]:
        return list(kfs[-1]["quat"]), list(kfs[-1]["trans"])
    for i in range(len(kfs) - 1):
        a, b = kfs[i], kfs[i + 1]
        if a["time"] <= time <= b["time"]:
            span = (b["time"] - a["time"]) or 1.0
            f = (time - a["time"]) / span
            q = _slerp(a["quat"], b["quat"], f)
            t = [a["trans"][j] + f * (b["trans"][j] - a["trans"][j]) for j in range(3)]
            return q, t
    return list(kfs[-1]["quat"]), list(kfs[-1]["trans"])
