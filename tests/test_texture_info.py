from pflib import texture
from tests.fixtures import make_pspptx


def test_pspptx_info_rgba8888():
    blob = make_pspptx(8, 4, 3, [(255, 0, 0, 255)] * (8 * 4))
    info = texture.pspptx_info(blob)
    assert info["width"] == 8 and info["height"] == 4
    assert info["format"] == 3 and info["format_name"] == "RGBA8888"
    assert info["indexed"] is False and info["colors"] is None


def test_pspptx_info_matches_decode_size():
    blob = make_pspptx(16, 8, 3, [(0, 255, 0, 255)] * (16 * 8))
    info = texture.pspptx_info(blob)
    img = texture.decode_pspptx(blob)
    assert (info["width"], info["height"]) == img.size


def _make_bundle(blobs):
    import struct
    count = len(blobs)
    base = 0x10 + count * 4
    offs, cur, data = [], base, bytearray()
    for b in blobs:
        offs.append(cur)
        bb = bytearray(b)
        struct.pack_into("<I", bb, 0, struct.unpack_from("<I", bb, 0)[0] + cur)   # pix -> file-abs
        struct.pack_into("<I", bb, 4, struct.unpack_from("<I", bb, 4)[0] + cur)   # pal -> file-abs
        data += bb; cur += len(bb)
    head = bytearray(0x10); struct.pack_into("<I", head, 0, count); struct.pack_into("<I", head, 4, 0x10)
    dirt = b"".join(struct.pack("<I", o) for o in offs)
    return bytes(head) + dirt + bytes(data)


def test_pspptb_bundle_roundtrip():
    b0 = make_pspptx(8, 4, 3, [(255, 0, 0, 255)] * 32)
    b1 = make_pspptx(4, 4, 3, [(0, 255, 0, 255)] * 16)
    bundle = _make_bundle([b0, b1])
    ents = texture.bundle_entries(bundle)
    assert len(ents) == 2 and ents[0]["width"] == 8 and ents[1]["width"] == 4
    img = texture.bundle_decode(bundle, 0)
    assert img.size == (8, 4) and img.load()[0, 0] == (255, 0, 0, 255)


def test_pspptb_bundle_replace_inplace():
    from PIL import Image
    b0 = make_pspptx(8, 4, 3, [(255, 0, 0, 255)] * 32)
    b1 = make_pspptx(4, 4, 3, [(0, 255, 0, 255)] * 16)
    bundle = _make_bundle([b0, b1])
    new = Image.new("RGBA", (8, 4), (0, 0, 255, 255))     # blue, same dims as tex 0
    out = texture.bundle_replace(bundle, 0, new)
    assert len(out) == len(bundle)                        # in-place, length preserved
    assert texture.bundle_decode(out, 0).load()[0, 0] == (0, 0, 255, 255)
    assert texture.bundle_decode(out, 1).load()[0, 0] == (0, 255, 0, 255)   # other tex intact
