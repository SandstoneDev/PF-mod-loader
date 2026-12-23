"""
pflib.pak - the PAK container (PF1 ALL.PAK / MusicPSP.pak, PFEJ MAIN.PAK).

Header 0x8C: magic 02 'PAK', u32 count, u32 string-table size, then tool data at 0x0C..0x8B
(PFEJ: the original build path of the PAK tool, containing 'PursuitForce2', and extra words;
PF1 has non-zero bytes there too). The default repack zeroes that range (the PF1 behaviour
since the start); repack(keep_header=True) keeps it.
Directory at 0x8C: count x 16 bytes {offset, size, misc, name_offset} (LE).
String table follows the directory. Data is uncompressed, entry starts aligned to 2048.
The "index" of a PAK is header + directory + string table (index_size bytes).

Everything here streams: unpack reads the index and then each entry by offset (in offset
order), repack writes the result straight to the output file. Neither loads the PAK.
"""
import os
import struct

MAGIC = b"\x02PAK"
HEADER_SIZE = 0x8C
SECTOR = 2048
CHUNK = 1 << 20
INDEX_SUFFIX = ".index.bin"


def index_size(head: bytes) -> int:
    """Bytes of header + directory + string table, from the first 12 bytes of a PAK."""
    if head[:4] != MAGIC:
        raise ValueError("not a PAK")
    count, strsz = struct.unpack_from("<II", head, 4)
    return HEADER_SIZE + count * 16 + strsz


def read_index(data):
    """[{name, offset, size, misc}] in directory order, from the PAK bytes or its index."""
    assert data[:4] == MAGIC, "not a PAK"
    count = struct.unpack_from("<I", data, 4)[0]
    str_tab = HEADER_SIZE + count * 16
    entries = []
    for i in range(count):
        off, size, misc, toff = struct.unpack_from("<IIII", data, HEADER_SIZE + i * 16)
        end = data.index(b"\x00", str_tab + toff)
        name = data[str_tab + toff:end].decode("latin1")
        entries.append({"name": name, "offset": off, "size": size, "misc": misc})
    return entries


def _read_index_fp(f):
    head = f.read(16)
    if len(head) < 12:
        raise ValueError("not a PAK")
    n = index_size(head)
    rest = f.read(n - len(head)) if n > len(head) else b""
    idx = (head + rest)[:n]
    if len(idx) < n:
        raise ValueError("PAK index truncated")
    return idx


def read_index_file(path) -> bytes:
    """Index bytes (header + directory + string table) of a PAK file or of a saved '<pak>.index.bin'."""
    with open(path, "rb") as f:
        return _read_index_fp(f)


def _dst(out_dir, name):
    """Safe path of entry `name` under out_dir, or None when nothing usable is left. Segments '',
    '.', '..' and any segment with ':' (drive letters) are dropped, as in stf.extract_all; the
    result is checked to stay inside out_dir (ValueError otherwise)."""
    parts = [s for s in name.replace("\\", "/").split("/") if s not in ("", ".", "..") and ":" not in s]
    if not parts:
        return None
    dst = os.path.join(out_dir, *parts)
    base = os.path.abspath(out_dir)
    if os.path.commonpath([base, os.path.abspath(dst)]) != base:
        raise ValueError("PAK entry escapes the folder: %r" % (name,))
    return dst


def _copy(src, dst, n):
    while n > 0:
        b = src.read(min(CHUNK, n))
        if not b:
            raise EOFError("PAK truncated")
        dst.write(b)
        n -= len(b)


def unpack(pak_path, out_dir, progress=None, index_out=None):
    """Extract every entry to out_dir/<name with '/'>. Streams: index first, then entries in offset
    order. Returns the names in directory order. progress(done, total) per entry.
    index_out: optional path to save the index bytes ('<pak>.index.bin')."""
    with open(pak_path, "rb") as f:
        idx = _read_index_fp(f)
        entries = read_index(idx)
        if index_out is not None:
            with open(index_out, "wb") as o:
                o.write(idx)
        total = len(entries)
        # a name listed twice: the later directory entry wins (as when writing in directory order)
        last = {}
        for i, e in enumerate(entries):
            last[_dst(out_dir, e["name"])] = i
        order = sorted(range(total), key=lambda i: (entries[i]["offset"], i))
        made = set()
        for done, i in enumerate(order, 1):
            e = entries[i]
            dst = _dst(out_dir, e["name"])
            if dst is not None and last[dst] == i:
                d = os.path.dirname(dst)
                if d not in made:
                    os.makedirs(d, exist_ok=True)
                    made.add(d)
                f.seek(e["offset"])
                with open(dst, "wb") as o:
                    _copy(f, o, e["size"])
            if progress is not None:
                progress(done, total)
    return [e["name"] for e in entries]


def _size(working_dir, name, fallback=None):
    """(source, size) of entry `name`: the working file, else fallback(name) -> (path, offset, size)
    when given (a lazy project reads unedited entries from the image), else an empty entry."""
    wf = _dst(working_dir, name)
    if wf is not None and os.path.isfile(wf):
        return wf, os.path.getsize(wf)
    if wf is not None and fallback is not None:
        fb = fallback(name)
        if fb is not None:
            return fb, fb[2]
    return wf, 0


def _write_entry(o, wf, size):
    if size:
        if isinstance(wf, tuple):           # (path, offset, size) of a range in another file
            with open(wf[0], "rb") as src:
                src.seek(wf[1])
                _copy(src, o, size)
            return
        with open(wf, "rb") as src:
            _copy(src, o, size)


def repack(working_dir, orig, out_pak, keep_header=False, fallback=None):
    """Rebuild a PAK from the files under working_dir (missing file -> empty entry).

    orig: the original PAK or its '<pak>.index.bin' (only the index is read).
    keep_header=False (PF1 default, unchanged output): fresh string table, header 0x0C..0x8B zeroed,
      entries in directory order, every entry padded to 2048.
    keep_header=True (PFEJ): the original layout is kept - header bytes, string table and name
      offsets verbatim, data in the original offset order with the original gaps between entries,
      no padding after the last entry. An unedited mount rebuilds the PAK byte for byte.
    fallback(name) -> (path, offset, size) | None: source of an entry missing in working_dir
      (lazy projects); without it a missing file gives an empty entry.
    The output is written as a stream (no PAK-sized buffer)."""
    idx = read_index_file(orig)
    ents = read_index(idx)
    count = len(ents)
    if keep_header:
        _repack_keep(working_dir, idx, ents, out_pak, fallback)
        return
    str_tab = bytearray()
    text_offsets = []
    for e in ents:
        text_offsets.append(len(str_tab))
        str_tab += e["name"].encode("latin1") + b"\x00"
    data_start = HEADER_SIZE + count * 16 + len(str_tab)
    data_start = (data_start + SECTOR - 1) // SECTOR * SECTOR
    plan = []
    directory = bytearray()
    pos = data_start
    for i, e in enumerate(ents):
        wf, size = _size(working_dir, e["name"], fallback)
        directory += struct.pack("<IIII", pos, size, e["misc"], text_offsets[i])
        pad = (-size) % SECTOR
        plan.append((wf, size, pad))
        pos += size + pad
    head = bytearray(MAGIC) + struct.pack("<II", count, len(str_tab))
    head += b"\x00" * (HEADER_SIZE - len(head))
    with open(out_pak, "wb") as o:
        o.write(head)
        o.write(directory)
        o.write(str_tab)
        o.write(b"\x00" * (data_start - (HEADER_SIZE + len(directory) + len(str_tab))))
        for wf, size, pad in plan:
            _write_entry(o, wf, size)
            if pad:
                o.write(b"\x00" * pad)


def _align(n):
    return (n + SECTOR - 1) // SECTOR * SECTOR


def _repack_keep(working_dir, idx, ents, out_pak, fallback=None):
    count = len(ents)
    dir_end = HEADER_SIZE + count * 16
    # zero-size entries share the offset of the next entry and come first there
    order = sorted(range(count), key=lambda i: (ents[i]["offset"], ents[i]["size"] != 0, i))
    # Original gap before each entry, beyond the 2048 alignment of the previous end (PFEJ EU/USA/
    # review MAIN.PAK carry one ~17 MB zero gap); reproduced so an unedited PAK is byte-identical.
    gaps = [0] * count
    prev_end = len(idx)
    for i in order:
        e = ents[i]
        gaps[i] = max(0, e["offset"] - _align(prev_end))
        prev_end = max(prev_end, e["offset"] + e["size"])
    new_off = [0] * count
    sizes = [0] * count
    files = [None] * count
    cur = len(idx)
    for i in order:
        files[i], sizes[i] = _size(working_dir, ents[i]["name"], fallback)
        new_off[i] = _align(cur) + gaps[i]
        cur = new_off[i] + sizes[i]
    directory = bytearray(idx[HEADER_SIZE:dir_end])
    for i in range(count):
        struct.pack_into("<II", directory, i * 16, new_off[i], sizes[i])
    with open(out_pak, "wb") as o:
        o.write(idx[:HEADER_SIZE])
        o.write(directory)
        o.write(idx[dir_end:])
        written = len(idx)
        for i in order:
            if new_off[i] > written:
                _zeros(o, new_off[i] - written)
                written = new_off[i]
            _write_entry(o, files[i], sizes[i])
            written += sizes[i]


def _zeros(o, n):
    z = b"\x00" * min(n, CHUNK)
    while n > 0:
        k = min(n, len(z))
        o.write(z[:k])
        n -= k
