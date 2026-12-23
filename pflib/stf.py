"""
pflib.stf — Pursuit Force .stf archive ("FuTS" file bundle), both games.

An .stf mounts as a priority overlay over the main PAK at runtime (LoadFileFromPak
checks the mounted STF first). PF1: Data/missionspp/<Level>/{Mission,Race,TimeTrial}.stf
plus Data/StaticData.stf. PFEJ: Data_PSP/Missions/<M>/Mission.stf, Frontend.stf, ...

Wrapper: standard gzip, or none at all (PFEJ StaticData.STF is stored raw; the PFEJ
loader inflates only when the buffer starts 1F 8B).

Two payload layouts (data-verified on PF1 and on four PFEJ images):

PF1 "tail276":
  +0x00  magic "FuTS"
  +0x04  catalogOffset   (bytes from payload base)
  +0x08  catalogOffset2  (== +0x04)
  +0x0C  recordCount
  +0x10  file data, packed back-to-back, no padding
  catalogOffset: recordCount x 276-byte records
  Record (276B): name[256] (NUL-term, backslash paths) | flags u32 | offset u32
                 | size u32 | runtimePtr u32 | reserved u32
  Invariant: catalogOffset + recordCount*276 == len(payload).

PFEJ "head272":
  +0x00  magic "FuTS", +0x04 0x10, +0x08 0, +0x0C recordCount
  +0x10  recordCount x 272-byte records {name[256], fill u32 (0xBCBCBCBC), offset u32,
         size u32, zero u32}; name padding and fill are 0xBC (build-tool garbage)
  file data after the catalog, in catalog order, each start aligned to 16; gaps and the
  payload end padded to 16 with 0xBC.
  Detection: catalogOffset == 0x10 and catalogOffset2 == 0.

repack() keeps the layout and the wrapper of the input: a PF1 tail276 gzip STF is rebuilt
exactly as before (fresh records, gzip.compress(mtime=0)); a head272 STF keeps its raw
catalog records, a raw STF stays raw and a gzip one keeps its original gzip header (FNAME,
MTIME, OS) with a new deflate stream. Unchanged members are byte-identical.
"""
import gzip
import os
import struct
import zlib

MAGIC = b"FuTS"
REC = 276                    # PF1 tail276 record size (name kept for old callers)
TAIL_REC = REC
HEAD_REC = 272
PAD = 0xBC
TAIL276, HEAD272 = "tail276", "head272"
LAYOUTS = (TAIL276, HEAD272)
WRAPPERS = ("auto", "gzip", "raw")


def is_gzip(data: bytes) -> bool:
    return len(data) >= 2 and data[0] == 0x1F and data[1] == 0x8B


def is_stf(data: bytes) -> bool:
    """Cheap sniff: gzip magic, or a raw 'FuTS' payload. (Full validation needs an inflate.)"""
    return is_gzip(data) or data[:4] == MAGIC


def _payload(data: bytes) -> bytes:
    """Inner FuTS payload: inflate a gzip STF, return a raw one as is."""
    if is_gzip(data):
        return gzip.decompress(data)
    return bytes(data)


payload = _payload


def _name(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("latin1")


def layout_of(payload_bytes: bytes) -> str:
    """'head272' or 'tail276' of a FuTS payload. ValueError when it is not FuTS."""
    if payload_bytes[:4] != MAGIC or len(payload_bytes) < 0x10:
        raise ValueError("not a FuTS archive (bad magic)")
    cat, cat2 = struct.unpack_from("<II", payload_bytes, 4)
    return HEAD272 if (cat == 0x10 and cat2 == 0) else TAIL276


def _records(payload_bytes: bytes):
    """(layout, catalog base, record size, count)."""
    layout = layout_of(payload_bytes)
    cat, _cat2, count = struct.unpack_from("<III", payload_bytes, 4)
    if layout == HEAD272:
        return layout, 0x10, HEAD_REC, count
    return layout, cat, TAIL_REC, count


def _list_payload(payload_bytes: bytes):
    """[{name, offset, size}] of a FuTS payload (either layout)."""
    _layout, base, rec, count = _records(payload_bytes)
    files = []
    for i in range(count):
        r = base + i * rec
        if r + rec > len(payload_bytes):
            raise ValueError("STF catalog truncated")
        name = _name(payload_bytes[r:r + 256])
        off, size = struct.unpack_from("<II", payload_bytes, r + 260)
        files.append({"name": name, "offset": off, "size": size})
    return files


def list_payload(payload_bytes: bytes) -> dict:
    """Catalog with layout facts: {layout, cat, cat2, count, invariant_ok, files}."""
    layout, _base, _rec, count = _records(payload_bytes)
    cat, cat2 = struct.unpack_from("<II", payload_bytes, 4)
    files = _list_payload(payload_bytes)
    if layout == HEAD272:
        ok = (not files or files[0]["offset"] == 0x10 + count * HEAD_REC) and \
            all(f["offset"] + f["size"] <= len(payload_bytes) for f in files)
    else:
        ok = cat + count * TAIL_REC == len(payload_bytes)
    return {"layout": layout, "cat": cat, "cat2": cat2, "count": count, "invariant_ok": ok, "files": files}


def list_files(data: bytes):
    """Return [{name, offset, size}] for the embedded files."""
    return _list_payload(_payload(data))


def _key(name: str) -> str:
    return name.replace("/", "\\").lower()


def extract(data: bytes, name: str) -> bytes:
    """Return the bytes of one embedded file by its catalog name (case / slash insensitive)."""
    p = _payload(data)
    key = _key(name)
    for f in _list_payload(p):
        if _key(f["name"]) == key:
            return p[f["offset"]:f["offset"] + f["size"]]
    raise KeyError(name)


def extract_all(data: bytes, out_dir: str) -> int:
    """Write every embedded file under out_dir (paths sanitized). Returns count."""
    p = _payload(data)
    files = _list_payload(p)
    for f in files:
        rel = f["name"].replace("\\", "/").lstrip("/")
        # drop '', '.', '..' segments so a crafted inner name can't escape out_dir
        parts = [s for s in rel.split("/") if s not in ("", ".", "..")]
        if not parts:
            continue
        dst = os.path.join(out_dir, *parts)
        os.makedirs(os.path.dirname(dst) or out_dir, exist_ok=True)
        with open(dst, "wb") as fh:
            fh.write(p[f["offset"]:f["offset"] + f["size"]])
    return len(files)


# --- full model -------------------------------------------------------------------------------

def gzip_header(data: bytes):
    """(header_bytes, fields) of a gzip member, or (None, None) for a raw STF."""
    if not is_gzip(data):
        return None, None
    flg = data[3]
    p = 10
    if flg & 4:
        xlen = struct.unpack_from("<H", data, p)[0]
        p += 2 + xlen
    fname = b""
    if flg & 8:
        e = data.index(b"\x00", p)
        fname = data[p:e]
        p = e + 1
    if flg & 16:
        p = data.index(b"\x00", p) + 1
    if flg & 2:
        p += 2
    return bytes(data[:p]), {"flg": flg, "mtime": struct.unpack_from("<I", data, 4)[0], "xfl": data[8],
                             "os": data[9], "fname": fname.decode("latin1")}


def parse(data: bytes) -> dict:
    """Full model: {gzip_header (bytes|None), gzip (fields|None), layout, cat2, records, payload_len}.
    records: [{name, raw (catalog record bytes), blob}] in catalog order."""
    gzh, gzf = gzip_header(data)
    return _parse_payload(_payload(data), gzh, gzf)


def _parse_payload(p, gzh=None, gzf=None):
    layout, base, rec, _count = _records(p)
    cat2 = struct.unpack_from("<I", p, 8)[0]
    recs = []
    for i, f in enumerate(_list_payload(p)):
        if f["offset"] + f["size"] > len(p):
            raise ValueError("STF member %r out of range (0x%X+0x%X > 0x%X)"
                             % (f["name"], f["offset"], f["size"], len(p)))
        r = base + i * rec
        recs.append({"name": f["name"], "raw": p[r:r + rec], "blob": p[f["offset"]:f["offset"] + f["size"]]})
    return {"gzip_header": gzh, "gzip": gzf, "layout": layout, "cat2": cat2, "records": recs,
            "payload_len": len(p)}


def _align(n, a=16):
    return (n + a - 1) // a * a


def _new_raw(name: str, size: int) -> bytes:
    nb = name.encode("latin1")
    if len(nb) > 255:
        raise ValueError("STF member name too long: %r" % name)
    if size == HEAD_REC:   # PFEJ tool style: 0xBC after the NUL, fill word 0xBCBCBCBC
        return nb + b"\x00" + bytes([PAD]) * (255 - len(nb)) + struct.pack("<4I", 0xBCBCBCBC, 0, 0, 0)
    return nb + bytes(256 - len(nb)) + bytes(20)


def build_payload(model: dict) -> bytes:
    """FuTS payload of a model (see parse). head272 keeps raw records and pads with 0xBC to 16;
    tail276 keeps raw records, data packed from 0x10, catalog after the data, cat2 == cat."""
    recs = model["records"]
    n = len(recs)
    if model["layout"] == HEAD272:
        pos = 0x10 + n * HEAD_REC
        cats = []
        data = bytearray()
        for r in recs:
            pad = _align(pos) - pos
            data += bytes([PAD]) * pad
            pos += pad
            raw = bytearray(r.get("raw") or _new_raw(r["name"], HEAD_REC))
            struct.pack_into("<II", raw, 0x104, pos, len(r["blob"]))
            cats.append(raw)
            data += r["blob"]
            pos += len(r["blob"])
        data += bytes([PAD]) * (_align(pos) - pos)
        out = bytearray(struct.pack("<4sIII", MAGIC, 0x10, 0, n))
        for raw in cats:
            out += raw
        return bytes(out + data)
    if model["layout"] != TAIL276:
        raise ValueError("unknown STF layout %r" % (model["layout"],))
    data = bytearray()
    cats = []
    for r in recs:
        raw = bytearray(r.get("raw") or _new_raw(r["name"], TAIL_REC))
        struct.pack_into("<II", raw, 0x104, 0x10 + len(data), len(r["blob"]))
        cats.append(raw)
        data += r["blob"]
    cat = 0x10 + len(data)
    out = bytearray(struct.pack("<4sIII", MAGIC, cat, cat, n)) + data
    for raw in cats:
        out += raw
    return bytes(out)


def default_gzip_header() -> bytes:
    """Header of gzip.compress(..., mtime=0) (no FNAME, OS=255): used when a raw STF gets gzipped."""
    return gzip.compress(b"", mtime=0)[:10]


def wrap(payload_bytes: bytes, gzip_header_bytes=None, level=9) -> bytes:
    """Re-wrap a payload. gzip_header_bytes=None -> raw STF (as PFEJ StaticData.STF). Otherwise the
    given gzip header is reused and a new deflate stream + CRC32/ISIZE trailer appended (the payload
    is byte-equal, the deflate stream is not byte-equal to the original encoder's)."""
    if gzip_header_bytes is None:
        return bytes(payload_bytes)
    co = zlib.compressobj(level, zlib.DEFLATED, -15, 9)
    body = co.compress(payload_bytes) + co.flush()
    return bytes(gzip_header_bytes) + body + struct.pack("<II", zlib.crc32(payload_bytes) & 0xFFFFFFFF,
                                                         len(payload_bytes) & 0xFFFFFFFF)


def encode(model: dict) -> bytes:
    """Model (see parse) -> STF bytes with the model's wrapper."""
    return wrap(build_payload(model), model["gzip_header"])


def _tail276_payload(items) -> bytes:
    """The PF1 repack payload (unchanged since PF1 support): fresh 276-byte records holding only
    name/offset/size, data packed from 0x10, catalog after the data."""
    blobs = bytearray()
    new_recs = []
    base = 0x10
    for name, b in items:
        new_recs.append((name, base + len(blobs), len(b)))
        blobs += b
    cat_off = base + len(blobs)
    out = bytearray(0x10)
    struct.pack_into("<4sIII", out, 0, MAGIC, cat_off, cat_off, len(items))
    out += blobs
    for name, off, size in new_recs:
        rec = bytearray(REC)
        nb = name.encode("latin1")[:255]
        rec[:len(nb)] = nb
        struct.pack_into("<II", rec, 260, off, size)
        out += rec
    return bytes(out)


def _apply(records, replacements, add, remove):
    """New record list. Replacement names that are not in the catalog are ignored (PF1 behaviour:
    build passes every file of a mount folder); `add` of an existing name raises KeyError."""
    repl = {_key(k): v for k, v in (replacements or {}).items()}
    rm = {_key(k) for k in (remove or ())}
    out = []
    for r in records:
        k = _key(r["name"])
        if k in rm:
            continue
        if k in repl:
            r = dict(r, blob=bytes(repl[k]))
        out.append(r)
    have = {_key(r["name"]) for r in out}
    for name, blob in (add or []):
        if _key(name) in have:
            raise KeyError("already in STF: %s" % name)
        have.add(_key(name))
        out.append({"name": name, "raw": None, "blob": bytes(blob)})
    return out


def _want_gzip(model, wrapper):
    if wrapper not in WRAPPERS:
        raise ValueError("wrapper must be one of %s" % ", ".join(WRAPPERS))
    return model["gzip_header"] is not None if wrapper == "auto" else wrapper == "gzip"


def repack(orig_data: bytes, replacements=None, add=None, remove=(), wrapper="auto") -> bytes:
    """Rebuild an .stf, optionally replacing files' bytes (by catalog name, case / slash insensitive),
    appending new members (`add`: [(name, bytes)]) and dropping members (`remove`: names).
    Catalog order is kept; byte-exact inner payload when nothing changes.

    wrapper: 'auto' keeps the input wrapper; 'gzip' / 'raw' force one.
    tail276 (PF1): the old output byte for byte - fresh records, gzip.compress(mtime=0).
    head272 (PFEJ): 16-byte alignment, 0xBC fill, raw catalog records kept; a gzip input keeps its
    gzip header (new deflate stream), a raw input stays raw."""
    m, _old, new = repack_plan(orig_data, replacements, add, remove)
    return wrap_like(m, new, wrapper)


def repack_plan(orig_data: bytes, replacements=None, add=None, remove=()):
    """(model with the new records, old payload, new payload) of a repack, before any compression.
    Callers compare the payloads to skip rewriting an unchanged STF (no new deflate stream).
    tail276 payloads are built as the PF1 repack always did (fresh records)."""
    gzh, gzf = gzip_header(orig_data)
    old = _payload(orig_data)
    m = _parse_payload(old, gzh, gzf)
    m["records"] = _apply(m["records"], replacements, add, remove)
    if m["layout"] == TAIL276:
        new = _tail276_payload([(r["name"], r["blob"]) for r in m["records"]])
    else:
        new = build_payload(m)
    return m, old, new


def wrap_like(model: dict, payload_bytes: bytes, wrapper="auto") -> bytes:
    """Wrap a repacked payload the way repack() does: 'auto' keeps the model's wrapper; tail276 gzip is
    gzip.compress(mtime=0) (PF1 output), head272 gzip reuses the original gzip header."""
    gz = _want_gzip(model, wrapper)
    if not gz:
        return bytes(payload_bytes)
    if model["layout"] == TAIL276:
        return gzip.compress(payload_bytes, mtime=0)
    return wrap(payload_bytes, model["gzip_header"] or default_gzip_header())


def convert_layout(data: bytes, layout: str, wrapper="auto", gzip_header_bytes=None) -> bytes:
    """PF1 tail276 <-> PFEJ head272 conversion of the container (names and blobs kept, records rebuilt
    in the target tool's style). wrapper: 'auto' keeps the input wrapper, 'gzip' / 'raw' force one;
    gzip uses gzip_header_bytes, else the input's gzip header, else gzip.compress(mtime=0)'s."""
    if layout not in LAYOUTS:
        raise ValueError("layout must be 'head272' or 'tail276'")
    m = parse(data)
    gz = _want_gzip(m, wrapper)
    m["records"] = [{"name": r["name"], "raw": None, "blob": r["blob"]} for r in m["records"]]
    m["layout"] = layout
    p = build_payload(m)
    if not gz:
        return p
    return wrap(p, gzip_header_bytes or m["gzip_header"] or default_gzip_header())


def new(files, layout=TAIL276, wrapper="gzip") -> bytes:
    """A new STF from [(name, bytes)] (or a dict) in the given layout and wrapper ('gzip' | 'raw')."""
    if layout not in LAYOUTS:
        raise ValueError("layout must be 'head272' or 'tail276'")
    if wrapper not in ("gzip", "raw"):
        raise ValueError("wrapper must be 'gzip' or 'raw'")
    items = list(files.items()) if isinstance(files, dict) else list(files)
    if layout == TAIL276:
        body = _tail276_payload(items)
        return gzip.compress(body, mtime=0) if wrapper == "gzip" else body
    p = build_payload({"layout": layout, "records": [{"name": n, "raw": None, "blob": bytes(b)} for n, b in items]})
    return p if wrapper == "raw" else wrap(p, default_gzip_header())
