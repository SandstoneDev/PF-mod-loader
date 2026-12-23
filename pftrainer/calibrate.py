"""Detect the runtime module load base (no memory.base event in PPSSPP) and probe
the player so the user can confirm calibration before any write."""
from . import addrmap as A


def detect_base(be, candidates=None):
    """Return the first candidate base where the player pool holds a plausible RAM
    pointer, else None. (Candidates: PSP main-module load addresses.)"""
    for base in (candidates or A.DEFAULT_BASES):
        try:
            ptr = be.read_u32(base + A.PLAYER_POOL)
        except Exception:
            continue
        if A.is_ram_ptr(ptr):
            return base
    return None


def probe(be, base) -> dict:
    """Read the live player position + health (for human confirmation)."""
    obj = A.player_obj(be, base)
    return {
        "player_obj": obj,
        "pos": [be.read_f32(obj + A.POS_X), be.read_f32(obj + A.POS_Y), be.read_f32(obj + A.POS_Z)],
        "health": be.read_f32(obj + A.HEALTH),
        "vehicle_type": be.read_u32(obj + A.VEH_TYPE),
    }
