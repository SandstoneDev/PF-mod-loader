import struct
import pytest
from pflib import particle


def _mk(count=1, size=None, sections=(0, 0, 0, 0x104, None)):
    """Build a synthetic .pspppprt. Default 1 emitter, no geometry."""
    if size is None:
        size = particle.EMITTER_BASE + count * particle.EMITTER_STRIDE + 8
    buf = bytearray(size)
    # identity matrix + translation
    struct.pack_into("<3f", buf, 0x30, 1.0, 2.0, 3.0)
    secs = list(sections)
    secs[4] = size - 8                       # format sniff invariant
    struct.pack_into("<5I", buf, 0x40, *[s or 0 for s in secs])
    struct.pack_into("<I", buf, size - 4, count)   # footer count
    # emitter 0 color + a float
    e = particle.EMITTER_BASE
    buf[e + 0x3C: e + 0x40] = bytes([200, 100, 50, 255])   # colorStart
    struct.pack_into("<f", buf, e + 0x0C, 90.0)            # spawnRate
    return bytes(buf)


def test_sniff_and_parse():
    data = _mk()
    assert particle.is_pspppprt(data)
    p = particle.parse(data)
    assert p["editable"] is True and p["count"] == 1
    assert p["position"] == [1.0, 2.0, 3.0]
    em = p["emitters"][0]
    assert em["colorStart"] == [200, 100, 50, 255]
    assert em["spawnRate"] == 90.0


def test_geometry_file_still_parses_emitters():
    # files with embedded geometry are now editable too (emitters parse regardless)
    data = _mk(sections=(0x100, 0, 0, 0x104, None))   # section[0] set => geometry present
    p = particle.parse(data)
    assert p["has_geometry"] is True and p["editable"] is True
    assert p["count"] == 1 and p["emitters"][0]["tex_kind"] == "none"


def test_pack_roundtrip_same_length():
    data = _mk()
    out = particle.pack(data, position=[9.0, 8.0, 7.0],
                        emitters=[{"colorStart": [1, 2, 3, 4], "spawnRate": 250.0}])
    assert len(out) == len(data)                 # in-place, byte length unchanged
    assert particle.is_pspppprt(out)
    p = particle.parse(out)
    assert p["position"] == [9.0, 8.0, 7.0]
    assert p["emitters"][0]["colorStart"] == [1, 2, 3, 4]
    assert p["emitters"][0]["spawnRate"] == 250.0


def test_pack_partial_leaves_others():
    data = _mk()
    out = particle.pack(data, emitters=[{"spawnRate": 5.0}])   # color untouched
    p = particle.parse(out)
    assert p["emitters"][0]["colorStart"] == [200, 100, 50, 255]
    assert p["emitters"][0]["spawnRate"] == 5.0


def test_reject_non_pspppprt():
    assert not particle.is_pspppprt(b"\x00" * 64)
    with pytest.raises(ValueError):
        particle.parse(b"\x00" * 64)
