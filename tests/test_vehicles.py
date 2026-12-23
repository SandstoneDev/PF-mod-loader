import struct
import pytest
from pflib import vehicles

_REG = {
    "vehicles": [
        {"id": 0, "name": "Police_Pursuit", "model_path": "Data\\Vehicles\\Pursuit.psppve", "class_code": 0},
        {"id": 3, "name": "PoliceBike", "model_path": "Data\\Vehicles\\PoliceBike.psppve", "class_code": 3},
    ],
    "classes": [
        {"code": 0, "name": "Sports_Car", "audio_base": "Data\\Sounds\\Vehicles\\Pursuit"},
        {"code": 3, "name": "PoliceBike", "audio_base": "Data\\Sounds\\Vehicles\\PoliceBike"},
    ],
}


def test_list_vehicles():
    lst = vehicles.list_vehicles(_REG)
    assert len(lst) == 2 and lst[0]["name"] == "Police_Pursuit" and lst[0]["class"] == "Sports_Car"


def test_resolve():
    r = vehicles.resolve(0, _REG)
    assert r["model"] == "Data/Vehicles/Pursuit.psppve"
    assert r["audio"]["eva"] == "Data/Sounds/Vehicles/Pursuit.eva"
    assert r["audio"]["vbf"] == "Data/Sounds/Vehicles/Pursuit.vbf"
    assert r["anim"] == "Data/Vehicles/Animation/Sportscar.anp"
    assert r["shared_textures"] == "Data/Vehicles/shared.pspptb"
    assert r["handling"]["surfaces_file"] == "Data/Surfaces.inp"


def test_resolve_unknown():
    with pytest.raises(KeyError):
        vehicles.resolve(999, _REG)


def test_read_write_stats():
    dat = bytearray(58 * 16)
    struct.pack_into("<4f", dat, 0, 0.8, 0.96, 0.66, 0.58)
    s = vehicles.read_stats(bytes(dat), 0)
    assert s == {"acceleration": 0.8, "handling": 0.96, "durability": 0.66, "top_speed": 0.58}
    out = vehicles.write_stats(bytes(dat), 0, {"acceleration": 1.0, "handling": 1.0, "durability": 1.0, "top_speed": 1.0})
    assert len(out) == len(dat)
    assert vehicles.read_stats(out, 0) == {"acceleration": 1.0, "handling": 1.0, "durability": 1.0, "top_speed": 1.0}
