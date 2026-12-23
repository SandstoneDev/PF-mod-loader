"""Parser for the CHPSP character wrapper (holds 1-4 embedded .pspp3d models)."""
import struct

MAGIC = b"CHPSP\x00\x00\x00"


def is_chpsp(data: bytes) -> bool:
    return len(data) >= 8 and data[0:8] == MAGIC


def parse_header(data: bytes) -> dict:
    if not is_chpsp(data):
        raise ValueError("not a CHPSP file")
    version = struct.unpack_from("<I", data, 8)[0]
    count = struct.unpack_from("<I", data, 0x24)[0]
    count = max(0, min(4, count))
    offsets = [struct.unpack_from("<I", data, 0x10 + 4 * i)[0] for i in range(count)]
    return {"version": version, "count": count, "model_offsets": offsets}
