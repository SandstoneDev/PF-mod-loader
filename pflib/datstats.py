"""
pflib.datstats — schema-driven editor for fixed-layout .dat tables.

Two proven targets (RE'd via IDA, byte-safe in-place edits):
  VehicleStats.dat : 58 records x 4 float32 (stride 16), normalized 0..1.
                     Loader sub_12A3B0; consumer sub_160C38 proves 16B stride / 4 floats.
                     Column order = Acceleration, Handling, Durability, Top Speed
                     (authoritative from the source .inp; matches pflib.vehicles.read_stats).
                     These are the COSMETIC vehicle-select bars only — NOT driving physics
                     (real handling is compiled into the EBOOT; per-surface friction in
                     Surfaces.inp is the one data-driven lever).
  Results.dat      : two int32 columns x 31 (gold @ +0, silver @ +124) — per-mission
                     medal score thresholds. Loader sub_55C18; grade test sub_55C60.
  LeaderBoard.dat  : 558 records x 20B {u32 cfg0, u32 cfg1, i32 score, char name[8]}.
                     Default high-score table (BigBig dev names). Empty slot = {1,0,0,''}.
                     Cracked empirically (no IDA): score column descends within each board;
                     cfg0/cfg1 are packed category/config (cfg0 byte[2] ~ track/mission 1-31).

A "records" schema's fields may be either a flat list of names (all the same top-level
"type", default f32) or a list of {name, type, len, step} dicts for mixed-type records
(type in f32/i32/u32/str; "len" only for str). Fields are packed contiguously; their
sizes must sum to "stride". Unknown .dat files have no schema (detect() -> None).
"""
import os
import struct

SCHEMAS = {
    "vehiclestats.dat": {
        "kind": "records", "type": "f32", "stride": 16, "count": 58,
        "fields": ["Acceleration", "Handling", "Durability", "Top Speed"],
        "range": [0.0, 1.0], "step": 0.01,
        "note": "58 vehicles x 4 COSMETIC select-screen bars (0..1) — NOT driving physics "
                "(real handling is hardcoded in the EBOOT). Order Accel/Handling/Durability/"
                "TopSpeed matches pflib.vehicles.read_stats. ~28 all-zero rows = boats/helis "
                "with no car-select bars.",
    },
    "results.dat": {
        "kind": "columns", "type": "i32",
        "cols": [
            {"name": "Gold threshold", "base": 0, "stride": 4, "count": 31},
            {"name": "Silver threshold", "base": 124, "stride": 4, "count": 31},
        ],
        "note": "Per-mission medal score thresholds (Gold must be > Silver).",
    },
    "leaderboard.dat": {
        "kind": "records", "stride": 20, "count": 558,
        "fields": [
            {"name": "Config A", "type": "u32"},
            {"name": "Config B", "type": "u32"},
            {"name": "Score", "type": "i32", "step": 1},
            {"name": "Name", "type": "str", "len": 8},
        ],
        "note": "Default high-score table (BigBig dev names). 558 fixed slots; empty = "
                "{1,0,0,''}. Score + Name are the meaningful edits. Config A/B are packed "
                "category/config fields (semantics not fully RE'd — Config A byte 2 ~ "
                "track/mission 1-31); edit with care. Overwritten by the player's save once "
                "they play, so this is the out-of-box default board only.",
    },
}


_TYPE_FMT = {"f32": "<f", "i32": "<i", "u32": "<I"}


def _norm_fields(s):
    """Normalize a records schema's fields to a list of {name,type,len,step} dicts."""
    out = []
    for f in s["fields"]:
        if isinstance(f, dict):
            out.append({"name": f["name"], "type": f.get("type", "f32"),
                        "len": f.get("len", 4), "step": f.get("step")})
        else:
            out.append({"name": f, "type": s.get("type", "f32"), "len": 4,
                        "step": s.get("step")})
    return out


def detect(rel):
    """Return the schema for a .dat path, or None if unsupported."""
    return SCHEMAS.get(os.path.basename(rel).replace("\\", "/").split("/")[-1].lower())


def parse(data: bytes, rel: str) -> dict:
    s = detect(rel)
    if s is None:
        raise ValueError(f"no .dat schema for {os.path.basename(rel)}")
    if s["kind"] == "records":
        fields = _norm_fields(s)
        rows = []
        for i in range(s["count"]):
            base = i * s["stride"]
            if base + s["stride"] > len(data):
                break
            row, off = [], base
            for f in fields:
                if f["type"] == "str":
                    row.append(data[off:off + f["len"]].split(b"\x00")[0].decode("latin-1"))
                    off += f["len"]
                elif f["type"] == "f32":
                    row.append(round(struct.unpack_from("<f", data, off)[0], 5))
                    off += 4
                else:  # i32 / u32
                    row.append(struct.unpack_from(_TYPE_FMT[f["type"]], data, off)[0])
                    off += 4
            rows.append(row)
        return {"kind": "records", "fields": [f["name"] for f in fields],
                "types": ["str" if f["type"] == "str" else "num" for f in fields],
                "rows": rows, "range": s.get("range"), "step": s.get("step"),
                "note": s.get("note")}
    # columns
    cols = []
    for c in s["cols"]:
        vals = [struct.unpack_from("<i", data, c["base"] + j * c["stride"])[0]
                for j in range(c["count"]) if c["base"] + j * c["stride"] + 4 <= len(data)]
        cols.append({"name": c["name"], "values": vals})
    return {"kind": "columns", "cols": cols, "note": s.get("note")}


def pack(data: bytes, rel: str, rows=None, cols=None) -> bytes:
    """Apply edits in place (byte length unchanged)."""
    s = detect(rel)
    if s is None:
        raise ValueError(f"no .dat schema for {os.path.basename(rel)}")
    buf = bytearray(data)
    if s["kind"] == "records" and rows is not None:
        fields = _norm_fields(s)
        for i, row in enumerate(rows):
            base = i * s["stride"]
            if base + s["stride"] > len(buf):
                break
            off = base
            for fi, f in enumerate(fields):
                v = row[fi] if fi < len(row) else None
                if f["type"] == "str":
                    # fixed-width field: a name may fill all len bytes (no terminator,
                    # e.g. "Martin H"); only NUL-terminate when it is shorter, and leave
                    # any trailing filler untouched so unchanged data round-trips byte-exact.
                    enc = ("" if v is None else str(v)).encode("latin-1", "replace")[: f["len"]]
                    buf[off:off + len(enc)] = enc
                    if len(enc) < f["len"]:
                        buf[off + len(enc)] = 0
                    off += f["len"]
                elif f["type"] == "f32":
                    struct.pack_into("<f", buf, off, float(v or 0))
                    off += 4
                elif f["type"] == "u32":
                    struct.pack_into("<I", buf, off, int(v or 0) & 0xFFFFFFFF)
                    off += 4
                else:  # i32
                    struct.pack_into("<i", buf, off, int(v or 0))
                    off += 4
    elif s["kind"] == "columns" and cols is not None:
        for ci, c in enumerate(s["cols"]):
            if ci >= len(cols):
                break
            for j, v in enumerate(cols[ci][:c["count"]]):
                off = c["base"] + j * c["stride"]
                if off + 4 <= len(buf):
                    struct.pack_into("<i", buf, off, int(v))
    return bytes(buf)
