"""
VIB/VDB sound-bank parser and PS-ADPCM decoder.

VIB file layout (little-endian):
  [0x00] char magic[4] = "VIB\0"
  [0x04] u32 version
  [0x08] u32 flags
  [0x0C] u32 nSamples
  [0x10] u32 nGroups
  [0x14] nSamples × 52-byte sample records
  [0x14 + nSamples*52] nGroups × 40-byte group records

Sample record (52B):
  [+0]  char name[32]  (NUL-padded, backslash paths)
  [+32] u32 vdbOffset
  [+36] u32 size
  [+40] u32 sampleRate
  [+44] f32 volume
  [+48] s32 groupIndex

Group record (40B):
  [+0]  char name[32]
  [+32] u32 sampleCount
  [+36] f32 volume

VDB = concatenated raw PS-ADPCM blobs (no VAGp header, no padding).
"""
import struct
import io
import wave
from pathlib import Path

# PS-ADPCM filter coefficients (f0, f1) — same as vag2wav.py, scaled *64
_VAG_F = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]


def parse_vib(data: bytes) -> dict:
    if data[0:3] != b"VIB":
        raise ValueError("not a VIB file")
    version, flags, n_samples, n_groups = struct.unpack_from("<4I", data, 4)
    samples, off = [], 0x14
    for _ in range(n_samples):
        name = data[off:off + 32].split(b"\x00", 1)[0].decode("latin1")
        vdb_off, size, rate = struct.unpack_from("<3I", data, off + 32)
        volume = struct.unpack_from("<f", data, off + 44)[0]
        group = struct.unpack_from("<i", data, off + 48)[0]
        samples.append({"name": name, "offset": vdb_off, "size": size,
                        "rate": rate, "volume": volume, "group": group})
        off += 52
    groups = []
    for _ in range(n_groups):
        gname = data[off:off + 32].split(b"\x00", 1)[0].decode("latin1")
        count = struct.unpack_from("<I", data, off + 32)[0]
        gvol = struct.unpack_from("<f", data, off + 36)[0]
        groups.append({"name": gname, "count": count, "volume": gvol})
        off += 40
    return {"version": version, "flags": flags, "samples": samples, "groups": groups}


def decode_adpcm(blob: bytes, rate: int) -> bytes:
    """Decode a raw PS-ADPCM blob (no VAGp header) to WAV bytes.

    Ported from tools/vag2wav.py inner decode loop.
    Iterates 16-byte frames from offset 0 over the whole blob.
    Each frame yields 28 int16 mono samples.
    Returns WAV file bytes (nchannels=1, sampwidth=2, framerate=rate).
    """
    s1 = s2 = 0
    out = bytearray()
    n = len(blob)
    o = 0
    while o + 16 <= n:
        blk = blob[o:o + 16]
        o += 16
        shift = blk[0] & 0x0F
        pred = (blk[0] >> 4) & 0x0F
        # flag = blk[1]  # we do NOT break on flag==7; consume the whole blob
        if pred > 4:
            pred = 0
        f0, f1 = _VAG_F[pred]
        for i in range(14):
            b = blk[2 + i]
            for nib in (b & 0x0F, (b >> 4) & 0x0F):
                t = nib << 12
                if t & 0x8000:
                    t -= 0x10000
                s = (t >> shift) + ((s1 * f0 + s2 * f1) >> 6)
                s = -32768 if s < -32768 else 32767 if s > 32767 else s
                out += struct.pack("<h", s)
                s2, s1 = s1, s
    # Write to WAV using stdlib wave module
    buf = io.BytesIO()
    w = wave.open(buf, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(bytes(out))
    w.close()
    return buf.getvalue()


def decode_vag(data: bytes) -> bytes:
    """Decode a standalone .VAG (VAGp header + PS-ADPCM body) to WAV bytes.

    VAGp header is big-endian: magic@0, sampleRate@0x10, body starts at 0x30.
    """
    if data[:4] != b"VAGp":
        raise ValueError("not a VAG file (missing VAGp magic)")
    rate = struct.unpack_from(">I", data, 0x10)[0]
    if not (1 <= rate <= 96000):
        rate = 44100
    return decode_adpcm(data[0x30:], rate)


def bank_to_wavs(vib_path, vdb_path, out_dir) -> int:
    """Parse VIB + VDB and write one WAV per sample to out_dir.

    The output filename is derived from the sample's name field:
    backslashes and forward-slashes are replaced with underscores,
    and a .wav extension is appended (replacing any existing extension).

    Returns the number of WAV files written.
    """
    vib_data = Path(vib_path).read_bytes()
    vdb_data = Path(vdb_path).read_bytes()
    parsed = parse_vib(vib_data)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for s in parsed["samples"]:
        blob = vdb_data[s["offset"]: s["offset"] + s["size"]]
        wav_bytes = decode_adpcm(blob, s["rate"])
        # Sanitize: replace path separators, ensure .wav extension
        safe_name = s["name"].replace("\\", "_").replace("/", "_")
        stem = Path(safe_name).stem
        out_file = out_dir / (stem + ".wav")
        out_file.write_bytes(wav_bytes)
        count += 1
    return count
