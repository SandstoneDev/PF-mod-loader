"""
pflib.textdat — Pursuit Force localization string tables (Data/Text/*.dat).

Format (verified vs loader sub_4A8D8, all 210 files byte-exact):
  +0x00 u32 version (==2)
  +0x04 u32 flags   (==0x29)
  +0x08 u32 count N
  +0x0C N×u32 offsets (relative to string base; offset[0]==0, monotonic)
  string base = 0x0C + 4*N : N NUL-terminated strings, contiguous, index order.
String id = array index. Encoding is single-byte (Latin-1 here for lossless
round-trip; bytes 0xA5/0xB1 are PSP button/Memory-Stick glyphs — kept verbatim).
"""
import struct

VERSION, FLAGS = 2, 0x29


def is_textdat(data: bytes) -> bool:
    if len(data) < 12:
        return False
    ver, flags, n = struct.unpack_from("<III", data, 0)
    return ver == VERSION and flags == FLAGS and 0 <= n <= 100000 and 12 + 4 * n <= len(data)


def read(data: bytes) -> dict:
    if not is_textdat(data):
        raise ValueError("not a Text/*.dat string table")
    ver, flags, n = struct.unpack_from("<III", data, 0)
    offs = struct.unpack_from("<%dI" % n, data, 12)
    base = 12 + 4 * n
    strings = []
    for o in offs:
        start = base + o
        end = data.find(b"\x00", start)
        if end < 0:
            end = len(data)
        strings.append(data[start:end].decode("latin-1"))
    return {"version": ver, "flags": flags, "strings": strings}


def build(strings, version=VERSION, flags=FLAGS) -> bytes:
    """Rebuild a Text/*.dat from a list of strings (recomputes all offsets)."""
    blob = bytearray()
    offs = []
    for s in strings:
        offs.append(len(blob))
        blob += s.encode("latin-1") + b"\x00"
    out = bytearray(struct.pack("<III", version, flags, len(strings)))
    out += struct.pack("<%dI" % len(strings), *offs)
    return bytes(out) + bytes(blob)
