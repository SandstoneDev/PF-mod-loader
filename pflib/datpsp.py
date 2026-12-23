"""
pflib.datpsp - Pursuit Force: Extreme Justice string tables (*.datpsp, UTF-16LE).

Successor of the PF1 Text/*.dat table (pflib.textdat). Layout (every .datpsp of the review,
EU, USA and demo images round-trips byte-exactly):
  +0x00 u32 version   (0 in every known file)
  +0x04 u32 count N
  +0x08 u32 table_off (always 0x10)
  +0x0C u32 str_base  (== table_off + 4*N)
  +table_off  N x u32 offsets in UTF-16 code units from str_base (not bytes)
  +str_base   UTF-16LE NUL-terminated strings
Identical strings may share one offset: the build tool either pools duplicates ('dedup') or not
('none'). read() detects the mode and build() reproduces it, so encode(read(x)) == x.

String id = array index. The language files of one table (<Name>_<LANG>.datpsp: EN/FR/GE/IT/SP/
DU/DA/FI/NO/PO/SW in Europe, AM/FR/SP in the USA) are parallel by id.
"""
import os
import re
import struct

HDR = 0x10
_NAME = re.compile(r"^(.+)_([A-Za-z]{2})\.datpsp$", re.I)


def is_datpsp(data: bytes) -> bool:
    if len(data) < HDR:
        return False
    _ver, n, t, b = struct.unpack_from("<4I", data, 0)
    return t == HDR and n < 100000 and b == HDR + 4 * n and b <= len(data)


def _units(s):
    return len(s.encode("utf-16-le", "surrogatepass")) // 2


def read(data: bytes) -> dict:
    """{version, strings, offsets, pooling: 'none'|'dedup'|'custom', tail}."""
    if not is_datpsp(data):
        raise ValueError("not a .datpsp string table")
    ver, n, t, b = struct.unpack_from("<4I", data, 0)
    offs = list(struct.unpack_from("<%dI" % n, data, t))
    strings = []
    for o in offs:
        p = b + 2 * o
        if p > len(data):
            raise ValueError("string offset out of range")
        q = p
        while q + 1 < len(data) and (data[q] or data[q + 1]):
            q += 2
        strings.append(data[p:q].decode("utf-16-le", "surrogatepass"))
    end = b
    if offs:
        m = max(range(n), key=lambda i: offs[i])
        end = min(len(data), b + 2 * (offs[m] + _units(strings[m]) + 1))
    return {"version": ver, "strings": strings, "offsets": offs,
            "pooling": _detect_pooling(strings, offs), "tail": data[end:]}


def _layout(strings, pooling):
    offs, pool, cur = [], {}, 0
    for s in strings:
        if pooling == "dedup" and s in pool:
            offs.append(pool[s])
            continue
        pool[s] = cur
        offs.append(cur)
        cur += _units(s) + 1
    return offs


def _detect_pooling(strings, offs):
    for mode in ("none", "dedup"):
        if _layout(strings, mode) == offs:
            return mode
    return "custom"


def build(strings, version=0, pooling="none", offsets=None, tail=b"") -> bytes:
    """Encode a string list. pooling: 'none' | 'dedup' | 'custom' (needs the original offsets)."""
    strings = [str(s) for s in strings]
    n = len(strings)
    if pooling == "custom":
        if offsets is None or len(offsets) != n:
            raise ValueError("custom pooling needs the original offsets")
        offs = list(offsets)
        size = max((o + _units(s) + 1 for o, s in zip(offs, strings)), default=0)
        blob = bytearray(2 * size)
        for o, s in zip(offs, strings):
            e = s.encode("utf-16-le", "surrogatepass") + b"\0\0"
            blob[2 * o:2 * o + len(e)] = e
    else:
        offs = _layout(strings, pooling)
        blob = bytearray()
        seen = set()
        for o, s in zip(offs, strings):
            if o in seen:
                continue
            seen.add(o)
            blob += s.encode("utf-16-le", "surrogatepass") + b"\0\0"
    out = struct.pack("<4I", version, n, HDR, HDR + 4 * n) + struct.pack("<%dI" % n, *offs)
    return out + bytes(blob) + bytes(tail)


def encode(d: dict) -> bytes:
    """Inverse of read(); byte-exact for unmodified input."""
    return build(d["strings"], d["version"], d["pooling"], d.get("offsets"), d.get("tail", b""))


def rebuild(orig: bytes, strings) -> bytes:
    """New bytes of `orig` with `strings` (same count). Unchanged strings give the original bytes.
    A 'custom' pooled file that changed falls back to 'dedup' (offsets are recomputed)."""
    d = read(orig)
    strings = [str(s) for s in strings]
    if len(strings) != len(d["strings"]):
        raise ValueError("count mismatch: %d != %d" % (len(strings), len(d["strings"])))
    if strings == d["strings"]:
        return encode(d)
    pooling = d["pooling"] if d["pooling"] != "custom" else "dedup"
    return build(strings, d["version"], pooling, tail=d["tail"])


def lang_of(name: str):
    """'Common_AM.DATPSP' -> ('Common', 'AM'); None if the name has no _XX suffix."""
    m = _NAME.match(os.path.basename(str(name).replace("\\", "/")))
    return (m.group(1), m.group(2).upper()) if m else None
