"""
pflib.texture — Pursuit Force texture decoders.

Public API:
  decode_pspptx(data: bytes) -> PIL.Image.Image
      Decode a .pspptx texture from raw bytes. Swizzle auto-applied with
      fallback for tiny textures (same logic as pspptx2png.py maybe_unswizzle).

  decode_embedded(data: bytes) -> list[tuple[str, int, int, bytes]]
      Scan a .psppve/.pspp3d blob for embedded GE texture descriptors,
      decode each to (name_suffix, width, height, rgba_bytes).

Logic ported verbatim from:
  tools/pspptx2png.py   (decode_pspptx)
  tools/psppve_tex.py   (decode_embedded)

Only I/O signatures changed: file paths replaced by raw bytes.
"""
import struct
from PIL import Image


# ============================================================
# Shared helpers
# ============================================================

def _unswizzle_pspptx(data, w_bytes, h):
    """PSP swizzle: 16-byte x 8-row blocks (from pspptx2png.py)."""
    out = bytearray(len(data))
    blocks_x = w_bytes // 16
    blocks_y = h // 8
    src = 0
    for by in range(blocks_y):
        for bx in range(blocks_x):
            for r in range(8):
                dst = (by * 8 + r) * w_bytes + bx * 16
                out[dst:dst + 16] = data[src:src + 16]
                src += 16
    return bytes(out)


def _maybe_unswizzle(data, w_bytes, h, swizzle):
    """Auto-fallback: tiny textures stored linear (from pspptx2png.py)."""
    if not swizzle or w_bytes < 16 or w_bytes % 16 or h < 8 or h % 8:
        return data
    return _unswizzle_pspptx(data, w_bytes, h)


def _rgba_from(fmt, val):
    """Decode a 16-bit colour value to (R,G,B,A) (from pspptx2png.py)."""
    if fmt == 3:  # 8888, handled by caller as bytes
        return val
    if fmt == 0:  # 5650
        r = (val & 0x1F) << 3
        g = ((val >> 5) & 0x3F) << 2
        b = ((val >> 11) & 0x1F) << 3
        return (r, g, b, 255)
    if fmt == 1:  # 5551
        r = (val & 0x1F) << 3
        g = ((val >> 5) & 0x1F) << 3
        b = ((val >> 10) & 0x1F) << 3
        a = 255 if (val >> 15) & 1 else 0
        return (r, g, b, a)
    if fmt == 2:  # 4444
        r = (val & 0xF) << 4
        g = ((val >> 4) & 0xF) << 4
        b = ((val >> 8) & 0xF) << 4
        a = ((val >> 12) & 0xF) << 4
        return (r, g, b, a)
    return (0, 0, 0, 255)


def _read_palette(d, off, n, palfmt):
    """Read N palette entries (from pspptx2png.py)."""
    pal = []
    if palfmt == 3:
        for i in range(n):
            r, g, b, a = d[off + i * 4: off + i * 4 + 4]
            pal.append((r, g, b, a))
    else:
        for i in range(n):
            v = struct.unpack_from("<H", d, off + i * 2)[0]
            pal.append(_rgba_from(palfmt, v))
    return pal


_FMT_NAMES = {0: "RGB5650", 1: "RGBA5551", 2: "RGBA4444", 3: "RGBA8888", 4: "IDX4", 5: "IDX8"}


def bundle_entries(data: bytes) -> list:
    """List textures in a .pspptb bundle: [{index, offset, size, width, height, format_name, ...}].
    Bundle = u32 count @0, u32 dirBase @4 (=0x10), u32[count] file-offsets @0x10."""
    count = struct.unpack_from("<I", data, 0)[0]
    if not (1 <= count <= 4096):
        raise ValueError("not a .pspptb (bad count)")
    offs = [struct.unpack_from("<I", data, 0x10 + i * 4)[0] for i in range(count)]
    out = []
    for i in range(count):
        end = offs[i + 1] if i + 1 < count else len(data)
        info = pspptx_info(data[offs[i]:end])
        out.append({"index": i, "offset": offs[i], "size": end - offs[i], **info})
    return out


def bundle_replace(data: bytes, index: int, img: "Image.Image") -> bytes:
    """Replace one texture in a .pspptb bundle with a new image, in place.
    Re-encodes to the original blob's format/dimensions (byte length preserved);
    keeps the blob's GE-descriptor header and fixes the file-absolute pix/pal offsets."""
    count = struct.unpack_from("<I", data, 0)[0]
    offs = [struct.unpack_from("<I", data, 0x10 + i * 4)[0] for i in range(count)]
    start = offs[index]
    end = offs[index + 1] if index + 1 < count else len(data)
    orig = data[start:end]
    enc = encode_pspptx(img, orig)                      # 0x20 hdr + palette + pixels (blob-relative)
    new_blob = bytearray(orig[:0x20]) + enc[0x20:]      # keep GE-tail header, swap palette+pixels
    if len(new_blob) != len(orig):
        raise ValueError(f"size mismatch ({len(new_blob)} vs {len(orig)}) — image format/size differs")
    palsize = struct.unpack_from("<I", enc, 0)[0] - 0x20
    struct.pack_into("<I", new_blob, 0x04, start + 0x20)             # palette offset (file-absolute)
    struct.pack_into("<I", new_blob, 0x00, start + 0x20 + palsize)   # pixel offset (file-absolute)
    out = bytearray(data)
    out[start:end] = new_blob
    return bytes(out)


def bundle_decode(data: bytes, index: int) -> "Image.Image":
    """Decode one bundle texture to a PIL image. Bundle blobs store pix/pal offsets
    file-absolute; rebase to blob-relative, then decode as a .pspptx."""
    count = struct.unpack_from("<I", data, 0)[0]
    offs = [struct.unpack_from("<I", data, 0x10 + i * 4)[0] for i in range(count)]
    end = offs[index + 1] if index + 1 < count else len(data)
    blob = bytearray(data[offs[index]:end])
    struct.pack_into("<I", blob, 0, struct.unpack_from("<I", blob, 0)[0] - offs[index])
    struct.pack_into("<I", blob, 4, struct.unpack_from("<I", blob, 4)[0] - offs[index])
    return decode_pspptx(bytes(blob))


def pspptx_info(data: bytes) -> dict:
    """Header metadata for a .pspptx without decoding pixels.
    Returns width, height, buffer width, pixel format + palette format (names)."""
    w = struct.unpack_from("<H", data, 0x0C)[0]
    h = struct.unpack_from("<H", data, 0x0E)[0]
    bufw = struct.unpack_from("<H", data, 0x10)[0] or w
    fmt = data[0x12]
    palfmt = data[0x13]
    indexed = fmt in (4, 5)
    return {
        "width": w, "height": h, "bufw": bufw,
        "format": fmt, "format_name": _FMT_NAMES.get(fmt, f"fmt{fmt}"),
        "indexed": indexed,
        "palette_format": palfmt if indexed else None,
        "palette_format_name": _FMT_NAMES.get(palfmt) if indexed else None,
        "colors": (16 if fmt == 4 else 256) if indexed else None,
    }


# ============================================================
# decode_pspptx — ported from tools/pspptx2png.py::decode()
# Change: accepts bytes instead of file path; swizzle=True default
# ============================================================

def decode_pspptx(data: bytes, swizzle: bool = True) -> Image.Image:
    """Decode a .pspptx texture blob to a PIL RGBA Image.

    swizzle=True (default): apply PSP un-swizzle with auto-fallback for
    tiny textures that are stored linearly (matches pspptx2png.py main default).
    """
    d = data
    pix_off = struct.unpack_from("<I", d, 0)[0]
    pal_off = struct.unpack_from("<I", d, 4)[0]
    w = struct.unpack_from("<H", d, 0x0C)[0]
    h = struct.unpack_from("<H", d, 0x0E)[0]
    bufw = struct.unpack_from("<H", d, 0x10)[0] or w
    fmt = d[0x12]
    palfmt = d[0x13]
    img = Image.new("RGBA", (w, h))
    px = img.load()

    if fmt in (4, 5):  # indexed
        ncol = 16 if fmt == 4 else 256
        pal = _read_palette(d, pal_off, ncol, palfmt)
        if fmt == 5:   # idx8: 1 byte/texel, row stride = bufw bytes
            row_bytes = bufw
            raw = d[pix_off: pix_off + row_bytes * h]
            raw = _maybe_unswizzle(raw, row_bytes, h, swizzle)
            for y in range(h):
                for x in range(w):
                    idx = raw[y * row_bytes + x]
                    px[x, y] = pal[idx] if idx < len(pal) else (0, 0, 0, 0)
        else:          # idx4: 2 texels/byte, row stride = bufw/2 bytes
            row_bytes = bufw // 2
            raw = d[pix_off: pix_off + row_bytes * h]
            raw = _maybe_unswizzle(raw, row_bytes, h, swizzle)
            for y in range(h):
                for x in range(w):
                    b = raw[y * row_bytes + x // 2]
                    idx = (b & 0x0F) if (x & 1) == 0 else (b >> 4)
                    px[x, y] = pal[idx] if idx < len(pal) else (0, 0, 0, 0)
    elif fmt in (0, 1, 2, 3):  # direct colour
        bpp = 4 if fmt == 3 else 2
        row_bytes = bufw * bpp
        raw = d[pix_off: pix_off + row_bytes * h]
        raw = _maybe_unswizzle(raw, row_bytes, h, swizzle)
        for y in range(h):
            for x in range(w):
                o = y * row_bytes + x * bpp
                if fmt == 3:
                    px[x, y] = tuple(raw[o:o + 4])
                else:
                    px[x, y] = _rgba_from(fmt, struct.unpack_from("<H", raw, o)[0])
    else:
        raise ValueError(f"unsupported format {fmt} (idx16/dxt — TODO)")
    return img


# ============================================================
# decode_embedded — ported from tools/psppve_tex.py
# Change: accepts bytes; returns list of (name_suffix, w, h, rgba_bytes)
#         instead of saving PNG files
# ============================================================

def _unswizzle_embedded(data, w_bytes, h):
    """PSP swizzle un-swizzle (from psppve_tex.py). Returns linear bytes."""
    if w_bytes < 16 or w_bytes % 16 or h < 8 or h % 8:
        return data
    out = bytearray(len(data))
    bx, by = w_bytes // 16, h // 8
    src = 0
    for j in range(by):
        for i in range(bx):
            for r in range(8):
                dst = (j * 8 + r) * w_bytes + i * 16
                out[dst:dst + 16] = data[src:src + 16]
                src += 16
    return bytes(out)


def _find_descriptors(d):
    """Locate GE texture descriptor offsets by signature (from psppve_tex.py)."""
    u = lambda o: struct.unpack_from("<I", d, o)[0]
    out, n = [], len(d)
    for o in range(0, n - 0x18, 4):
        if u(o + 8) == 0x100 and u(o + 0x10) == 0x107:
            psm = d[o + 6]
            w = struct.unpack_from("<H", d, o)[0]
            h = struct.unpack_from("<H", d, o + 2)[0]
            if psm in (4, 5) and 0 < w <= 1024 and 0 < h <= 1024:
                out.append(o)
    return out


def _decode_tex_to_rgba(d, desc):
    """Decode one embedded texture descriptor to (w, h, psm, rgba_bytes).

    Ported from psppve_tex.py::decode_tex(); returns raw RGBA bytes
    instead of a PIL Image so the caller can decide how to use them.
    """
    w = struct.unpack_from("<H", d, desc)[0]
    h = struct.unpack_from("<H", d, desc + 2)[0]
    bufw = struct.unpack_from("<H", d, desc + 4)[0] or w
    psm = d[desc + 6]
    ncol = 16 if psm == 4 else 256
    pal_off = desc + 0x14
    pal = [tuple(d[pal_off + i * 4: pal_off + i * 4 + 4]) for i in range(ncol)]
    px_off = pal_off + ncol * 4

    img = Image.new("RGBA", (w, h))
    px = img.load()
    if psm == 5:  # idx8
        row = bufw
        raw = _unswizzle_embedded(d[px_off: px_off + row * h], row, h)
        for y in range(h):
            for x in range(w):
                idx = raw[y * row + x] if y * row + x < len(raw) else 0
                px[x, y] = pal[idx] if idx < ncol else (0, 0, 0, 0)
    else:  # idx4
        row = bufw // 2
        raw = _unswizzle_embedded(d[px_off: px_off + row * h], row, h)
        for y in range(h):
            for x in range(w):
                bi = y * row + x // 2
                if bi >= len(raw):
                    continue
                idx = (raw[bi] & 0x0F) if (x & 1) == 0 else (raw[bi] >> 4)
                px[x, y] = pal[idx] if idx < ncol else (0, 0, 0, 0)

    return w, h, img.tobytes("raw", "RGBA")


# ============================================================
# _swizzle — forward PSP swizzle (inverse of _unswizzle_pspptx)
# ============================================================

def _swizzle(data, w_bytes, h):
    """Forward PSP swizzle: repack linear rows into 16-byte x 8-row blocks.

    This is the exact inverse of _unswizzle_pspptx. Skipped for tiny textures
    (same guard as _maybe_unswizzle so encode↔decode are symmetric).
    """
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


# ============================================================
# encode_pspptx — exact inverse of decode_pspptx
# ============================================================

def encode_pspptx(img: Image.Image, like: bytes) -> bytes:
    """Encode a PIL RGBA image into a .pspptx blob matching *like*'s header.

    Reads width, height, bufferWidth, fmt, and palfmt from *like* and produces
    a blob that decode_pspptx(result) round-trips back to the original pixels.

    Supported formats (matching decode_pspptx):
      fmt 3 (RGBA8888): direct colour, 4 bytes/texel
      fmt 5 (idx8):     256-colour palette, 1 byte/texel
      fmt 4 (idx4):     16-colour palette, 2 texels/byte, low-nibble-first
    """
    w = struct.unpack_from("<H", like, 0x0C)[0]
    h = struct.unpack_from("<H", like, 0x0E)[0]
    bufw = struct.unpack_from("<H", like, 0x10)[0] or w
    fmt = like[0x12]
    palfmt = like[0x13]  # always 3 in practice; kept for completeness

    img = img.convert("RGBA").resize((w, h))

    hdr_palette_off = 0x20

    if fmt == 3:
        # Direct RGBA8888: 4 bytes per texel, row stride = bufw * 4
        rows = bytearray()
        for y in range(h):
            for x in range(bufw):
                if x < w:
                    rows += bytes(img.getpixel((x, y)))
                else:
                    rows += b"\x00\x00\x00\x00"
        body = _swizzle(bytes(rows), bufw * 4, h)
        pal = b""

    elif fmt in (4, 5):
        # Indexed colour
        ncol = 16 if fmt == 4 else 256
        q = img.convert("RGB").quantize(colors=ncol)
        raw_pal = q.getpalette()[:ncol * 3]
        # Build palette as RGBA bytes (palfmt 3: r,g,b,a)
        pal = bytearray()
        for i in range(ncol):
            seg = raw_pal[i * 3:i * 3 + 3]
            r, g, b = (seg + [0, 0, 0])[:3]
            pal += bytes((r, g, b, 255))

        idx = list(q.getdata())

        if fmt == 5:
            # idx8: 1 byte/texel, row stride = bufw bytes
            rows = bytearray()
            for y in range(h):
                for x in range(bufw):
                    rows.append(idx[y * w + x] if x < w else 0)
            body = _swizzle(bytes(rows), bufw, h)
        else:
            # idx4: 2 texels/byte, low nibble = even pixel, row stride = bufw//2 bytes
            rows = bytearray()
            for y in range(h):
                for x in range(0, bufw, 2):
                    lo = idx[y * w + x] & 0xF if x < w else 0
                    hi = idx[y * w + x + 1] & 0xF if x + 1 < w else 0
                    rows.append(lo | (hi << 4))
            body = _swizzle(bytes(rows), bufw // 2, h)

    else:
        raise ValueError(f"encode_pspptx: unsupported fmt {fmt}")

    pixel_off = hdr_palette_off + len(pal)
    # Preserve the ORIGINAL 0x20 header verbatim — bytes 0x14..0x20 hold the PSP GE
    # texture descriptor (0x100 marker @0x14, format word @0x18, 0x107 marker @0x1C)
    # that the game's loader reads to bind the texture. A fresh zeroed header makes
    # the game ignore the texture (replace "did nothing" in-game). We only re-stamp
    # the pixel/palette offsets; w/h/bufw/fmt/palfmt are unchanged so the descriptor
    # stays valid. (Same strategy bundle_replace uses for .pspptb blobs.)
    if len(like) < 0x20:
        like = like + b"\x00" * (0x20 - len(like))
    out = bytearray(like[:0x20])
    struct.pack_into("<I", out, 0x00, pixel_off)
    struct.pack_into("<I", out, 0x04, hdr_palette_off if pal else 0)
    # keep w/h/bufw/fmt/palfmt + GE descriptor exactly as in the source texture
    struct.pack_into("<H", out, 0x0C, w)
    struct.pack_into("<H", out, 0x0E, h)
    struct.pack_into("<H", out, 0x10, bufw)
    out[0x12] = fmt
    out[0x13] = palfmt
    return bytes(out) + bytes(pal) + bytes(body)


def decode_embedded(data: bytes) -> list:
    """Scan *data* for embedded GE texture descriptors and decode each one.

    Returns a list of (name_suffix, width, height, rgba_bytes) tuples.
    name_suffix is a string like "tex00_32x32" suitable for a filename stem.
    rgba_bytes is raw RGBA8888 pixel data (width * height * 4 bytes).
    """
    descs = _find_descriptors(data)
    results = []
    for i, desc in enumerate(descs):
        try:
            w, h, rgba = _decode_tex_to_rgba(data, desc)
            name_suffix = f"tex{i:02d}_{w}x{h}"
            results.append((name_suffix, w, h, rgba))
        except Exception:
            pass  # skip malformed descriptors, matching prototype behaviour
    return results


# ============================================================
# replace_embedded — in-place inverse of _decode_tex_to_rgba
#   .psppve / .pspp3d embedded GE texture: layout is self-describing —
#   [16-byte desc header][palette ncol*4 @desc+0x14][pixels @desc+0x14+ncol*4].
#   Palette is RGBA8888 (palfmt byte at desc+5 == 3); pixels are 16x8-swizzled.
#   We overwrite ONLY the pixel region (palette kept) at its original offset.
# ============================================================

def _to_rgba_bytes(img, w, h):
    """PIL.Image OR raw RGBA bytes -> w*h*4 RGBA bytes. PIL images are converted
    to RGBA and resized to (w, h); raw bytes must already be exactly w*h*4."""
    if isinstance(img, (bytes, bytearray)):
        b = bytes(img)
        if len(b) != w * h * 4:
            raise ValueError(
                f"rgba bytes length {len(b)} != w*h*4 ({w * h * 4}) for {w}x{h}")
        return b
    im = img.convert("RGBA")
    if im.size != (w, h):
        im = im.resize((w, h))
    return im.tobytes("raw", "RGBA")


def _nearest_index(palette, color):
    """Index of palette entry nearest to RGBA `color` (squared euclidean, 4 ch).
    A pixel whose colour is already a palette entry maps back to itself exactly."""
    best_i, best_d = 0, None
    cr, cg, cb, ca = color
    for i, (pr, pg, pb, pa) in enumerate(palette):
        d = (pr - cr) ** 2 + (pg - cg) ** 2 + (pb - cb) ** 2 + (pa - ca) ** 2
        if best_d is None or d < best_d:
            best_i, best_d = i, d
            if d == 0:
                break
    return best_i


def _encode_indexed_embedded(rgba, w, h, bufw, psm, palette):
    """RGBA -> swizzled index bytes against EXISTING palette. Exact inverse of
    _decode_tex_to_rgba's pixel loop (row stride, low-nibble-first idx4, 16x8)."""
    px = [tuple(rgba[i:i + 4]) for i in range(0, w * h * 4, 4)]
    cache = {}

    def idx_of(color):
        v = cache.get(color)
        if v is None:
            v = _nearest_index(palette, color)
            cache[color] = v
        return v

    if psm == 5:                                   # idx8
        row = bufw
        rows = bytearray(row * h)
        for y in range(h):
            base = y * row
            for x in range(w):
                rows[base + x] = idx_of(px[y * w + x])
        return _swizzle(bytes(rows), row, h)
    else:                                          # idx4 (low nibble first)
        row = bufw // 2
        rows = bytearray(row * h)
        for y in range(h):
            base = y * row
            for x in range(0, w, 2):
                lo = idx_of(px[y * w + x]) & 0x0F
                hi = (idx_of(px[y * w + x + 1]) & 0x0F) if (x + 1) < w else 0
                rows[base + x // 2] = lo | (hi << 4)
        return _swizzle(bytes(rows), row, h)


def replace_embedded(data: bytes, index: int, img, w, h) -> bytes:
    """Replace the `index`-th embedded GE texture in a .psppve/.pspp3d in-place.

    `index` is the position in the list returned by decode_embedded (descriptors
    found by _find_descriptors, in file order). `img` is a PIL.Image or raw
    w*h*4 RGBA bytes. Re-encodes into the texture's EXISTING storage format
    (idx4/idx8), SAME width/height/bufferWidth and SAME 16x8 swizzle, mapping the
    image onto the texture's EXISTING (RGBA8888) palette by nearest colour, then
    overwrites ONLY the pixel region at its original file offset. The descriptor
    header and palette bytes are preserved, so the byte length is unchanged and
    decode->replace(that decode)->decode is pixel-exact.

    PIL images whose size differs from the texture are resized to the texture's
    real dimensions (resize-to-original policy); raw bytes must be exactly w*h*4.

    Returns new bytes (len == len(data)). Raises ValueError on a bad index,
    unsupported psm, or size mismatch — never partially writes `data`.
    """
    descs = _find_descriptors(data)
    if not (0 <= index < len(descs)):
        raise ValueError(f"texture index {index} out of range (0..{len(descs) - 1})")
    desc = descs[index]
    tw = struct.unpack_from("<H", data, desc)[0]
    th = struct.unpack_from("<H", data, desc + 2)[0]
    bufw = struct.unpack_from("<H", data, desc + 4)[0] or tw
    psm = data[desc + 6]
    if not (0 < tw <= 1024 and 0 < th <= 1024):
        raise ValueError(f"bad texture dims {tw}x{th}")
    if psm not in (4, 5):
        # Embedded textures in .psppve/.pspp3d are always indexed (idx4/idx8);
        # a direct-colour psm would store no palette and is not produced here.
        raise ValueError(f"unsupported embedded psm {psm} (idx4/idx8 only)")
    if (w, h) != (tw, th) and isinstance(img, (bytes, bytearray)):
        raise ValueError(
            f"rgba dims {w}x{h} != texture {tw}x{th}; resize the image first")

    ncol = 16 if psm == 4 else 256
    pal_off = desc + 0x14
    px_off = pal_off + ncol * 4
    row = bufw if psm == 5 else bufw // 2
    expect = row * th
    if px_off + expect > len(data):
        raise ValueError("pixel region out of range")

    rgba = _to_rgba_bytes(img, tw, th)
    palette = [tuple(data[pal_off + k * 4: pal_off + k * 4 + 4]) for k in range(ncol)]
    body = _encode_indexed_embedded(rgba, tw, th, bufw, psm, palette)
    if len(body) != expect:
        raise ValueError(f"encoded pixel size {len(body)} != {expect}")

    out = bytearray(data)
    out[px_off:px_off + expect] = body
    if len(out) != len(data):
        raise ValueError("internal length drift")
    return bytes(out)
