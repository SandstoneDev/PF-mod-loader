import struct
from pathlib import Path
import pytest
from pflib import chtex


def _mk(model_base=0x30):
    """matref -> material@0x80 (+0 -> texref@0x100); texref pix@0x200, pal@0x180.
    16x8 idx8 (single swizzle block = identity); palette[5]=(50,60,70,80); pixel(0,0)=5."""
    buf = bytearray(0x400)
    mb = model_base
    pal_off, pix_off, t, m = 0x180, 0x200, 0x100, 0x80
    struct.pack_into("<4B", buf, mb + pal_off + 5 * 4, 50, 60, 70, 80)
    buf[mb + pix_off + 0] = 5
    struct.pack_into("<I", buf, mb + t + 0x00, pix_off)
    struct.pack_into("<I", buf, mb + t + 0x04, pal_off)
    struct.pack_into("<H", buf, mb + t + 0x0C, 16)
    struct.pack_into("<H", buf, mb + t + 0x0E, 8)
    struct.pack_into("<H", buf, mb + t + 0x10, 16)
    buf[mb + t + 0x12] = 5
    struct.pack_into("<I", buf, mb + m + 0, t)
    return bytes(buf), mb, m


def test_resolve_and_decode():
    data, mb, matref = _mk()
    tr = chtex.resolve_texref(data, mb, matref)
    assert tr == mb + 0x100
    w, h, rgba = chtex.decode_texref(data, mb, tr)
    assert (w, h) == (16, 8)
    assert tuple(rgba[0:4]) == (50, 60, 70, 80)        # pixel(0,0)=idx5 -> palette[5]

def test_external_or_null_matref_is_none():
    data, mb, _ = _mk()
    assert chtex.resolve_texref(data, mb, 0xFF000003) is None
    assert chtex.resolve_texref(data, mb, 0) is None

from tests import gamedata

@gamedata.requires("Data/Characters/Convicts_Lieutenant.chpsp")
def test_real_convicts_textures_coherent():
    from pflib import chpsp, skin
    d = gamedata.need("Data/Characters/Convicts_Lieutenant.chpsp").read_bytes()
    mb = chpsp.parse_header(d)["model_offsets"][0]
    subs = skin.parse_skin(d, mb)
    decoded = [chtex.decode_submesh_texture(d, mb, s["matref"]) for s in subs]
    decoded = [x for x in decoded if x]
    assert decoded                                      # at least one resolved+decoded
    sizes = {(w, h) for (w, h, _) in decoded}
    assert sizes <= {(128, 128), (64, 64), (32, 32)}    # the char texture sizes
    w, h, rgba = decoded[0]
    # coherent (not solid / not pure noise): sample many texels, expect color variety + opacity
    cols = {bytes(rgba[i:i + 4]) for i in range(0, len(rgba), 4 * 29)}
    assert len(cols) > 8
    assert any(rgba[i + 3] > 0 for i in range(0, len(rgba), 4))   # has opaque texels
