import gzip
import struct
import pytest
from pflib import stf


def _make_stf(files):
    """files: dict name(str)->bytes. Build a gzip(FuTS) archive."""
    blobs = bytearray()
    recs = []
    base = 0x10
    for name, b in files.items():
        recs.append((name, base + len(blobs), len(b)))
        blobs += b
    cat_off = base + len(blobs)
    payload = bytearray(0x10)
    struct.pack_into("<4sIII", payload, 0, b"FuTS", cat_off, cat_off, len(files))
    payload += blobs
    for name, off, size in recs:
        rec = bytearray(276)
        nb = name.encode("latin1")
        rec[:len(nb)] = nb
        struct.pack_into("<II", rec, 260, off, size)
        payload += rec
    return gzip.compress(bytes(payload), mtime=0), bytes(payload)


def test_list_and_extract():
    data, _ = _make_stf({"Data\\GameData.inp": b"\x01###hello", "Sounds\\x.vag": b"VAGp" + b"\x00" * 12})
    assert stf.is_stf(data)
    files = stf.list_files(data)
    assert len(files) == 2
    assert files[0]["name"] == "Data\\GameData.inp" and files[0]["size"] == 9
    assert stf.extract(data, "Data\\GameData.inp") == b"\x01###hello"
    assert stf.extract(data, "data/gamedata.inp") == b"\x01###hello"  # case/slash insensitive


def test_extract_all(tmp_path):
    data, _ = _make_stf({"Data\\A.inp": b"aaa", "B.dat": b"bbbb"})
    n = stf.extract_all(data, str(tmp_path))
    assert n == 2
    assert (tmp_path / "Data" / "A.inp").read_bytes() == b"aaa"
    assert (tmp_path / "B.dat").read_bytes() == b"bbbb"


def test_repack_byte_exact_inner():
    data, payload = _make_stf({"a.txt": b"hello", "b.txt": b"world!!"})
    out = stf.repack(data)
    assert gzip.decompress(out) == payload          # inner payload byte-identical
    assert stf.list_files(out) == stf.list_files(data)


def test_repack_replacement():
    data, _ = _make_stf({"a.txt": b"hello", "b.txt": b"world"})
    out = stf.repack(data, {"a.txt": b"GOODBYE"})
    assert stf.extract(out, "a.txt") == b"GOODBYE"
    assert stf.extract(out, "b.txt") == b"world"     # untouched, relocated


def test_reject_non_futs():
    bad = gzip.compress(b"NOPE" + b"\x00" * 32)
    with pytest.raises(ValueError):
        stf.list_files(bad)
