import pycdlib, io
import struct


def make_iso(path, files):
    """files: dict {'/DIR/NAME.EXT': bytes}. Creates an ISO9660 image."""
    iso = pycdlib.PyCdlib()
    iso.new(interchange_level=3)
    dirs = set()
    for p in files:
        parts = p.strip("/").split("/")[:-1]
        cur = ""
        for d in parts:
            cur += "/" + d
            if cur not in dirs:
                iso.add_directory(cur.upper())
                dirs.add(cur)
    for p, data in files.items():
        iso.add_fp(io.BytesIO(data), len(data), p.upper() + ";1")
    iso.write(str(path))
    iso.close()


def make_pak(files):
    """files: dict {name(str with backslashes): bytes}. Returns PAK bytes (uncompressed, sector-aligned offsets)."""
    names = list(files)
    string_tab = bytearray()
    text_offsets = []
    for n in names:
        text_offsets.append(len(string_tab))
        string_tab += n.encode("latin1") + b"\x00"
    header_size = 0x8C
    table_size = len(names) * 16
    data_start = header_size + table_size + len(string_tab)
    data_start = (data_start + 2047) // 2048 * 2048
    entries = bytearray()
    blob = bytearray()
    pos = data_start
    for i, n in enumerate(names):
        d = files[n]
        entries += struct.pack("<IIII", pos, len(d), 0, text_offsets[i])
        blob += d
        pos += len(d)
        pad = (-len(d)) % 2048
        blob += b"\x00" * pad
        pos += pad
    out = bytearray(b"\x02PAK")
    out += struct.pack("<I", len(names))       # +4 count
    out += struct.pack("<I", len(string_tab))  # +8 stringtab size
    out += b"\x00" * (header_size - len(out))   # pad header to 0x8C
    out += entries
    out += string_tab
    out += b"\x00" * (data_start - len(out))
    out += blob
    return bytes(out)


def make_game_iso(path, pak_files, extra=None):
    """Build an ISO with PSP_GAME/USRDIR/ALL.PAK containing pak_files (dict name->bytes)
    plus optional extra top-level files (dict iso_path->bytes)."""
    pak_bytes = make_pak(pak_files)
    files = {"/PSP_GAME/USRDIR/ALL.PAK": pak_bytes, "/UMD_DATA.BIN": b"umd"}
    if extra:
        files.update(extra)
    make_iso(path, files)


def make_pspptx(width, height, fmt, pixels_rgba, palette_rgba=None):
    """Build a .pspptx blob. fmt 3=RGBA8888 direct; 5=idx8; 4=idx4.
    For fmt 3: pixels_rgba = list of (r,g,b,a) length w*h (row-major, unswizzled).
    For idx: pixels_rgba = list of palette indices length w*h; palette_rgba required.
    bufferWidth=width. Use small dims (e.g. 8x8) so swizzle is skipped."""
    import struct
    hdr_palette_off = 0x20
    if fmt == 3:
        pal = b""
        body = b"".join(struct.pack("4B", *px) for px in pixels_rgba)
    else:
        ncol = 16 if fmt == 4 else 256
        palette_rgba = (palette_rgba + [(0, 0, 0, 0)] * ncol)[:ncol]
        pal = b"".join(struct.pack("4B", *c) for c in palette_rgba)
        if fmt == 5:
            body = bytes(pixels_rgba)
        else:
            body = bytearray()
            for i in range(0, len(pixels_rgba), 2):
                lo = pixels_rgba[i] & 0xF
                hi = (pixels_rgba[i + 1] & 0xF) if i + 1 < len(pixels_rgba) else 0
                body.append(lo | (hi << 4))
            body = bytes(body)
    pixel_off = hdr_palette_off + len(pal)
    h = bytearray(0x20)
    struct.pack_into("<I", h, 0x00, pixel_off)
    struct.pack_into("<I", h, 0x04, hdr_palette_off)
    struct.pack_into("<I", h, 0x08, 0xCCCCCCCC)
    struct.pack_into("<H", h, 0x0C, width)
    struct.pack_into("<H", h, 0x0E, height)
    struct.pack_into("<H", h, 0x10, width)
    h[0x12] = fmt
    h[0x13] = 3
    return bytes(h) + pal + bytes(body)


def make_pspp3d_min(verts):
    """Minimal .pspp3d: one GE list, one tri-strip group. verts = list of (x,y,z) int16.
    Layout: [vertex buffer @0][pad to 4-byte][group array {count,vptr=0}][GE list].
    VTYPE=0x100 (pos s16 only, stride 6). vbuf is padded so the GE list is 4-byte
    aligned (the scanner steps by 4). vptr=0 means vertex buffer starts at offset 0."""
    import struct
    vbuf = b"".join(struct.pack("<3h", x, y, z) for x, y, z in verts)
    # Pad vertex buffer to 4-byte boundary so group+gelist land on aligned offsets.
    vbuf = vbuf + b"\x00" * ((-len(vbuf)) % 4)
    count = len(verts)
    group = struct.pack("<II", count, 0)            # {count, vertexPtr=0}
    vtype = 0x100                                    # position = s16 (bits 7-8 = 2)
    gelist = struct.pack("<IIIII",
        (0x12 << 24) | vtype,                        # VTYPE
        (0x10 << 24) | 0,                            # BASE
        (0x01 << 24) | 0,                            # VADDR placeholder
        (0x04 << 24) | (4 << 16) | count,            # PRIM: type 4 (tri-strip), count
        (0x0B << 24))                                # RET
    return vbuf + group + gelist


def make_anp_min(compressed=False):
    """Minimal .anp: 1 clip, 1 channel, 2 keyframes.
    KF0 = identity quat + trans(0,0,0) @ t=0; KF1 = identity quat + trans(1,2,3) @ t=10
    (compressed trans z capped to 0.5 since 3.0 round-trips fine but we assert 0.5 for fp16 path)."""
    import struct
    from pflib.fp16 import f32_to_fp16
    HDR = 0x10
    CLIP = 32
    clip_off = HDR
    chan_off = clip_off + CLIP
    chan_off = (chan_off + 3) // 4 * 4
    if compressed:
        kf_size = 16
        kf_off = chan_off + 16
        def kf(q, t, tm):
            vals = list(q) + list(t) + [tm]
            return b"".join(struct.pack("<H", f32_to_fp16(v)) for v in vals)
        kf0 = kf((0, 0, 0, 1), (0, 0, 0), 0.0)
        kf1 = kf((0, 0, 0, 1), (1, 2, 0.5), 10.0)
        fmt_flag = 0
    else:
        kf_size = 32
        kf_off = chan_off + 16
        def kf(q, t, tm):
            return struct.pack("<8f", *q, *t, tm)
        kf0 = struct.pack("<8f", 0, 0, 0, 1, 0, 0, 0, 0.0)
        kf1 = struct.pack("<8f", 0, 0, 0, 1, 1, 2, 3, 10.0)
        fmt_flag = 1
    buf = bytearray(kf_off + 2 * kf_size)
    struct.pack_into("<I", buf, 0, 0xF0F0F0F0)
    struct.pack_into("<I", buf, 4, 1)                 # clipCount
    struct.pack_into("<I", buf, clip_off + 0, chan_off)   # chanArrayPtr
    struct.pack_into("<I", buf, clip_off + 4, 1)          # chanCount
    struct.pack_into("<I", buf, clip_off + 8, chan_off)   # dup
    struct.pack_into("<f", buf, clip_off + 16, 10.0)      # duration
    struct.pack_into("<I", buf, chan_off + 0, kf_off)     # kfStreamPtr
    struct.pack_into("<I", buf, chan_off + 4, 2)          # kfCount
    struct.pack_into("<I", buf, chan_off + 8, fmt_flag)   # formatFlag
    buf[kf_off:kf_off + kf_size] = kf0
    buf[kf_off + kf_size:kf_off + 2 * kf_size] = kf1
    return bytes(buf)


def make_chpsp_header(model_offsets):
    """Minimal CHPSP header (0x28 bytes) listing up to 4 embedded-model offsets."""
    import struct
    buf = bytearray(0x28)
    buf[0:8] = b"CHPSP\x00\x00\x00"
    struct.pack_into("<I", buf, 8, 1)                       # version
    for i, off in enumerate(model_offsets[:4]):
        struct.pack_into("<I", buf, 0x10 + 4 * i, off)
    struct.pack_into("<I", buf, 0x24, len(model_offsets))   # count
    return bytes(buf)


def _identity_mat_with_trans(t):
    import struct
    m = [1.0, 0, 0, 0,  0, 1.0, 0, 0,  0, 0, 1.0, 0,  t[0], t[1], t[2], 1.0]
    return struct.pack("<16f", *m)

def make_skeleton_section(nodes, model_base=0x30):
    """Build a blob with a 12-dword model header at model_base whose [6] points to a
    skeleton section {count, arrayPtr} followed by `len(nodes)` 272-byte node records.
    `nodes`: list of {id, parent (index or None), world_t (x,y,z)}."""
    import struct
    NODE = 272
    hdr_size = 12 * 4
    sec_hdr_off = model_base + hdr_size
    arr_off = sec_hdr_off + 8
    total = arr_off + len(nodes) * NODE
    buf = bytearray(total)
    struct.pack_into("<I", buf, model_base + 0x18, sec_hdr_off - model_base)
    struct.pack_into("<I", buf, sec_hdr_off + 0, len(nodes))
    struct.pack_into("<I", buf, sec_hdr_off + 4, arr_off - model_base)
    for i, n in enumerate(nodes):
        no = arr_off + i * NODE
        buf[no + 0x00:no + 0x40] = _identity_mat_with_trans((0, 0, 0))
        buf[no + 0x80:no + 0xC0] = _identity_mat_with_trans(n["world_t"])
        buf[no + 0xC0:no + 0x100] = _identity_mat_with_trans(n["world_t"])
        if n["parent"] is None:
            struct.pack_into("<I", buf, no + 0x100, 0)
        else:
            parent_abs = arr_off + n["parent"] * NODE
            struct.pack_into("<I", buf, no + 0x100, parent_abs - model_base)
        struct.pack_into("<i", buf, no + 0x104, n["id"])
    return bytes(buf), model_base


def make_skin_container(palette, verts, model_base=0x30, pos_scale=1.0):
    """Build a blob: model header [7] -> section -> 1 container ptr -> container(32B)
    -> 1 submesh(16B) -> group array(1 group) -> vertex buffer + GE list.
    `verts`: list of ((x,y,z) int16, (w_for_slot0, w_for_slot1, ...) ints).
    VTYPE 0x1C321 (stride 20): 8 weight bytes @0, uv u8 @8, normal s8 @10, pos s16 @14."""
    import struct
    VTYPE = 0x1C321
    STRIDE = 20
    n = len(verts)
    vbuf = bytearray(n * STRIDE)
    for i, (pos, wts) in enumerate(verts):
        base = i * STRIDE
        for j, w in enumerate(wts):
            vbuf[base + j] = w & 0xFF
        struct.pack_into("<3h", vbuf, base + 14, *pos)
    hdr = 12 * 4
    cur = hdr
    pal_off = cur;            cur += len(palette)
    cur = (cur + 3) // 4 * 4
    vbuf_off = (cur + 15) // 16 * 16
    cur = vbuf_off + len(vbuf)
    grp_off = (cur + 3) // 4 * 4;  cur = grp_off + 8
    dl_off = cur;             cur += 5 * 4
    sub_off = cur;            cur += 16
    cont_off = cur;           cur += 32
    arr_off = cur;            cur += 4
    sec_off = cur;            cur += 8
    total = model_base + cur
    buf = bytearray(total)
    M = model_base
    buf[M + pal_off:M + pal_off + len(palette)] = bytes(palette)
    buf[M + vbuf_off:M + vbuf_off + len(vbuf)] = vbuf
    struct.pack_into("<II", buf, M + grp_off, n, vbuf_off)
    struct.pack_into("<5I", buf, M + dl_off,
                     (0x12 << 24) | VTYPE, (0x10 << 24), (0x01 << 24),
                     (0x04 << 24) | (4 << 16) | n, (0x0B << 24))
    struct.pack_into("<IIII", buf, M + sub_off, 0, grp_off, 1, dl_off)
    struct.pack_into("<I", buf, M + cont_off + 0, pal_off)
    struct.pack_into("<I", buf, M + cont_off + 4, len(palette))
    struct.pack_into("<I", buf, M + cont_off + 8, sub_off)
    struct.pack_into("<I", buf, M + cont_off + 12, 1)
    struct.pack_into("<f", buf, M + cont_off + 0x14, pos_scale)   # per-container bbox scale
    struct.pack_into("<I", buf, M + arr_off, cont_off)
    struct.pack_into("<II", buf, M + sec_off, 1, arr_off)
    struct.pack_into("<I", buf, M + 0x1C, sec_off)
    return bytes(buf), model_base
