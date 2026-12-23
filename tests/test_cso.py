import os
import random
from pflib import cso

def test_cso_roundtrip(tmp_path):
    iso = tmp_path / "in.iso"
    data = bytes((i * 7) % 256 for i in range(2048 * 5 + 123))  # 5+ blocks
    iso.write_bytes(data)
    cso_path = tmp_path / "out.cso"
    cso.iso_to_cso(str(iso), str(cso_path), block_size=2048)
    assert cso.is_cso(str(cso_path))
    back = tmp_path / "back.iso"
    cso.cso_to_iso(str(cso_path), str(back))
    assert back.read_bytes() == data


def test_cso_incompressible(tmp_path):
    """Random (incompressible) data spanning >1 block exercises the raw-block
    (0x80000000) path in iso_to_cso; roundtrip must return original bytes."""
    iso = tmp_path / "rand.iso"
    rng = random.Random(42)
    # 3 full blocks of random bytes — zlib cannot compress these below block_size
    data = bytes(rng.randrange(256) for _ in range(2048 * 3))
    iso.write_bytes(data)
    cso_path = tmp_path / "rand.cso"
    cso.iso_to_cso(str(iso), str(cso_path), block_size=2048)
    assert cso.is_cso(str(cso_path))
    back = tmp_path / "rand_back.iso"
    cso.cso_to_iso(str(cso_path), str(back))
    assert back.read_bytes() == data
