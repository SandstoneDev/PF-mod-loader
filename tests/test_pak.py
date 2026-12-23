from pflib import pak
from tests.fixtures import make_pak

def test_unpack(tmp_path):
    data = make_pak({"Data\\A.txt": b"hello", "Data\\sub\\B.bin": b"\x01\x02\x03"})
    p = tmp_path / "ALL.PAK"; p.write_bytes(data)
    out = tmp_path / "unpacked"
    files = pak.unpack(str(p), str(out))
    assert (out / "Data/A.txt").read_bytes() == b"hello"
    assert (out / "Data/sub/B.bin").read_bytes() == b"\x01\x02\x03"
    assert set(files) == {"Data\\A.txt", "Data\\sub\\B.bin"}

def test_repack_roundtrip(tmp_path):
    data = make_pak({"Data\\A.txt": b"hello", "Data\\B.bin": b"\x01\x02"})
    p = tmp_path / "ALL.PAK"; p.write_bytes(data)
    out = tmp_path / "u"; pak.unpack(str(p), str(out))
    (out / "Data/A.txt").write_bytes(b"HELLO_MODDED")
    p2 = tmp_path / "NEW.PAK"; pak.repack(str(out), str(p), str(p2))
    out2 = tmp_path / "u2"; pak.unpack(str(p2), str(out2))
    assert (out2 / "Data/A.txt").read_bytes() == b"HELLO_MODDED"
    assert (out2 / "Data/B.bin").read_bytes() == b"\x01\x02"

def test_repack_byte_identical(tmp_path):
    """Unpack then repack without modifying any file; result must be byte-identical
    to the original PAK produced by make_pak."""
    original = make_pak({"Data\\A.txt": b"hello", "Data\\B.bin": b"\x01\x02\x03"})
    p = tmp_path / "ORIG.PAK"; p.write_bytes(original)
    out = tmp_path / "u"; pak.unpack(str(p), str(out))
    p2 = tmp_path / "REPACKED.PAK"; pak.repack(str(out), str(p), str(p2))
    assert p2.read_bytes() == original


def test_unpack_progress(tmp_path):
    """progress callback is called per file with increasing done, final done==total."""
    data = make_pak({"a.txt": b"a", "b.txt": b"bb"})
    p = tmp_path / "test.pak"; p.write_bytes(data)
    out = tmp_path / "out"
    calls = []
    pak.unpack(str(p), str(out), progress=lambda d, t: calls.append((d, t)))
    assert calls, "progress was never called"
    # done values must be strictly increasing
    dones = [c[0] for c in calls]
    assert dones == sorted(dones)
    assert dones == list(range(1, len(calls) + 1))
    # final call: done == total == number of files
    last_done, last_total = calls[-1]
    assert last_done == last_total == 2
