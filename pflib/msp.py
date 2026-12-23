"""
pflib.msp - Pursuit Force .msp / .MSP mission "tagfile".

A single per-level mission database that the engine loads at level start
(EngineInit path sub_BE2B0). It packs ~10 typed sub-tables ("tags"), each a
different record kind: vehicle spawns, character/ped spawns, prop objects,
triggers, mission markers, the AI road graph, position-effects, etc.

Inside a level bundle it lives at  data\\missions\\<Level>\\{Mission,Race,TimeTrial}.MSP
(note: data\\missions\\, NOT missionspp\\), only ever packed inside the matching
Data\\missionspp\\<Level>\\{Mission,Race,TimeTrial}.stf  (use pflib.stf.extract).

Coordinates are PSP world units, Y-up, identical space to the level's
land.pspchunk terrain (verified: City01 vehicle/char positions fall inside the
land.pspchunk bbox, Y at ground level). So the placed entities returned by
list_entities() can be drawn directly as gizmos over the chunk mesh in three.js
(same coords, no transform), like pflib.chview keeps PSP-native Y-up.

=== CONTAINER (verified against City01/Mission.MSP; loader sub_179884 +
    tag-lookup sub_1798AC @0x1798AC, count sub_17988C @0x17988C) ===
  +0x00  char[4]  magic "MSP\\0"
  +0x04  u32      container version (== 1)
  +0x08  u32      tag count N
  +0x0C  u32      reserved (0)
  +0x10  N x 16-byte TAG-TABLE entries:
            +0x00 u32 data_offset   (from container base)
            +0x04 u32 data_size
            +0x08 u32 tag_id        (engine matches this; see TAG_* below)
            +0x0C u32 tag_version   (== 1; each parser asserts result[+12]==1)

Each tag's DATA BLOCK begins with a small sub-header then the records:
  +0x00  u32  rec_offset   (records start at data_block + rec_offset; usually 0x10)
  +0x04  u32  count        (number of records  -> array stride = size/count area)
  +0x08  u32  active_count (subset that is active; engine sets dword_2123EC etc.)
records follow at data_block + rec_offset, packed (stride per tag below).
(For vehicles/characters/objects the engine memcpy's the whole record array
verbatim into a runtime array, so FILE offsets == RUNTIME offsets.)

=== TAG IDS (from the per-tag parser functions, with their debug strings) ===
  15 Vehicles    Vehicle_Handler::ProcessGlobalVehicles   sub_106F9C  160B recs
  17 Characters  Character_Handler::ProcessGlobalChars    sub_36968    80B recs
  18 Objects     Object_Handler::ProcessGlobalObjects     sub_C1874    80B recs (often absent)
  52 PosEffects  Particle_Handler::ProcessPosEffects      sub_176804  208B recs
  84 Triggers    Trigger_Handler::ProcessTriggers         sub_F72EC    40B recs (index/action recs)
  77 MissMarkers Mission_Handler::ProcessMissionMarkers   sub_BDF88    12B recs (idx into tag 75)
  87 Takedowns   Character_Handler::ProcessTakedownPos    sub_36B20         (absent in City01)
  23 (AI)        sub_1FF9C                                 64B recs   (absent in City01)
  71 AI road net sub_57C0    waypoint graph (84B nodes) - not a placement
  74/73/75/76/78/85/34/36  AI / link / action / zone aux tables (no direct gizmo)

=== VEHICLE record (tag 15, 160 bytes) - offsets are FILE == RUNTIME ===
  +0x08  u16    vehicle TYPE id (-> pflib.vehicles registry; e.g. 0=Police_Pursuit)
  +0x0A  i16    runtime handle  (-1 in file)
  +0x10  f32[3] transform matrix ROW0 (orientation; world-space, gap-padded mat4)
  +0x18  f32    (row0.z used with row0.x for yaw heading)
  +0x24  f32    matrix ROW1 (Y axis; == 1.0, yaw-only rotation about Y)
  +0x30  f32[3] matrix ROW2
  +0x40  f32    WORLD POSITION X   <-- confirmed vs land.pspchunk bbox
  +0x44  f32    WORLD POSITION Y   (up; ~0 at ground)
  +0x48  f32    WORLD POSITION Z
  +0x4C  f32    W (== 1.0)         (so +0x10..+0x4C = a row-major 4x4, trans = row3)
  +0x58  u32    flags
  +0x60  i16[*] linked sub-record handles (-1 = none)
  +0x9C  u16    ROLE/TEAM bitmask  (runtime sub_8E95C scans bits:
                 0x80=player, 0x4=cop/special, 0x2=target-pair, 0x10/0x20/0x40 roles)

=== CHARACTER record (tag 17, 80 bytes) ===
  +0x00  u32    active/flag (1)
  +0x08  u32    group id
  +0x0C  f32    radius / activation distance (commonly 100.0)
  +0x10  f32    WORLD POSITION X   <-- confirmed (matches paired vehicle pos exactly)
  +0x14  f32    WORLD POSITION Y
  +0x18  f32    WORLD POSITION Z
  +0x24  f32    (== 1.0)
  +0x2C  u32    character model / skin index (into the level's preloaded char table)

=== OBJECT record (tag 18, 80 bytes) - same family as characters ===
  Treated with the character position layout (+0x10/+0x14/+0x18). Absent in City01,
  so layout is best-effort (kind reported as "object").

Read-only. Heading is derived from matrix row0 (atan2(row0.z, row0.x)).
"""
import math
import struct

MAGIC = b"MSP\x00"

TAG_VEHICLE = 15
TAG_CHARACTER = 17
TAG_OBJECT = 18
TAG_POSEFFECT = 52
TAG_TRIGGER = 84
TAG_MISSION_MARKER = 77
TAG_TAKEDOWN = 87

# stride of the record array for the placement tags we decode
_STRIDE = {
    TAG_VEHICLE: 160,
    TAG_CHARACTER: 80,
    TAG_OBJECT: 80,
    TAG_POSEFFECT: 208,
    TAG_TRIGGER: 40,
}


def is_msp(data: bytes) -> bool:
    return len(data) >= 16 and data[:4] == MAGIC


def _u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def _u16(d, o):
    return struct.unpack_from("<H", d, o)[0]


def _i16(d, o):
    return struct.unpack_from("<h", d, o)[0]


def _f32(d, o):
    return struct.unpack_from("<f", d, o)[0]


def parse_header(data: bytes) -> dict:
    """Return {version, tag_count, tags:[{id, version, offset, size}]}."""
    if not is_msp(data):
        raise ValueError("not an MSP file (bad magic)")
    ver = _u32(data, 4)
    n = _u32(data, 8)
    tags = []
    for i in range(n):
        o = 0x10 + i * 16
        if o + 16 > len(data):
            break
        off, size, tid, tver = struct.unpack_from("<IIII", data, o)
        tags.append({"id": tid, "version": tver, "offset": off, "size": size})
    return {"version": ver, "tag_count": n, "tags": tags}


def _find_tag(hdr, tag_id):
    for t in hdr["tags"]:
        if t["id"] == tag_id:
            return t
    return None


def _tag_block(data, tag):
    """Return (rec_base, count, active_count) for a tag, or None if empty."""
    base = tag["offset"]
    if base + 12 > len(data):
        return None
    rec_off = _u32(data, base)
    count = _u32(data, base + 4)
    active = _u32(data, base + 8)
    return base + rec_off, count, active


def _heading(d, b):
    """Yaw in degrees from transform row0 (x at b, z at b+8)."""
    return round(math.degrees(math.atan2(_f32(d, b + 8), _f32(d, b))), 2)


def _vehicle(d, b, idx):
    role = _u16(d, b + 0x9C)
    return {
        "kind": "vehicle",
        "index": idx,
        "position": [round(_f32(d, b + 0x40), 3),
                     round(_f32(d, b + 0x44), 3),
                     round(_f32(d, b + 0x48), 3)],
        "heading": _heading(d, b + 0x10),
        "type_id": _u16(d, b + 0x08),
        "role_bits": role,
        "is_player": bool(role & 0x80),
        "is_cop": bool(role & 0x04),
    }


def _character(d, b, idx, kind="character"):
    return {
        "kind": kind,
        "index": idx,
        "position": [round(_f32(d, b + 0x10), 3),
                     round(_f32(d, b + 0x14), 3),
                     round(_f32(d, b + 0x18), 3)],
        "group": _u32(d, b + 0x08),
        "type_id": _u32(d, b + 0x2C),
        "radius": round(_f32(d, b + 0x0C), 2),
    }


def list_vehicles(data: bytes) -> list:
    hdr = parse_header(data)
    t = _find_tag(hdr, TAG_VEHICLE)
    if not t:
        return []
    blk = _tag_block(data, t)
    if not blk:
        return []
    base, count, _ = blk
    return [_vehicle(data, base + i * 160, i) for i in range(count)]


def list_characters(data: bytes) -> list:
    hdr = parse_header(data)
    t = _find_tag(hdr, TAG_CHARACTER)
    if not t:
        return []
    blk = _tag_block(data, t)
    if not blk:
        return []
    base, count, _ = blk
    return [_character(data, base + i * 80, i) for i in range(count)]


def list_objects(data: bytes) -> list:
    hdr = parse_header(data)
    t = _find_tag(hdr, TAG_OBJECT)
    if not t:
        return []
    blk = _tag_block(data, t)
    if not blk:
        return []
    base, count, _ = blk
    return [_character(data, base + i * 80, i, kind="object") for i in range(count)]


# effect-definition id -> .pspppprt name (off_1DABF8; partial — extend as needed)
_EFFECT_NAMES = {0: "WaterfallSplash", 1: "CopGunEffect", 2: "BigSteam", 3: "DistantSmoke"}


def _poseffect(d, b, idx):
    eid = _u32(d, b + 0x70)
    return {
        "kind": "effect", "index": idx,
        "position": [round(_f32(d, b + 0x30), 3), round(_f32(d, b + 0x34), 3), round(_f32(d, b + 0x38), 3)],
        "effect_id": eid, "name": _EFFECT_NAMES.get(eid, "effect#%d" % eid),
    }


def list_poseffects(data: bytes) -> list:
    hdr = parse_header(data)
    t = _find_tag(hdr, TAG_POSEFFECT)
    if not t:
        return []
    blk = _tag_block(data, t)
    if not blk:
        return []
    base, count, _ = blk
    return [_poseffect(data, base + i * 208, i) for i in range(count)]


def list_triggers(data: bytes, chars=None) -> list:
    """Triggers (tag 84, 40B) carry no own position — they reference a character
    (tag 17) at +0x04. Position = that character's. action id @ +0x00."""
    hdr = parse_header(data)
    t = _find_tag(hdr, TAG_TRIGGER)
    if not t:
        return []
    blk = _tag_block(data, t)
    if not blk:
        return []
    base, count, _ = blk
    if chars is None:
        chars = list_characters(data)
    out = []
    for i in range(count):
        b = base + i * 40
        tgt = _u32(data, b + 0x04)
        src = _u32(data, b + 0x08)
        pos = chars[tgt]["position"] if 0 <= tgt < len(chars) else None
        out.append({"kind": "trigger", "index": i, "position": pos,
                    "action": _u32(data, b + 0x00), "target": tgt, "source": src})
    return out


def list_entities(data: bytes) -> list:
    """Flat list of placed entities for the level viewer (gizmos).

    Each item: {kind, index, position:[x,y,z] (PSP Y-up world units, same as the
    land.pspchunk terrain), heading (deg, vehicles only), type_id, ...}.
    kinds: "vehicle", "character", "object", "effect", "trigger".
    """
    chars = list_characters(data)
    trig = [t for t in list_triggers(data, chars) if t["position"]]
    return list_vehicles(data) + chars + list_objects(data) + list_poseffects(data) + trig


def write_positions(data: bytes, edits: list) -> bytes:
    """Patch entity positions (and vehicle heading) in place — same byte length.
    edits: [{kind, index, position:[x,y,z], heading?(deg, vehicles)}]."""
    hdr = parse_header(data)
    buf = bytearray(data)
    vt = _find_tag(hdr, TAG_VEHICLE)
    ct = _find_tag(hdr, TAG_CHARACTER)
    ot = _find_tag(hdr, TAG_OBJECT)
    for e in edits:
        k = e.get("kind")
        i = int(e.get("index", -1))
        pos = e.get("position")
        if k == "vehicle" and vt:
            blk = _tag_block(data, vt)
            if blk and 0 <= i < blk[1]:
                b = blk[0] + i * 160
                if pos:
                    struct.pack_into("<3f", buf, b + 0x40, float(pos[0]), float(pos[1]), float(pos[2]))
                if e.get("heading") is not None:
                    th = math.radians(float(e["heading"]))
                    c, s = math.cos(th), math.sin(th)
                    struct.pack_into("<f", buf, b + 0x10, c)
                    struct.pack_into("<f", buf, b + 0x18, s)
                    struct.pack_into("<f", buf, b + 0x30, -s)
                    struct.pack_into("<f", buf, b + 0x38, c)
        elif k in ("character", "object"):
            t = ct if k == "character" else ot
            if t:
                blk = _tag_block(data, t)
                if blk and 0 <= i < blk[1] and pos:
                    struct.pack_into("<3f", buf, blk[0] + i * 80 + 0x10,
                                     float(pos[0]), float(pos[1]), float(pos[2]))
        elif k == "effect" and pos:
            t = _find_tag(hdr, TAG_POSEFFECT)
            if t:
                blk = _tag_block(data, t)
                if blk and 0 <= i < blk[1]:
                    struct.pack_into("<3f", buf, blk[0] + i * 208 + 0x30,
                                     float(pos[0]), float(pos[1]), float(pos[2]))
    return bytes(buf)


def summary(data: bytes) -> dict:
    """Diagnostic: tag table + per-tag record count/stride, for tooling."""
    hdr = parse_header(data)
    rows = []
    for t in hdr["tags"]:
        blk = _tag_block(data, t)
        stride = _STRIDE.get(t["id"])
        rows.append({
            "id": t["id"], "offset": t["offset"], "size": t["size"],
            "count": blk[1] if blk else None,
            "active": blk[2] if blk else None,
            "known_stride": stride,
        })
    return {"version": hdr["version"], "tag_count": hdr["tag_count"], "tags": rows,
            "n_vehicles": len(list_vehicles(data)),
            "n_characters": len(list_characters(data)),
            "n_objects": len(list_objects(data))}
