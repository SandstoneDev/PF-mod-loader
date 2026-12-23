"""RE'd base-0 offsets for the EU executable (UCES00019) + runtime pointer-chain resolvers.

A "base" argument is the runtime module load base (see calibrate). Globals live at
base + OFFSET. Pointer values stored in RAM are already absolute PSP addresses.
All offsets are verify-live (confirmed statically; confirm on PPSSPP).
"""

# --- globals (base-0 offsets) ---
PLAYER_POOL = 0x218A10
CAM_POOL = 0x218EC8
ACTOR_POOL = 0x2121C8
ACTOR_COUNT = 0x2123EC
DT1 = 0x212454
DT2 = 0x212458
TRAFFIC = 0x21250D
PROFILE = 0x1DB1E4
UNLOCK_OFF = 0x2F4

# --- player object field offsets ---
PLAYER_OBJ_DEREF = 44
POS_X, POS_Y, POS_Z = 64, 68, 72
HEALTH = 288
VEH_TYPE = 520
OCCUPANT = 296

# --- camera ---
CAM_STRIDE = 320
CAM_POSX, CAM_POSY, CAM_POSZ = 112, 116, 120
CAM_ACTIVE = 252

# --- actor record ---
ACTOR_STRIDE = 160
ACTOR_HEALTH = 88
ACTOR_SKIN = 92
ACTOR_ROLE = 156
PLAYER_ROLE_BIT = 0x20            # verify-live

# --- PSP RAM range ---
PSP_RAM_LO = 0x08800000
PSP_RAM_HI = 0x0A000000
DEFAULT_BASES = [0x08804000, 0x08800000]


def is_ram_ptr(addr: int) -> bool:
    return PSP_RAM_LO <= addr < PSP_RAM_HI


def player_obj(be, base: int) -> int:
    """Resolve the live player entity object: [[base+PLAYER_POOL] + 44]."""
    arr = be.read_u32(base + PLAYER_POOL)
    return be.read_u32(arr + PLAYER_OBJ_DEREF)


def camera(be, base: int, index: int = 0) -> int:
    """Resolve camera slot `index` from the camera pool."""
    pool = be.read_u32(base + CAM_POOL)
    return pool + index * CAM_STRIDE


def find_player_actor(be, base: int):
    """Scan the actor array for the record whose role bitmask has the player bit.
    Returns the actor record address, or None."""
    arr = be.read_u32(base + ACTOR_POOL)
    count = be.read_u32(base + ACTOR_COUNT)
    if count > 4096:                 # guard against a bad/uncalibrated read
        return None
    for i in range(count):
        rec = arr + i * ACTOR_STRIDE
        if be.read_u16(rec + ACTOR_ROLE) & PLAYER_ROLE_BIT:
            return rec
    return None

# camera-writer (sub_12C8DC) — NOP'd for free-cam (span verify-live)
CAM_WRITER = 0x12C8DC
CAM_WRITER_SIZE = 4
