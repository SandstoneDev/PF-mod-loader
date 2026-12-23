"""
pflib.vehicles — Vehicle asset graph for the web "Vehicle hub".

Registry (id -> name, model path, class) comes from vehicles_registry.json in the user data
directory (pflib.userdata) when the user has one. Without that file the registry
is read from the open project's model files (pflib.vehicle_registry_data): id, model,
kind and shape, but no class, so no class-derived sound/animation/camera paths.
resolve() turns an id into the full set of asset paths;
read_stats() reads the 58x4 float32 VehicleStats.dat row (UI bars: Accel/Handling/
Durability/TopSpeed). Driving parameters (engine, gearbox, final drive, grip, brakes,
suspension, mass) live in the .psppve object image: see pflib.handling. Per-surface
friction is in Data/Surfaces.inp.
"""
import json
import os
import struct

from . import script as _script

_REG = None            # registry from the EBOOT file; False when there is none
_DATA_REG = {}         # project root -> (project, registry from its model files)
# anim shape file per class (Data/Vehicles/Animation/<Shape>.anp), best-effort
_SHAPE_BY_CLASS = {0: "Sportscar", 1: "Salooncar", 5: "Truck", 6: "Jeep", 7: "SUV"}
# driver-in-vehicle skinned pose per class (Data/Characters/Male1_<X>.anp) — the
# PLAYABLE animation (21-bone char skeleton); vehicle-part .anp targets runtime
# node-matrix indices assigned in EBOOT C and is not bindable to flat decode meshes.
_DRIVER_BY_CLASS = {0: "Male1_SportsCar", 1: "Male1_SaloonCar", 2: "Male1_Helicopter",
                    3: "Male1_Bike", 4: "Male1_Bike", 5: "Male1_Truck", 6: "Male1_Jeep",
                    7: "Male1_SUV", 8: "Male1_Bus", 9: "Male1_Bus", 10: "Male1_Helicopter"}
# CameraEditor.inp Vehicle_Classes entry name per class (chase-camera tuning).
_CAMERA_ENTRY_BY_CLASS = {0: "Sports Car", 1: "Saloon Car", 2: "Heli", 3: "Bike", 4: "Bike",
                          5: "Truck", 6: "Jeep", 7: "SUV", 8: "Boat", 9: "Boat", 10: "Heli"}
SHARED_BUNDLE = "Data/Vehicles/shared.pspptb"
STATS_DAT = "Data/Frontend/VehicleSelect/VehicleStats.dat"
SURFACES_INP = "Data/Surfaces.inp"
CAMERA_INP = "Data/Tools/CameraEditor.inp"


def _eboot_registry():
    """The registry file in the user data directory (pflib.userdata), or None."""
    global _REG
    if _REG is None:
        from . import userdata
        p = userdata.ensure(userdata.REGISTRY_FILE)
        reg = None
        if p:
            try:
                with open(p, "r", encoding="utf-8") as f:
                    reg = json.load(f)
                reg.setdefault("source", "eboot")
            except Exception:
                reg = None
        _REG = reg if reg and reg.get("vehicles") else False
    return _REG or None


def _data_registry(project):
    """The registry read from the project's model files (cached per project)."""
    key = str(getattr(project, "root", id(project)))
    hit = _DATA_REG.get(key)
    if hit is None or hit[0] is not project:
        from . import vehicle_registry_data
        try:
            reg = vehicle_registry_data.from_project(project)
        except Exception:
            reg = {"source": "data", "vehicles": [], "classes": []}
        hit = _DATA_REG[key] = (project, reg)
    return hit[1]


def registry(reg=None, project=None):
    """The vehicle registry: the supplied dict (tests), else the one generated from the
    user's EBOOT, else the one read from `project`'s model files. Empty without all three."""
    if reg is not None:
        return reg
    r = _eboot_registry()
    if r:
        return r
    if project is not None:
        return _data_registry(project)
    return {"vehicles": [], "classes": []}


def registry_source(reg=None, project=None):
    """'eboot' (full registry), 'data' (from model files) or None (empty)."""
    r = registry(reg, project)
    if not r.get("vehicles"):
        return None
    return r.get("source", "eboot")


def reset_registry():
    """Drop the cached registries (after a new registry file, or a new project)."""
    global _REG
    _REG = None
    _DATA_REG.clear()


def _class(code, reg):
    if code is None:
        return None
    for c in reg.get("classes", []):
        if c["code"] == code:
            return c
    return {"code": code, "name": "class%d" % code, "audio_base": ""}


def _class_name(v, cls):
    return cls["name"] if cls else (v.get("kind") or "?")


def read_stats(dat_bytes: bytes, vid: int):
    """VehicleStats.dat row: 4 float32 at vid*16. Returns dict or None if out of range."""
    off = vid * 16
    if off + 16 > len(dat_bytes):
        return None
    a, h, d, t = struct.unpack_from("<4f", dat_bytes, off)
    return {"acceleration": round(a, 4), "handling": round(h, 4),
            "durability": round(d, 4), "top_speed": round(t, 4)}


def write_stats(dat_bytes: bytes, vid: int, stats: dict) -> bytes:
    """Patch a VehicleStats.dat row in place (same length). Keys missing from `stats` keep the
    values already in the row (a partial update does not zero the other bars)."""
    buf = bytearray(dat_bytes)
    off = vid * 16
    if off + 16 <= len(buf):
        cur = struct.unpack_from("<4f", buf, off)
        keys = ("acceleration", "handling", "durability", "top_speed")
        struct.pack_into("<4f", buf, off, *(float(stats[k]) if k in stats else cur[i] for i, k in enumerate(keys)))
    return bytes(buf)


def read_surfaces(inp_bytes: bytes):
    """Parse Surfaces.inp -> [{name, fields:[[key, value], ...]}] (ordered, lossless).
    SurfaceList is a flat ordered pair list; each surface starts at a 'Name' pair."""
    root = _script.parse(inp_bytes)
    sl = _script.find(root, "SurfaceList")
    rows, cur = [], None
    if sl is not None:
        for k, v in sl.pairs:
            if k == "Name":
                cur = {"name": v, "fields": []}
                rows.append(cur)
            elif cur is not None:
                cur["fields"].append([k, v])
    return rows


def write_surfaces(inp_bytes: bytes, rows) -> bytes:
    """Rebuild Surfaces.inp from edited rows (numeric fields coerced to float)."""
    root = _script.parse(inp_bytes)
    sl = _script.find(root, "SurfaceList")
    if sl is None:
        raise ValueError("no SurfaceList in Surfaces.inp")
    pairs = []
    for r in rows:
        pairs.append(["Name", str(r["name"])])
        for k, v in r.get("fields", []):
            try:
                v = float(v)
            except (TypeError, ValueError):
                pass
            pairs.append([k, v])
    sl.pairs = pairs
    return _script.serialize(root)


def list_vehicles(reg=None, project=None):
    reg = registry(reg, project)
    out = []
    for v in reg.get("vehicles", []):
        out.append({"id": v["id"], "name": v["name"],
                    "class": _class_name(v, _class(v.get("class_code"), reg))})
    return out


def resolve(vid: int, reg=None, project=None) -> dict:
    """Resolve a vehicle id to all its asset paths (forward-slash, project-relative).
    A registry read from model files has no class: sound, animation, driver pose and
    camera entry are then empty."""
    reg = registry(reg, project)
    v = next((x for x in reg.get("vehicles", []) if x["id"] == vid), None)
    if v is None:
        raise KeyError(vid)
    cls = _class(v.get("class_code"), reg)
    code = cls["code"] if cls else None
    model = v["model_path"].replace("\\", "/")
    ab = ((cls or {}).get("audio_base") or "").replace("\\", "/")
    eva = ab + ".eva" if ab else ""
    shape = _SHAPE_BY_CLASS.get(code)
    driver = _DRIVER_BY_CLASS.get(code)
    return {
        "id": vid, "name": v["name"],
        "class": {"code": code, "name": _class_name(v, cls)},
        "kind": v.get("kind"), "body_shape": v.get("shape"),
        "registry_source": reg.get("source", "eboot"),
        "model": model,
        "shared_textures": SHARED_BUNDLE,
        "audio": {"eva": eva, "vbf": eva[:-4] + ".vbf" if eva else ""},
        "anim": "Data/Vehicles/Animation/%s.anp" % shape if shape else "",
        "driver_anp": "Data/Characters/%s.anp" % driver if driver else "",
        "stats_source": STATS_DAT,
        "camera_inp": CAMERA_INP,
        "camera_entry": _CAMERA_ENTRY_BY_CLASS.get(code),
        "handling": {"surfaces_file": SURFACES_INP,
                     "note": "real per-vehicle physics is hardcoded in EBOOT; "
                             "Surfaces.inp (friction) + CameraEditor.inp (chase cam) are the data levers"},
    }
