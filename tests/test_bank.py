import io, struct, wave
from pathlib import Path
import pytest
from pflib import bank
from tests import gamedata

def _mk_vib():
    hdr = b"VIB\x00" + struct.pack("<4I", 1, 1, 1, 1)          # ver=1, flags=1, nSamples=1, nGroups=1
    name = b"Menu\\Test.vag".ljust(32, b"\x00")
    rec = name + struct.pack("<IIIfi", 0, 16, 44100, 1.0, 0)   # off=0,size=16,rate=44100,vol=1.0,group=0
    gname = b"Menu".ljust(32, b"\x00")
    grp = gname + struct.pack("<If", 1, 0.25)
    return hdr + rec + grp

def test_parse_vib_fields():
    v = bank.parse_vib(_mk_vib())
    assert v["version"] == 1 and len(v["samples"]) == 1 and len(v["groups"]) == 1
    s = v["samples"][0]
    assert s["name"] == "Menu\\Test.vag"
    assert s["offset"] == 0 and s["size"] == 16 and s["rate"] == 44100 and s["group"] == 0
    assert abs(s["volume"] - 1.0) < 1e-6
    g = v["groups"][0]
    assert g["name"] == "Menu" and g["count"] == 1 and abs(g["volume"] - 0.25) < 1e-6

def test_decode_adpcm_zero_frame_is_silence():
    wav = bank.decode_adpcm(b"\x00" * 16, 44100)        # one all-zero PS-ADPCM frame -> 28 silent samples
    w = wave.open(io.BytesIO(wav))
    assert w.getnchannels() == 1 and w.getsampwidth() == 2 and w.getframerate() == 44100
    assert w.getnframes() == 28
    assert w.readframes(28) == b"\x00\x00" * 28

def test_decode_vag_header_and_rate():
    hdr = bytearray(0x30)
    hdr[0:4] = b"VAGp"
    struct.pack_into(">I", hdr, 0x10, 22050)            # big-endian sample rate
    body = b"\x00" * 16                                  # one silent ADPCM frame
    wav = bank.decode_vag(bytes(hdr) + body)
    w = wave.open(io.BytesIO(wav))
    assert wav[:4] == b"RIFF"
    assert w.getframerate() == 22050 and w.getnchannels() == 1
    assert w.getnframes() == 28

def test_decode_vag_rejects_non_vag():
    with pytest.raises(ValueError):
        bank.decode_vag(b"NOTVAG" + b"\x00" * 64)

@gamedata.requires("Data/Sounds/gameaudio.VIB")
def test_real_gameaudio_parse_and_decode(tmp_path):
    vib = gamedata.need("Data/Sounds/gameaudio.VIB").read_bytes()
    vdb = gamedata.need("Data/Sounds/gameaudio.VDB").read_bytes()
    v = bank.parse_vib(vib)
    assert len(v["samples"]) == 108 and len(v["groups"]) == 17
    s0 = v["samples"][0]
    assert s0["name"] == "Menu\\UpDown.vag" and s0["offset"] == 0 and s0["size"] == 8224 and s0["rate"] == 44100
    # contiguous: every offset = previous offset+size
    exp = 0
    for s in v["samples"]:
        assert s["offset"] == exp; exp += s["size"]
    assert exp == len(vdb)                              # last blob ends at VDB end
    wav = bank.decode_adpcm(vdb[s0["offset"]:s0["offset"]+s0["size"]], s0["rate"])
    w = wave.open(io.BytesIO(wav))
    assert w.getnframes() == (8224 // 16) * 28          # frames * 28 samples
