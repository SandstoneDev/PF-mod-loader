"""
pflib.inp_pfej - .inp writer in the Pursuit Force: Extreme Justice byte layout.

PFEJ uses the same INP tree format as PF1 (pflib.script.parse reads it unchanged: header {u8 1,
u32 root_off=8}, 20-byte nodes {parent, next, name, child, values}, 12-byte values {next, key,
value}, NUL strings). Only the byte layout written by the PFEJ build tool differs:
  * header filler and string alignment to 4 bytes use 0xBC (PF1: '###', no alignment);
  * strings are not pooled (PF1 shares one string pool);
  * objects are laid out breadth-first over the fields in offset order
    (node -> next, name, child, values; value -> next, key, value).
write() reproduces that order, so write(parse(x)) == x for Surfaces.INP of every PFEJ image.

serialize_like(orig, root) writes in the layout of an existing file, so editors keep the
layout of the file they edit (PF1 files stay byte-compatible with pflib.script.serialize).
"""
import struct
from collections import deque

from . import script as _script

PAD = 0xBC


def _align(buf):
    while len(buf) % 4:
        buf.append(PAD)


def write(root) -> bytes:
    """Serialise a pflib.script.Node in the PFEJ layout (BFS, 0xBC alignment, no string pool)."""
    buf = bytearray(b"\x01" + bytes([PAD]) * 3 + b"\0\0\0\0")
    # queue items: (kind, payload, patch offset of the pointer to this object)
    q = deque([("sibs", ([root], 0, 0), 4)])
    while q:
        kind, obj, patch = q.popleft()
        off = len(buf)
        struct.pack_into("<I", buf, patch, off)
        if kind == "str":
            buf += obj.encode("latin1") + b"\0"
            _align(buf)
        elif kind == "sibs":
            sibs, i, parent_off = obj
            nd = sibs[i]
            buf += b"\0" * 20
            struct.pack_into("<I", buf, off, parent_off)
            if i + 1 < len(sibs):
                q.append(("sibs", (sibs, i + 1, parent_off), off + 4))
            if nd.name is not None:
                q.append(("str", nd.name, off + 8))
            if nd.children:
                q.append(("sibs", (nd.children, 0, off), off + 0xC))
            if nd.pairs:
                q.append(("vals", (nd.pairs, 0), off + 0x10))
        else:  # vals
            pairs, i = obj
            k, v = pairs[i]
            buf += b"\0" * 12
            if i + 1 < len(pairs):
                q.append(("vals", (pairs, i + 1), off))
            q.append(("str", "" if k is None else str(k), off + 4))
            q.append(("str", "" if v is None else str(v), off + 8))
    return bytes(buf)


serialize = write


def layout_flavor(data: bytes) -> str:
    """'pfej' (0xBC filler) | 'pf1' ('###' filler) | 'other'."""
    if data[1:4] == b"\xbc\xbc\xbc":
        return "pfej"
    if data[1:4] == b"###":
        return "pf1"
    return "other"


def serialize_like(orig: bytes, root, default="pf1") -> bytes:
    """Write `root` in the byte layout of `orig` (PFEJ writer for PFEJ files, pflib.script otherwise).
    A tree equal to parse(orig) gives `orig` back for PFEJ files."""
    flavor = layout_flavor(orig) if orig else default
    if flavor == "other":
        flavor = default
    return write(root) if flavor == "pfej" else _script.serialize(root)


def serialize_for(profile, root) -> bytes:
    """Write a NEW file in the layout of the profile (GameProfile.inp_flavor)."""
    return write(root) if getattr(profile, "inp_flavor", "pf1") == "pfej" else _script.serialize(root)
