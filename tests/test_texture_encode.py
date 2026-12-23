from PIL import Image
from pflib import texture
from tests.fixtures import make_pspptx


def test_encode_idx8_roundtrip():
    img = Image.new("RGBA", (8, 8))
    for y in range(8):
        for x in range(8):
            img.putpixel((x, y), (x * 16, y * 16, 0, 255))
    orig = make_pspptx(8, 8, 5, [0] * 64, palette_rgba=[(0, 0, 0, 255)])
    blob = texture.encode_pspptx(img, like=orig)
    out = texture.decode_pspptx(blob)
    assert out.size == (8, 8)
    for y in range(8):
        for x in range(8):
            assert out.getpixel((x, y))[:3] == (x * 16, y * 16, 0)


def test_encode_rgba8888_roundtrip():
    img = Image.new("RGBA", (8, 8), (10, 20, 30, 255))
    orig = make_pspptx(8, 8, 3, [(0, 0, 0, 255)] * 64)
    blob = texture.encode_pspptx(img, like=orig)
    out = texture.decode_pspptx(blob)
    assert out.size == (8, 8)
    assert out.getpixel((0, 0)) == (10, 20, 30, 255)
