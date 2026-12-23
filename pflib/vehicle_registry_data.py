"""pflib.vehicle_registry_data - vehicle registry from the game's data files (no executable).

The full registry (vehicles_registry.json, pflib.userdata) is not shipped with the tool. Without
it, part of the registry can still be read from the vehicle models themselves:

  .psppve   a vehicle object image. u32 at file offset 0 is the offset of the Vehicle_Main
            object; Vehicle_Main +0x00 = vehicle id (index of the game's vehicle table),
            +0x04 = physics kind (1 four wheels, 3 two wheels, 4 helicopter, 5 boat),
            +0x08 = body shape number.

So each model file gives: id -> model path, kind, shape. The vehicle name used here is the
model file name, or, with table_names=True, the identifier the game's data files use for it:

  Resource.INP  inside each mission bundle (.stf) lists the vehicles of the level by table
                identifier (key Vehicle_Model). Most identifiers equal a model file name. When
                in a bundle exactly one identifier and exactly one of the bundle's model files
                stay unmatched, they are taken as one vehicle; a pair seen in several bundles
                and never contradicted is used. This reads every bundle, so it is optional.

What the data files do not give, and only the executable has:

  - table entries that have no model file;
  - the vehicle class (class code, class name) and the engine sound bank of a class
    (GameAudio.vib names sound categories, but nothing maps a vehicle to one).

Those fields are None/empty in a registry built here ("source": "data"); pflib.vehicles
then shows vehicles by number, model and kind, without class-derived paths.

The registry has the same shape as vehicles_registry.json:
  {"source": "data", "vehicles": [{"id", "name", "model_path", "class_code": None,
    "kind_code", "kind", "shape"}], "classes": [], "conflicts": [...], "skipped": [...]}

Usage:
  python -m pflib.vehicle_registry_data <project dir | unpacked game dir> [--json] [--table-names]
"""
import argparse
import json
import os
import struct
import sys

MODEL_DIR = "data/vehicles/"
MODEL_EXT = ".psppve"
# Vehicle_Main +0x04 (the class Vehicle::Process builds); names as in pflib.handling.
KIND_NAMES = {1: "4Wheel", 3: "2Wheel", 4: "Heli", 5: "Boat"}
_MAX_ID = 4096          # sanity bound for an id read from a file
_MAX_MAIN_OFF = 0x1000  # Vehicle_Main follows a short header


class VehicleDataError(ValueError):
    """Not a vehicle object image."""


def read_header(data):
    """{'id', 'kind_code', 'kind', 'shape'} from the start of a .psppve image."""
    if len(data) < 16:
        raise VehicleDataError("file too short")
    main_off, = struct.unpack_from("<I", data, 0)
    if main_off < 4 or main_off > _MAX_MAIN_OFF or main_off % 4 or main_off + 12 > len(data):
        raise VehicleDataError("no Vehicle_Main offset at file start")
    vid, kind, shape = struct.unpack_from("<3I", data, main_off)
    if vid >= _MAX_ID:
        raise VehicleDataError("vehicle id %d out of range" % vid)
    return {"id": vid, "kind_code": kind, "kind": KIND_NAMES.get(kind, "kind%d" % kind), "shape": shape}


def _game_path(rel):
    """(game path lower case '/', inside_stf) of a project rel or an unpacked-dir rel."""
    from .reachability import _to_game_path
    gp, stf = _to_game_path(rel)
    return gp, stf is not None


def model_rels(rels):
    """{game_path: rel} of vehicle models among project rels. A model in the data PAK (or a
    plain unpacked tree) wins over its copies inside level bundles."""
    out = {}
    for rel in sorted(rels):
        gp, in_stf = _game_path(rel)
        i = gp.find(MODEL_DIR)
        if i < 0 or not gp.endswith(MODEL_EXT) or "/" in gp[i + len(MODEL_DIR):]:
            continue
        gp = gp[i:]
        if gp not in out or (not in_stf and out[gp][1]):
            out[gp] = (rel, in_stf)
    return {gp: v[0] for gp, v in out.items()}


def _stem(path):
    base = path.replace("\\", "/").rsplit("/", 1)[-1]
    return base[: -len(MODEL_EXT)] if base.lower().endswith(MODEL_EXT) else base


def _vehicle_models_named(node, out):
    """Values of every 'Vehicle_Model' pair in an INP tree."""
    for k, v in node.pairs:
        if k == "Vehicle_Model" and isinstance(v, str):
            out.add(v)
    for c in node.children:
        _vehicle_models_named(c, out)
    return out


def bundle_pair(bundle):
    """(model stem lower, table identifier) when a mission bundle (STF bytes) leaves exactly
    one identifier of its Resource.INP and one of its model files unmatched; else None."""
    from . import script, stf
    names = [e["name"] for e in stf.list_files(bundle)]
    res = [n for n in names if n.replace("\\", "/").rsplit("/", 1)[-1].lower() == "resource.inp"]
    if not res:
        return None
    idents = _vehicle_models_named(script.parse(stf.extract(bundle, res[0])), set())
    stems = {_stem(n).lower() for n in names if n.lower().endswith(MODEL_EXT)}
    left_i = {i for i in idents if i.lower() not in stems}
    left_m = stems - {i.lower() for i in idents}
    if len(left_i) == 1 and len(left_m) == 1:
        return left_m.pop(), left_i.pop()
    return None


def infer_table_names(bundles):
    """{model stem lower: identifier} from bytes of level bundles (see the module doc).
    A model or identifier that pairs differently in two bundles is dropped."""
    seen = {}
    for data in bundles:
        try:
            pair = bundle_pair(data)
        except Exception:
            continue
        if pair:
            seen.setdefault(pair[0], set()).add(pair[1])
    out = {m: next(iter(s)) for m, s in seen.items() if len(s) == 1}
    used = {}
    for m, i in out.items():
        used.setdefault(i.lower(), []).append(m)
    return {m: i for m, i in out.items() if len(used[i.lower()]) == 1}


def _bundle_rels(rels):
    """Level bundle files (.stf) among rels; files inside a mounted bundle are not bundles."""
    return sorted(r for r in rels if r.lower().endswith(".stf") and ".stf__unpacked/" not in r.lower())


def build_registry(models, names=None):
    """Registry from [(path, bytes)] of .psppve files (only the file name of `path` is used).
    names: {model stem lower: identifier} (infer_table_names). Files that are not vehicle images
    are listed in 'skipped'; two files with one id: the first by file name is kept, the
    other listed in 'conflicts'."""
    names = names or {}
    by_id, conflicts, skipped = {}, [], []
    named = [(p.replace("\\", "/").rsplit("/", 1)[-1], d) for p, d in models]
    for base, data in sorted(named, key=lambda m: m[0].lower()):
        path = "Data/Vehicles/" + base
        try:
            h = read_header(data)
        except VehicleDataError as e:
            skipped.append({"model_path": path, "error": str(e)})
            continue
        stem = _stem(base)
        name = names.get(stem.lower(), stem)
        if h["id"] in by_id:
            conflicts.append({"id": h["id"], "model_path": path, "kept": by_id[h["id"]]["model_path"]})
            continue
        by_id[h["id"]] = {"id": h["id"], "name": name, "model_path": path, "class_code": None,
                          "kind_code": h["kind_code"], "kind": h["kind"], "shape": h["shape"]}
        if name != stem:
            by_id[h["id"]]["name_source"] = "resource.inp"
    return {"source": "data", "vehicles": [by_id[i] for i in sorted(by_id)], "classes": [],
            "conflicts": conflicts, "skipped": skipped}


def from_project(project, table_names=False):
    """Registry from an open pflib.project.Project (lazy or not); nothing is extracted.
    table_names=True also reads every level bundle for the table identifiers (slower)."""
    files = project.list_files()
    rels = model_rels(files)
    names = None
    if table_names:
        names = infer_table_names(project.read_bytes(r) for r in _bundle_rels(files))
    return build_registry([(rel, project.read_bytes(rel)) for rel in rels.values()], names)


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def from_dir(root, table_names=False):
    """Registry from an unpacked game tree (a folder that has Data/Vehicles/*.psppve, or a
    project's working/ folder); level bundles are its .stf files."""
    rels = []
    for dp, _dirs, fs in os.walk(root):
        for f in fs:
            if f.lower().endswith((MODEL_EXT, ".stf")):
                rels.append(os.path.relpath(os.path.join(dp, f), root).replace("\\", "/"))
    items = [(rel, _read(os.path.join(root, rel))) for rel in model_rels(rels).values()]
    names = None
    if table_names:
        names = infer_table_names(_read(os.path.join(root, r)) for r in _bundle_rels(rels))
    return build_registry(items, names)


def load(path, table_names=False):
    """Registry from a project directory (has project.json) or an unpacked game tree."""
    if not os.path.isdir(path):
        raise OSError("not a directory: %s" % path)
    if os.path.isfile(os.path.join(path, "project.json")):
        from .project import Project
        return from_project(Project.open_existing(path), table_names)
    return from_dir(path, table_names)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pflib.vehicle_registry_data",
                                 description="List the vehicles named by the game's model files "
                                             "(id, model, kind), without the executable.")
    ap.add_argument("path", help="project directory or unpacked game directory")
    ap.add_argument("--json", action="store_true", help="print the registry as JSON")
    ap.add_argument("--table-names", action="store_true",
                    help="also read the level bundles for the game's vehicle identifiers (slower)")
    a = ap.parse_args(argv)
    try:
        reg = load(a.path, a.table_names)
    except (OSError, ValueError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(reg, indent=1))
        return 0
    for v in reg["vehicles"]:
        print("%3d  %-22s %-7s shape %-3d %s" % (v["id"], v["name"], v["kind"], v["shape"], v["model_path"]))
    for c in reg["conflicts"]:
        print("conflict: id %d in %s (kept %s)" % (c["id"], c["model_path"], c["kept"]), file=sys.stderr)
    print("%d vehicles from model files" % len(reg["vehicles"]), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
