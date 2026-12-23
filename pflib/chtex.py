"""Decode Pursuit Force .chpsp character textures, per skin submesh.

Resolution (RE: skin draw + material sub_18825C): skin submesh +0 = matref. If not
0xFF-tagged it is a model-relative pointer to a material struct; material+0 -> texref.
The texref holds the REAL pixel pointer at +0x00 and palette pointer at +0x04 (the
+0x0C..+0x1C "descriptor" tail is what the vehicle .psppve decoder keyed on, reading the
WRONG palette/pixel offsets -> noise). Pixels are swizzled (16x8 blocks); palette is
RGBA8888. idx8 (psm 5) for characters; idx4 (psm 4) supported too. Verified coherent.
"""
import struct

_u32 = lambda d, o: struct.unpack_from("<I", d, o)[0]
_u16 = lambda d, o: struct.unpack_from("<H", d, o)[0]


def _unswizzle(data, w_bytes, h):
    """PSP texture swizzle: 16-byte x 8-row blocks."""
    if w_bytes < 16 or w_bytes % 16 or h < 8 or h % 8:
        return data
    out = bytearray(len(data))
    bx, by, src = w_bytes // 16, h // 8, 0
    for j in range(by):
        for i in range(bx):
            for r in range(8):
                dst = (j * 8 + r) * w_bytes + i * 16
                out[dst:dst + 16] = data[src:src + 16]
                src += 16
    return bytes(out)


def _swizzle(data, w_bytes, h):
    """Forward PSP swizzle: repack linear rows into 16-byte x 8-row blocks.
    Exact inverse of _unswizzle (same 16x8 guard so encode<->decode stay symmetric)."""
    if w_bytes < 16 or w_bytes % 16 or h < 8 or h % 8:
        return data
    out = bytearray(len(data))
    bx, by, dst = w_bytes // 16, h // 8, 0
    for j in range(by):
        for i in range(bx):
            for r in range(8):
                src = (j * 8 + r) * w_bytes + i * 16
                out[dst:dst + 16] = data[src:src + 16]
                dst += 16
    return bytes(out)


def resolve_texref(data, model_base, matref):
    """matref -> texref absolute address, or None (external 0xFF-ref / null)."""
    if matref == 0 or (matref & 0xFF000000) == 0xFF000000:
        return None
    mat = model_base + (matref & 0xFFFFFF)
    tex_rel = _u32(data, mat + 0) & 0xFFFFFF
    if tex_rel == 0:
        return None
    return model_base + tex_rel


def decode_texref(data, model_base, texref):
    """Decode a texref struct to (w, h, rgba_bytes). idx8 (psm5) + idx4 (psm4)."""
    w = _u16(data, texref + 0x0C)
    h = _u16(data, texref + 0x0E)
    bufw = _u16(data, texref + 0x10) or w
    psm = data[texref + 0x12]
    if not (0 < w <= 1024 and 0 < h <= 1024) or psm not in (4, 5):
        return None
    pix = model_base + (_u32(data, texref + 0x00) & 0xFFFFFF)
    pal = model_base + (_u32(data, texref + 0x04) & 0xFFFFFF)
    ncol = 256 if psm == 5 else 16
    palette = [tuple(data[pal + k * 4: pal + k * 4 + 4]) for k in range(ncol)]
    rgba = bytearray(w * h * 4)
    if psm == 5:                                   # idx8: 1 byte/pixel
        row = bufw
        raw = _unswizzle(data[pix: pix + row * h], row, h)
        for y in range(h):
            for x in range(w):
                p = y * row + x
                c = palette[raw[p]] if p < len(raw) else (0, 0, 0, 0)
                o = (y * w + x) * 4
                rgba[o:o + 4] = bytes(c)
    else:                                          # idx4: 2 px/byte
        row = bufw // 2
        raw = _unswizzle(data[pix: pix + row * h], row, h)
        for y in range(h):
            for x in range(w):
                bi = y * row + x // 2
                if bi >= len(raw):
                    continue
                idx = (raw[bi] & 0x0F) if (x & 1) == 0 else (raw[bi] >> 4)
                o = (y * w + x) * 4
                rgba[o:o + 4] = bytes(palette[idx])
    return w, h, bytes(rgba)


def decode_submesh_texture(data, model_base, matref):
    """Resolve + decode a skin submesh's texture from its matref -> (w,h,rgba) or None."""
    texref = resolve_texref(data, model_base, matref)
    if texref is None:
        return None
    try:
        return decode_texref(data, model_base, texref)
    except Exception:
        return None


# ============================================================
# In-place REPLACE — exact inverse of decode_texref
# ============================================================

def _to_rgba_bytes(img, w, h):
    """Normalize a PIL.Image OR raw RGBA bytes to a w*h*4 RGBA bytes buffer.

    PIL images are converted to RGBA and resized to (w, h) (resize-to-original
    policy). Raw bytes must already be exactly w*h*4 (the caller's declared dims).
    """
    if isinstance(img, (bytes, bytearray)):
        b = bytes(img)
        if len(b) != w * h * 4:
            raise ValueError(
                f"rgba bytes length {len(b)} != w*h*4 ({w * h * 4}) for {w}x{h}")
        return b
    try:
        from PIL import Image  # noqa: F401
    except Exception as e:                                  # pragma: no cover
        raise ValueError(f"PIL required to encode a PIL image: {e}")
    im = img.convert("RGBA")
    if im.size != (w, h):
        im = im.resize((w, h))
    return im.tobytes("raw", "RGBA")


def _nearest_index(palette, color):
    """Index of the palette entry nearest to RGBA `color` (squared euclidean, 4ch).

    For a pixel whose colour is exactly a palette entry (the decode-original case)
    this returns an index that re-decodes to that exact colour -> perfect round-trip.
    """
    best_i, best_d = 0, None
    cr, cg, cb, ca = color
    for i, (pr, pg, pb, pa) in enumerate(palette):
        d = (pr - cr) ** 2 + (pg - cg) ** 2 + (pb - cb) ** 2 + (pa - ca) ** 2
        if best_d is None or d < best_d:
            best_i, best_d = i, d
            if d == 0:
                break
    return best_i


def _encode_indexed_pixels(rgba, w, h, bufw, psm, palette):
    """Encode RGBA pixels to swizzled index bytes against the EXISTING palette.

    Exact inverse of decode_texref's pixel loop: same row stride (bufw for idx8,
    bufw//2 for idx4), same low-nibble-first idx4 packing, same 16x8 swizzle.
    Padding columns (x >= w) are written as index 0; decode ignores them.
    """
    px = [tuple(rgba[i:i + 4]) for i in range(0, w * h * 4, 4)]
    # Cache colour -> index so a fully-paletted image encodes fast.
    cache = {}

    def idx_of(color):
        v = cache.get(color)
        if v is None:
            v = _nearest_index(palette, color)
            cache[color] = v
        return v

    if psm == 5:                                   # idx8: 1 byte/texel
        row = bufw
        rows = bytearray(row * h)
        for y in range(h):
            base = y * row
            for x in range(w):
                rows[base + x] = idx_of(px[y * w + x])
        return _swizzle(bytes(rows), row, h)
    else:                                          # idx4: 2 texels/byte, low nibble first
        row = bufw // 2
        rows = bytearray(row * h)
        for y in range(h):
            base = y * row
            for x in range(0, w, 2):
                lo = idx_of(px[y * w + x]) & 0x0F
                hi = (idx_of(px[y * w + x + 1]) & 0x0F) if (x + 1) < w else 0
                rows[base + x // 2] = lo | (hi << 4)
        return _swizzle(bytes(rows), row, h)


def _encode_rgba8888_pixels(rgba, w, h, bufw):
    """Encode RGBA pixels to swizzled RGBA8888 bytes (psm 3). Inverse of the
    direct-colour decode path. Padding columns (x >= w) written transparent."""
    row = bufw * 4
    rows = bytearray(row * h)
    for y in range(h):
        src = y * w * 4
        dst = y * row
        rows[dst:dst + w * 4] = rgba[src:src + w * 4]
        # x >= w stays zero
    return _swizzle(bytes(rows), row, h)


def replace_submesh_texture(data, model_base, matref, img, w, h):
    """Replace the embedded texture at `matref` in-place, byte-length preserved.

    Re-encodes `img` (a PIL.Image or raw w*h*4 RGBA bytes) into the SAME pixel
    storage format (psm idx4/idx8/RGBA8888), SAME width/height, SAME bufferWidth
    and SAME 16x8 swizzle as the existing texture, then overwrites ONLY the pixel
    region (and palette region for RGBA8888 there is none) at their original model-
    relative offsets. The texref/material header and every offset are left untouched.

    Indexed formats map the user image onto the texture's EXISTING palette
    (nearest-colour); the palette bytes are therefore preserved unchanged, which
    both keeps the byte length identical and makes decode(original)->replace(that
    decode)->decode round-trip pixel-exact. `w`/`h` are the caller's declared dims
    for the supplied image: if a PIL image differs it is resized to the texture's
    real dimensions; raw bytes must be exactly w*h*4.

    Returns new bytes (len == len(data)). Raises ValueError on a bad matref, an
    unsupported psm, or any size mismatch — never partially-writes `data`.
    """
    texref = resolve_texref(data, model_base, matref)
    if texref is None:
        raise ValueError(f"matref 0x{matref:08x} resolves to no texture (external/null)")
    return replace_texref(data, model_base, texref, img, w, h)


def replace_texref(data, model_base, texref, img, w, h):
    """Replace one texref's pixels in place (pointer-based: pixptr@+0/palptr@+4),
    byte-length preserved. Used for any embedded GE texture addressed directly by its
    texref (e.g. the frontend combi atlas, where there is no submesh/matref)."""
    if texref is None or texref + 0x14 > len(data):
        raise ValueError("texref struct out of range")

    tw = _u16(data, texref + 0x0C)
    th = _u16(data, texref + 0x0E)
    bufw = _u16(data, texref + 0x10) or tw
    psm = data[texref + 0x12]
    if not (0 < tw <= 1024 and 0 < th <= 1024):
        raise ValueError(f"bad texture dims {tw}x{th}")
    if psm not in (3, 4, 5):
        raise ValueError(f"unsupported psm {psm} for replace (idx4/idx8/RGBA8888 only)")

    # Caller-declared dims must match the real texture, OR be resizable (PIL only).
    if (w, h) != (tw, th) and isinstance(img, (bytes, bytearray)):
        raise ValueError(
            f"rgba dims {w}x{h} != texture {tw}x{th}; resize the image first")

    rgba = _to_rgba_bytes(img, tw, th)

    pix = model_base + (_u32(data, texref + 0x00) & 0xFFFFFF)
    pal = model_base + (_u32(data, texref + 0x04) & 0xFFFFFF)

    out = bytearray(data)
    if psm in (4, 5):
        ncol = 256 if psm == 5 else 16
        if pal + ncol * 4 > len(data):
            raise ValueError("palette region out of range")
        palette = [tuple(data[pal + k * 4: pal + k * 4 + 4]) for k in range(ncol)]
        body = _encode_indexed_pixels(rgba, tw, th, bufw, psm, palette)
        row = bufw if psm == 5 else bufw // 2
    else:                                          # psm 3 RGBA8888
        body = _encode_rgba8888_pixels(rgba, tw, th, bufw)
        row = bufw * 4
    expect = row * th
    if len(body) != expect:
        raise ValueError(f"encoded pixel size {len(body)} != {expect}")
    if pix + expect > len(out):
        raise ValueError("pixel region out of range")
    out[pix:pix + expect] = body
    if len(out) != len(data):                      # paranoia: never change length
        raise ValueError("internal length drift")
    return bytes(out)
