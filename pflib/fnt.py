"""
pflib.fnt — Pursuit Force bitmap fonts (.fnt).

"tag\\0" container with two sections:
  tag 5 = glyph metrics  (record @ tag5.off+16): glyphCount@+0x24, lineHeight@+0x2C,
          charmap 256xu16 @+0x38, quad array @+568 (stride 20: f32 u0,v0,u1,v1 + u16 kc,ks)
  tag 6 = atlas          (img header @ tag6.off+276): W@+0xC, H@+0xE,
          palette 256x4 BGRA @+18, idx8 pixels @palette+1024, stored BOTTOM-UP.
Fonts use an alpha-ramp palette (RGB~0, A=0..255), so a pixel index ≈ its alpha.

Viewer: decode_atlas() -> upright RGBA PIL image.
Replace: replace_with_ttf() rasterizes a TTF/OTF into the SAME atlas cells (UVs +
charmap unchanged) and patches the idx8 pixels in place — byte length preserved.
"""
import struct
import io
from PIL import Image, ImageFont, ImageDraw

MAGIC = b"tag\x00"


def _tags(data):
    if data[:4] != MAGIC:
        raise ValueError("not a .fnt (missing 'tag' magic)")
    count = struct.unpack_from("<I", data, 8)[0]
    tags = {}
    for i in range(count):
        tid, cnt, off, size = struct.unpack_from("<4I", data, 0x10 + i * 16)
        tags[tid] = (off, size)
    return tags


def _atlas_loc(data):
    tags = _tags(data)
    if 6 not in tags:
        raise ValueError("no atlas section (tag 6)")
    sec = tags[6][0]
    hdr = sec + 16 + 256 + 4                  # sub-header + path + recordSize
    w = struct.unpack_from("<H", data, hdr + 0x0C)[0]
    h = struct.unpack_from("<H", data, hdr + 0x0E)[0]
    pal_off = hdr + 18
    pix_off = pal_off + 1024
    return w, h, pal_off, pix_off


def _palette(data, pal_off):
    pal = []
    for i in range(256):
        b, g, r, a = data[pal_off + i * 4: pal_off + i * 4 + 4]
        pal.append((r, g, b, a))
    return pal


def decode_atlas(data: bytes) -> Image.Image:
    """Decode the glyph atlas to an upright RGBA PIL image."""
    w, h, pal_off, pix_off = _atlas_loc(data)
    pal = _palette(data, pal_off)
    buf = bytearray(w * h * 4)
    for i in range(w * h):
        r, g, b, a = pal[data[pix_off + i]]
        o = i * 4
        buf[o] = r; buf[o + 1] = g; buf[o + 2] = b; buf[o + 3] = a
    img = Image.frombytes("RGBA", (w, h), bytes(buf))
    return img.transpose(Image.FLIP_TOP_BOTTOM)   # stored bottom-up


def glyphs(data: bytes) -> dict:
    """Return glyph count, per-glyph UV quads, charmap (code->glyphIndex)."""
    tags = _tags(data)
    if 5 not in tags:
        raise ValueError("no glyph section (tag 5)")
    rec = tags[5][0] + 16
    gc = struct.unpack_from("<I", data, rec + 0x24)[0]
    line_h = struct.unpack_from("<i", data, rec + 0x2C)[0]
    charmap = list(struct.unpack_from("<256H", data, rec + 0x38))
    qbase = rec + 568
    gl = []
    for i in range(gc):
        u0, v0, u1, v1 = struct.unpack_from("<4f", data, qbase + i * 20)
        gl.append([u0, v0, u1, v1])
    return {"count": gc, "line_height": line_h, "glyphs": gl, "charmap": charmap}


def info(data: bytes) -> dict:
    w, h, _, _ = _atlas_loc(data)
    g = glyphs(data)
    return {"width": w, "height": h, "glyph_count": g["count"], "line_height": g["line_height"]}


def replace_with_ttf(data: bytes, ttf_bytes: bytes) -> bytes:
    """Rasterize a TTF/OTF into the existing atlas cells (UVs + charmap kept).
    Repaints idx8 pixels in place; returns same-length .fnt bytes."""
    w, h, pal_off, pix_off = _atlas_loc(data)
    pal = _palette(data, pal_off)
    g = glyphs(data)
    # alpha -> palette index LUT (palette is an alpha ramp)
    a2i = [0] * 256
    for idx in range(256):
        a2i[pal[idx][3]] = idx
    # fill gaps by nearest
    last = 0
    for a in range(256):
        if a2i[a] == 0 and pal[0][3] != a:
            a2i[a] = last
        else:
            last = a2i[a]
    # reverse charmap: glyphIndex -> char code
    code_for = {}
    for code, gi in enumerate(g["charmap"]):
        if gi < g["count"] and gi not in code_for:
            code_for[gi] = code
    # upright alpha buffer from original pixels
    alpha = bytearray(w * h)
    for i in range(w * h):
        alpha[i] = pal[data[pix_off + i]][3]
    up = Image.frombytes("L", (w, h), bytes(alpha)).transpose(Image.FLIP_TOP_BOTTOM)
    draw = ImageDraw.Draw(up)
    for gi, quad in enumerate(g["glyphs"]):
        u0, v0, u1, v1 = quad
        x0, y0 = int(round(u0 * w)), int(round(v0 * h))
        x1, y1 = int(round(u1 * w)), int(round(v1 * h))
        cw, ch = x1 - x0, y1 - y0
        if cw <= 0 or ch <= 0:
            continue
        draw.rectangle([x0, y0, x1 - 1, y1 - 1], fill=0)   # clear cell
        code = code_for.get(gi)
        if code is None or not (32 <= code <= 126):
            continue
        try:
            font = ImageFont.truetype(io.BytesIO(ttf_bytes), max(6, ch - 1))
        except Exception:
            continue
        ch_img = Image.new("L", (max(cw, 1), max(ch, 1)), 0)
        d2 = ImageDraw.Draw(ch_img)
        s = chr(code)
        try:
            bb = d2.textbbox((0, 0), s, font=font)
            gx = (cw - (bb[2] - bb[0])) // 2 - bb[0]
            gy = (ch - (bb[3] - bb[1])) // 2 - bb[1]
        except Exception:
            gx = gy = 0
        d2.text((gx, gy), s, fill=255, font=font)
        up.paste(ch_img, (x0, y0))
    # flip back to bottom-up, map alpha -> index, patch pixels
    down = up.transpose(Image.FLIP_TOP_BOTTOM)
    ab = down.tobytes()
    out = bytearray(data)
    for i in range(w * h):
        out[pix_off + i] = a2i[ab[i]]
    return bytes(out)
