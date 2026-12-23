from pftrainer.backend import MockBackend
from pftrainer import addrmap as A

def _seed_player(be, base=0x08804000, arr=0x09000000, obj=0x09100000):
    be.write_u32(base + A.PLAYER_POOL, arr)   # pool -> array ptr
    be.write_u32(arr + 44, obj)               # array+44 -> player obj
    be.write_f32(obj + A.POS_X, 10.0)
    be.write_f32(obj + A.POS_Y, 20.0)
    be.write_f32(obj + A.POS_Z, 30.0)
    be.write_f32(obj + A.HEALTH, 100.0)
    return obj

def test_player_obj_chain():
    be = MockBackend()
    obj = _seed_player(be)
    assert A.player_obj(be, 0x08804000) == obj

def test_find_player_actor_by_role_bit():
    be = MockBackend()
    base = 0x08804000
    arr = 0x09200000
    be.write_u32(base + A.ACTOR_POOL, arr)
    be.write_u32(base + A.ACTOR_COUNT, 3)
    # actor 2 is the player (role bit set)
    be.write_u16(arr + 2 * A.ACTOR_STRIDE + A.ACTOR_ROLE, A.PLAYER_ROLE_BIT)
    assert A.find_player_actor(be, base) == arr + 2 * A.ACTOR_STRIDE
