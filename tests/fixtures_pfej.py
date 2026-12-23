"""Synthetic Pursuit Force: Extreme Justice fixtures (no game bytes).

  make_sfo(disc_id, title)                     PARAM.SFO
  make_stf(files, layout, wrapper)             STF in 'head272' (PFEJ) or 'tail276' (PF1) layout, 'gzip' or 'raw'
  make_main_pak(files, ...)                    MAIN.PAK in the PFEJ tool's layout
  make_game_iso_pfej(path, pak_files, disc_id) ISO with PSP_GAME/PARAM.SFO, USRDIR/MAIN.PAK, UMD_DATA.BIN

The encoders here are written independently of pflib so the tests check pflib against them.
"""
import struct
import zlib

from tests.fixtures import make_iso

BUILD_PATH = b"X:\\Build\\PursuitForce2\\PakFile\\"


def make_sfo(disc_id="UCES00694", title="Synthetic Test Title", category="UG"):
    """Minimal PARAM.SFO: CATEGORY, DISC_ID, TITLE (utf-8 strings)."""
    items = [("CATEGORY", category), ("DISC_ID", disc_id), ("TITLE", title)]
    keys = bytearray()
    data = bytearray()
    index = bytearray()
    for k, v in items:
        raw = v.encode("utf-8") + b"\0"
        cap = (len(raw) + 3) // 4 * 4
        index += struct.pack("<HHIII", len(keys), 0x0204, len(raw), cap, len(data))
        keys += k.encode("ascii") + b"\0"
        data += raw + bytes(cap - len(raw))
    while len(keys) % 4:
        keys += b"\0"
    key_start = 20 + len(index)
    data_start = key_start + len(keys)
    return struct.pack("<4sIIII", b"\0PSF", 0x0101, key_start, data_start, len(items)) + bytes(index) + \
        bytes(keys) + bytes(data)


def gzip_member(payload, fname=b"Mission.stf", mtime=0x45A1B2C3, os_byte=0x0B):
    """gzip member with an FNAME field (like the PFEJ build tool's), level 9 deflate."""
    flg = 0x08 if fname else 0
    head = struct.pack("<BBBBIBB", 0x1F, 0x8B, 8, flg, mtime, 2, os_byte) + ((fname + b"\0") if fname else b"")
    co = zlib.compressobj(9, zlib.DEFLATED, -15, 9)
    body = co.compress(payload) + co.flush()
    return head + body + struct.pack("<II", zlib.crc32(payload) & 0xFFFFFFFF, len(payload) & 0xFFFFFFFF)


def stf_payload(files, layout="head272"):
    """FuTS payload. files: dict or [(name, bytes)]."""
    items = list(files.items()) if isinstance(files, dict) else list(files)
    n = len(items)
    if layout == "head272":
        pos = 0x10 + n * 272
        recs, data = bytearray(), bytearray()
        for name, blob in items:
            pad = (-pos) % 16
            data += b"\xBC" * pad
            pos += pad
            nb = name.encode("latin1")
            recs += nb + b"\0" + b"\xBC" * (255 - len(nb)) + struct.pack("<4I", 0xBCBCBCBC, pos, len(blob), 0)
            data += blob
            pos += len(blob)
        data += b"\xBC" * ((-pos) % 16)
        return struct.pack("<4sIII", b"FuTS", 0x10, 0, n) + bytes(recs) + bytes(data)
    data, recs = bytearray(), bytearray()
    for i, (name, blob) in enumerate(items):
        nb = name.encode("latin1")
        # PF1 tool records carry flags/runtime words; keep some non-zero values to check they survive
        recs += nb + bytes(256 - len(nb)) + struct.pack("<5I", 1, 0x10 + len(data), len(blob), 0, i)
        data += blob
    cat = 0x10 + len(data)
    return struct.pack("<4sIII", b"FuTS", cat, cat, n) + bytes(data) + bytes(recs)


def make_stf(files, layout="head272", wrapper="gzip", fname=b"Mission.stf"):
    p = stf_payload(files, layout)
    return gzip_member(p, fname=fname) if wrapper == "gzip" else p


def make_main_pak(files, header_tail=BUILD_PATH, data_order=None, gap_before=None, gap=0):
    """MAIN.PAK as the PFEJ tool writes it: build path at 0x0C, names padded to 4 in the string
    table, data aligned to 2048 and stored in `data_order` (indices; default directory order),
    an optional zero gap of `gap` bytes (multiple of 2048) before entry `gap_before`, and no
    padding after the last entry."""
    names = list(files)
    n = len(names)
    strtab = bytearray()
    name_off = []
    for nm in names:
        name_off.append(len(strtab))
        strtab += nm.encode("latin1") + b"\0"
        while len(strtab) % 4:
            strtab += b"\0"
    head = bytearray(b"\x02PAK" + struct.pack("<II", n, len(strtab)))
    head += header_tail[:0x8C - 12]
    head += bytes(0x8C - len(head))
    index_len = 0x8C + n * 16 + len(strtab)
    order = list(data_order) if data_order is not None else list(range(n))
    pos = index_len
    offs = [0] * n
    for i in order:
        pos = (pos + 2047) // 2048 * 2048
        if gap_before is not None and i == gap_before:
            pos += gap
        offs[i] = pos
        pos += len(files[names[i]])
    out = bytearray(head)
    for i, nm in enumerate(names):
        out += struct.pack("<4I", offs[i], len(files[nm]), 0x12F94C, name_off[i])
    out += strtab
    for i in order:
        out += bytes(offs[i] - len(out))
        out += files[names[i]]
    return bytes(out)


def make_game_iso_pfej(path, pak_files, disc_id="UCES00694", sfo=True, umd=True, pak_bytes=None, extra=None):
    """ISO with /PSP_GAME/PARAM.SFO (disc_id), /PSP_GAME/USRDIR/MAIN.PAK (pak_files) and UMD_DATA.BIN."""
    files = {"/PSP_GAME/USRDIR/MAIN.PAK": pak_bytes if pak_bytes is not None else make_main_pak(pak_files)}
    if sfo:
        files["/PSP_GAME/PARAM.SFO"] = make_sfo(disc_id)
    if umd:
        files["/UMD_DATA.BIN"] = ("%s-%s|0000000000000000|0001|G" % (disc_id[:4], disc_id[4:])).encode("ascii")
    if extra:
        files.update(extra)
    make_iso(path, files)
    return files["/PSP_GAME/USRDIR/MAIN.PAK"]


# --- M1: text, subtitles, fonts --------------------------------------------------------------

def make_datpsp(strings, dedup=False):
    """.datpsp: {u32 0, u32 N, u32 0x10, u32 0x10+4N}, N u32 offsets in UTF-16 units, UTF-16LE strings."""
    offs, blob, seen = [], b"", {}
    for s in strings:
        if dedup and s in seen:
            offs.append(seen[s])
            continue
        seen[s] = len(blob) // 2
        offs.append(len(blob) // 2)
        blob += s.encode("utf-16-le") + b"\0\0"
    n = len(strings)
    return struct.pack("<4I", 0, n, 0x10, 0x10 + 4 * n) + struct.pack("<%dI" % n, *offs) + blob


def make_sub(records):
    """.sub: {N, 0x14+16N, string units, 0xBCBCBCBC x2}, N {f32 start, f32 end, u32 off, u32 style},
    UTF-16LE strings each padded with 0xBC to 4 bytes. records: [(start, end, style, text)]."""
    n = len(records)
    head, blob = b"", b""
    for t0, t1, style, text in records:
        head += struct.pack("<ffII", t0, t1, len(blob) // 2, style)
        e = text.encode("utf-16-le") + b"\0\0"
        blob += e + b"\xbc" * (-len(e) % 4)
    return struct.pack("<5I", n, 0x14 + 16 * n, len(blob) // 2, 0xBCBCBCBC, 0xBCBCBCBC) + head + blob


def make_pspfnt(chars, name=b"Default"):
    """Minimal .pspfnt: texture set, font set, 96-byte font record and a 65536-entry s16 code map."""
    ts, fs, rec = 0x10, 0x20, 0x40
    cmap = rec + 96
    out = bytearray(cmap + 2 * 65536)
    struct.pack_into("<II", out, 0, ts, fs)
    struct.pack_into("<II", out, ts, 1, ts + 8)
    struct.pack_into("<II", out, fs, 1, fs + 8)
    struct.pack_into("<I", out, fs + 8, rec)
    out[rec:rec + len(name)] = name
    fields = [len(chars), 0, 0, 0, 20, 1, 0, 0, 65536, cmap, cmap, 0, 0, cmap]
    struct.pack_into("<14i", out, rec + 32, *fields)
    struct.pack_into("<%dh" % 65536, out, cmap, *([-1] * 65536))
    for i, c in enumerate(chars):
        struct.pack_into("<h", out, cmap + 2 * ord(c), i)
    return bytes(out)
