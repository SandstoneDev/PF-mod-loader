"""
pflib.sub - Pursuit Force: Extreme Justice movie subtitles / credits (data_psp/Movies/<movie>_<LANG>.sub).

The game builds "data_psp\\Movies\\%s_%s.sub" with the language suffix, loads the file whole and fixes
up two pointers (static analysis of the review ELF). Layout (all 88 review files round-trip):
  +0x00 u32 count N
  +0x04 u32 str_base  (== 0x14 + 16*N)
  +0x08 u32 str_units (UTF-16 code units of the string area; str_base + 2*str_units == file size)
  +0x0C u32 runtime pointer -> records  (file: 0xBCBCBCBC, uninitialised build-tool memory)
  +0x10 u32 runtime pointer -> strings  (file: 0xBCBCBCBC)
  +0x14 N x {f32 start, f32 end (seconds), u32 text_off (UTF-16 units from str_base), u32 style}
  strings: UTF-16LE NUL-terminated, each padded with 0xBC to a 4-byte boundary, never pooled.
style: 0 = movie subtitle; credits (Cred_*.sub): 2 = heading, 1 = line, 3 = gap after a block.
"""
import re
import struct

FILL = 0xBCBCBCBC
_HDR = 0x14


def is_sub(data: bytes) -> bool:
    if len(data) < _HDR:
        return False
    n, base, units = struct.unpack_from("<3I", data, 0)
    return n < 100000 and base == _HDR + 16 * n and base + 2 * units == len(data)


def read(data: bytes) -> dict:
    """{ptr_fill: (u32, u32), records: [{start, end, style, text}]}."""
    if not is_sub(data):
        raise ValueError("not a .sub subtitle file")
    n, base, _units, p0, p1 = struct.unpack_from("<5I", data, 0)
    recs = []
    for i in range(n):
        t0, t1, off, style = struct.unpack_from("<ffII", data, _HDR + 16 * i)
        p = base + 2 * off
        if p > len(data):
            raise ValueError("text offset out of range")
        q = p
        while q + 1 < len(data) and (data[q] or data[q + 1]):
            q += 2
        recs.append({"start": t0, "end": t1, "style": style,
                     "text": data[p:q].decode("utf-16-le", "surrogatepass")})
    return {"ptr_fill": (p0, p1), "records": recs}


def build(records, ptr_fill=(FILL, FILL)) -> bytes:
    """Rebuild from records ({text, start, end, style}). Float times are stored as f32."""
    n = len(records)
    base = _HDR + 16 * n
    out = bytearray(struct.pack("<5I", n, base, 0, *ptr_fill))
    blob = bytearray()
    for r in records:
        off = len(blob) // 2
        e = str(r["text"]).encode("utf-16-le", "surrogatepass") + b"\0\0"
        blob += e + b"\xbc" * (-len(e) % 4)
        out += struct.pack("<ffII", float(r["start"]), float(r["end"]), off, int(r.get("style", 0)))
    struct.pack_into("<I", out, 8, len(blob) // 2)
    return bytes(out + blob)


def encode(d: dict) -> bytes:
    """Inverse of read(); byte-exact for unmodified input."""
    return build(d["records"], tuple(d.get("ptr_fill", (FILL, FILL))))


def rebuild(orig: bytes, records) -> bytes:
    """New bytes of `orig` with edited records; keeps the original pointer fill words."""
    return build(records, read(orig)["ptr_fill"])


# ----------------------------- SRT -----------------------------
def _ts(t):
    ms = max(0, int(round(float(t) * 1000)))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def to_srt(d: dict) -> str:
    """SubRip text. A non-zero style is kept as a '{style=N}' prefix; an empty line of a text
    (credits use them, SubRip cannot) is written as a line '{}'."""
    out = []
    for i, r in enumerate(d["records"], 1):
        lines = r["text"].split("\n")
        body = "\n".join(l if l.strip() else EMPTY_LINE for l in lines)
        if r.get("style"):
            body = "{style=%d}" % r["style"] + body
        out.append("%d\n%s --> %s\n%s\n" % (i, _ts(r["start"]), _ts(r["end"]), body))
    return "\n".join(out)


EMPTY_LINE = "{}"
_TIME = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
_STYLE = re.compile(r"^\{style=(\d+)\}")


def _sec(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000.0


def from_srt(text: str):
    """Records from SubRip text (inverse of to_srt; times rounded to milliseconds)."""
    recs = []
    blocks = re.split(r"\r?\n[ \t]*\r?\n", text.replace("\ufeff", "").strip())
    for b in blocks:
        lines = b.split("\n")
        lines = [l[:-1] if l.endswith("\r") else l for l in lines]
        k = next((i for i, l in enumerate(lines) if _TIME.search(l)), None)
        if k is None:
            continue
        g = _TIME.search(lines[k]).groups()
        body = lines[k + 1:]
        style = 0
        if body:
            m = _STYLE.match(body[0])
            if m:
                style, body[0] = int(m.group(1)), body[0][m.end():]
        text_ = "\n".join("" if l.strip() == EMPTY_LINE else l for l in body)
        recs.append({"start": _sec(*g[:4]), "end": _sec(*g[4:]), "style": style, "text": text_})
    return recs
