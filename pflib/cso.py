import struct, zlib

MAGIC = b"CISO"
HEADER = 0x18


def is_cso(path):
    with open(path, "rb") as f:
        return f.read(4) == MAGIC


def iso_to_cso(iso_path, cso_path, block_size=2048, level=9, progress=None):
    """Compress an ISO to CSO v1. Streams block by block (no image-sized buffer); the block index is
    written last. progress(frac) per 1/1000 of the blocks when given."""
    import os
    total = os.path.getsize(iso_path)
    nblocks = (total + block_size - 1) // block_size
    align = 0
    pos = HEADER + (nblocks + 1) * 4
    index = []
    with open(iso_path, "rb") as src, open(cso_path, "wb") as f:
        f.write(MAGIC)
        f.write(struct.pack("<I", HEADER))
        f.write(struct.pack("<Q", total))
        f.write(struct.pack("<I", block_size))
        f.write(bytes([1, align, 0, 0]))
        f.write(b"\x00" * ((nblocks + 1) * 4))           # index, filled in below
        step = max(1, nblocks // 1000)
        for i in range(nblocks):
            raw = src.read(block_size)
            if len(raw) < block_size:
                raw = raw + b"\x00" * (block_size - len(raw))
            comp = zlib.compress(raw, level)[2:-4]  # strip zlib header/adler -> raw deflate
            if len(comp) < block_size:
                index.append(pos >> align)
                f.write(comp)
                pos += len(comp)
            else:
                index.append((pos >> align) | 0x80000000)
                f.write(raw)
                pos += block_size
            if progress is not None and i % step == 0:
                progress(i / max(1, nblocks))
        index.append(pos >> align)  # sentinel end offset
        f.seek(HEADER)
        f.write(struct.pack("<%dI" % len(index), *index))


def cso_to_iso(cso_path, iso_path, progress=None):
    """Inflate a CSO to an ISO. Streams block by block (no image-sized buffer)."""
    with open(cso_path, "rb") as f:
        head = f.read(HEADER)
        assert head[:4] == MAGIC, "not a CSO"
        total = struct.unpack_from("<Q", head, 8)[0]
        block_size = struct.unpack_from("<I", head, 16)[0]
        align = head[21]
        nblocks = (total + block_size - 1) // block_size
        f.seek(HEADER)
        entries = struct.unpack("<%dI" % (nblocks + 1), f.read((nblocks + 1) * 4))
        left = total
        step = max(1, nblocks // 1000)
        with open(iso_path, "wb") as out:
            pos = f.tell()
            for i in range(nblocks):
                off = (entries[i] & 0x7FFFFFFF) << align
                nxt = (entries[i + 1] & 0x7FFFFFFF) << align
                if off != pos:
                    f.seek(off)
                chunk = f.read(nxt - off)
                pos = off + len(chunk)
                if entries[i] & 0x80000000:
                    block = chunk[:block_size]
                else:
                    block = zlib.decompress(chunk, -15)
                block = block[:left]
                out.write(block)
                left -= len(block)
                if progress is not None and i % step == 0:
                    progress(i / max(1, nblocks))
