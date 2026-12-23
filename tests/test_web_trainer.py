from fastapi.testclient import TestClient
from pftrainer.backend import MockBackend
from pftrainer import addrmap as A
from pftrainer.trainer import Trainer
import web.server as S

def _seed_state():
    be = MockBackend(); base = 0x08804000
    arr, obj = 0x09000000, 0x09100000
    be.write_u32(base + A.PLAYER_POOL, arr); be.write_u32(arr + 44, obj)
    be.write_f32(obj + A.HEALTH, 42.0)
    t = Trainer(be); t.calibrate()
    S.STATE["trainer"] = t
    return be, obj

def test_state_endpoint():
    _seed_state()
    c = TestClient(S.app)
    r = c.get("/trainer/state")
    assert r.status_code == 200 and round(r.json()["health"], 1) == 42.0

def test_set_health_endpoint():
    be, obj = _seed_state()
    c = TestClient(S.app)
    r = c.post("/trainer/set", json={"feature": "health", "value": 500.0})
    assert r.status_code == 200
    assert round(be.read_f32(obj + A.HEALTH), 1) == 500.0

def test_teleport_missing_key_422():
    _seed_state()
    c = TestClient(S.app)
    r = c.post("/trainer/teleport", json={"x": 1.0})
    assert r.status_code == 422
