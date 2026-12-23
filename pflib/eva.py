"""
pflib.eva — Pursuit Force vehicle engine audio (.eva index + .vbf PS-ADPCM data).

.eva header: u32 count @0, u32 record-array offset @4 (==8).
Records: stride 200 (0xC8) from offset 8, each {u32 handle(=0xFFFFFFFF in file),
u32 vbfOffset, u32 size, u32 sampleRate, ...RPM/crossfade params (ignored)}.
.vbf: raw concatenated PS-ADPCM blocks — sample i = vbf[offset:offset+size],
decoded by bank.decode_adpcm at the record's rate (reuses the .vdb path).
"""
import struct
from . import bank

STRIDE = 200


def parse(data: bytes) -> dict:
    count, rec_off = struct.unpack_from("<II", data, 0)
    if not (1 <= count <= 4096) or rec_off != 8:
        raise ValueError("not a .eva (bad count/offset)")
    samples = []
    for i in range(count):
        base = rec_off + i * STRIDE
        if base + 16 > len(data):
            break
        _handle, offset, size, rate = struct.unpack_from("<4I", data, base)
        samples.append({"index": i, "offset": offset, "size": size, "rate": rate})
    return {"count": count, "samples": samples}


def extract(eva_data: bytes, vbf_data: bytes, index: int) -> bytes:
    """Decode one engine sample to WAV bytes (reuses bank.decode_adpcm)."""
    s = parse(eva_data)["samples"][index]
    rate = s["rate"] if 1 <= s["rate"] <= 96000 else 22050
    blob = vbf_data[s["offset"]: s["offset"] + s["size"]]
    return bank.decode_adpcm(blob, rate)
