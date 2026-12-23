"""
pflib.script — Pursuit Force .inp tree codec.

Public API:
  Node      — tree node: .name (str), .pairs (ordered list[[key,val]]), .children (list[Node])
              .values — dict-like view over .pairs (write-through; collapses duplicate keys)
  parse(data) -> Node
  write(node) / serialize(node) -> bytes
  find(node, name) -> Node|None

Both the cooked text-tree files (b"\\x01###...") and the "binary variant"
(weapons/Surfaces/VehicleStats/CameraEditor — b"\\x01" + inline root) share ONE
format: header {u8 flag=1; u32 root_off=8}, 20-byte nodes {parent,next,name,child,
values}, 12-byte value records {next,key,value}; all values are inline NUL strings.
Duplicate keys are common (CameraEditor has 1155), so .pairs preserves order+dups;
.values is only a convenience dict view.
"""
import struct
from collections.abc import MutableMapping

MAGIC = b"\x01###"


class _ValuesView(MutableMapping):
    """Dict-like facade over a node's ordered .pairs (write-through)."""
    __slots__ = ("_p",)

    def __init__(self, pairs):
        self._p = pairs

    def __getitem__(self, k):
        val = None
        found = False
        for kk, vv in self._p:        # last-wins (matches the old dict semantics)
            if kk == k:
                val = vv
                found = True
        if not found:
            raise KeyError(k)
        return val

    def __setitem__(self, k, v):
        last = None
        for i, pair in enumerate(self._p):
            if pair[0] == k:
                last = i
        if last is None:
            self._p.append([k, v])
        else:
            self._p[last][1] = v

    def __delitem__(self, k):
        for i, pair in enumerate(self._p):
            if pair[0] == k:
                del self._p[i]
                return
        raise KeyError(k)

    def __iter__(self):
        seen = set()
        for k, _ in self._p:
            if k not in seen:
                seen.add(k)
                yield k

    def __len__(self):
        return len({k for k, _ in self._p})


class Node:
    __slots__ = ("name", "pairs", "children")

    def __init__(self, name=None):
        self.name = name
        self.pairs = []       # ordered list of [key, value] (preserves duplicates)
        self.children = []

    @property
    def values(self):
        return _ValuesView(self.pairs)

    @values.setter
    def values(self, d):
        if isinstance(d, dict):
            self.pairs = [[k, v] for k, v in d.items()]
        else:
            self.pairs = [[k, v] for k, v in d]

    def to_dict(self):
        d = {"name": self.name}
        if self.pairs:
            d["pairs"] = [[k, v] for k, v in self.pairs]
        if self.children:
            d["children"] = [c.to_dict() for c in self.children]
        return d


# ----------------------------- PARSE -----------------------------
def parse(data: bytes) -> Node:
    # Both variants: byte 0 == 0x01 and root-node offset (@+4) == 8.
    if len(data) < 8 or data[0] != 0x01 or struct.unpack_from("<I", data, 4)[0] != 8:
        raise ValueError(f"not an .inp (expected 0x01 + root offset 8, got {data[:8]!r})")
    n = len(data)
    u = lambda o: struct.unpack_from("<I", data, o)[0] if 0 <= o and o + 4 <= n else 0

    def cstr(o):
        if not o or o >= n:
            return None
        e = data.find(b"\x00", o)
        if e < 0:
            e = n
        return data[o:e].decode("latin1")

    def read_vlist(o):
        out = []
        seen = set()
        while o and o not in seen and o < n:
            seen.add(o)
            key = cstr(u(o + 4))
            val = cstr(u(o + 8))
            if key is not None:
                out.append([key, val])
            o = u(o)  # +0 = next
        return out

    def read_node(o):
        nd = Node(cstr(u(o + 8)))           # +8 name
        nd.pairs = read_vlist(u(o + 16))    # +16 value-list (ordered, keeps dups)
        c = u(o + 12)                       # +12 first child
        seen = set()
        while c and c not in seen and c < n:
            seen.add(c)
            nd.children.append(read_node(c))
            c = u(c + 4)                    # +4 next sibling
        return nd

    return read_node(u(4))


# --------------------------- SERIALIZE ---------------------------
def serialize(root: Node) -> bytes:
    buf = bytearray(MAGIC + b"\x00\x00\x00\x00")   # +4 root offset patched later
    strpool = {}

    def put_str(s):
        if s is None:
            return 0
        if s in strpool:
            return strpool[s]
        off = len(buf)
        buf.extend(s.encode("latin1") + b"\x00")
        strpool[s] = off
        return off

    def put_vlist(pairs):
        if not pairs:
            return 0
        offs = []
        for k, v in pairs:
            off = len(buf)
            buf.extend(b"\x00" * 12)
            struct.pack_into("<I", buf, off + 4, put_str(k))
            struct.pack_into("<I", buf, off + 8, put_str("" if v is None else str(v)))
            offs.append(off)
        for i, o in enumerate(offs):
            struct.pack_into("<I", buf, o, offs[i + 1] if i + 1 < len(offs) else 0)
        return offs[0]

    def put_node(nd):
        off = len(buf)
        buf.extend(b"\x00" * 20)
        name_off = put_str(nd.name)
        vlist_off = put_vlist(nd.pairs)
        child_offs = [put_node(c) for c in nd.children]
        for i, co in enumerate(child_offs):
            struct.pack_into("<I", buf, co + 0, off)  # parent back-ref
            struct.pack_into("<I", buf, co + 4, child_offs[i + 1] if i + 1 < len(child_offs) else 0)
        struct.pack_into("<I", buf, off + 8, name_off)
        struct.pack_into("<I", buf, off + 12, child_offs[0] if child_offs else 0)
        struct.pack_into("<I", buf, off + 16, vlist_off)
        return off

    root_off = put_node(root)
    struct.pack_into("<I", buf, 4, root_off)
    return bytes(buf)


write = serialize


def find(node, name):
    """Depth-first search for the first descendant (incl. node) with .name == name."""
    if node.name == name:
        return node
    for c in node.children:
        r = find(c, name)
        if r is not None:
            return r
    return None
