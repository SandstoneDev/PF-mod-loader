"""VehicleStats.dat row update keeps the bars that the request does not name. Synthetic bytes only."""
import struct

from pflib import vehicles


def test_write_stats_partial_keeps_other_bars():
    dat = struct.pack("<8f", 0.8, 0.96, 0.45, 0.58, 0.1, 0.2, 0.3, 0.4)
    out = vehicles.write_stats(dat, 0, {"acceleration": 0.5})
    assert struct.unpack("<8f", out)[0] == 0.5
    assert out[4:] == dat[4:]
    full = vehicles.write_stats(dat, 1, {"acceleration": 1, "handling": 1, "durability": 1, "top_speed": 1})
    assert struct.unpack("<8f", full)[4:] == (1.0, 1.0, 1.0, 1.0) and full[:16] == dat[:16]
