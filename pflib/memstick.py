"""
pflib.memstick - runtime settings and bundled mods on the user's memory stick (PSP card or the
PPSSPP memstick folder). Pursuit Force USA (UCUS98640) with the mod runtime installed.

The files are the ones the runtime reads and writes itself, in the same formats:

  PSP/SGPROBE/UCUS98640/fps.ini        exactly "SGP_FPS 1\\nfps=30|60|unlimited\\n" (LF); no file = 30
  PSP/MODS/UCUS98640/settings.ini      "PFMODSET 1" then "<id>=0|1" lines (which packages are on)
  PSP/MODS/UCUS98640/<id>/             a package folder (mod.ini, lang/, files/)
  PSP/MODS/UCUS98640/features/<id>.ini "PFFEATURESET 1", feature=<id>, schema=<n>, then every
                                       value.<key>=<int> of the schema exactly once (strict parser)

Every write goes to <name>.tmp first; a valid previous file becomes <name>.bak (as the runtime
does on SAVE), then the .tmp is renamed. settings.ini keeps the lines of other packages. A file
that exists but is not in the expected format, and a package folder whose files differ from the
bundled ones, are reported as conflicts and only replaced with force=True (the UI asks first).

The bundled packages (pflib/data/mods/<id>) are our own files: manifests, texts, icons.

    BUILTIN                     id -> description of the package and its settings fields
    read_state(root) -> dict    what is on the stick now
    apply(root, want, force=False) -> dict
        want = {"fps": "30"|"60"|"unlimited"|None, "remove": [bundled mod id, ...],
                "mods": {id: {"enabled": bool, "values": {key: int}}},
                "loader": {"target": "ppsspp"|"cfw", "enabled": bool, "kit": "<kit.json>"}|None}

The "loader" part (pflib.loader_install) puts the runtime on the stick as a PPSSPP or CFW plugin,
so the game image stays unchanged; it goes through the same plan/apply and the same safe writes.
"""
import os
from pathlib import Path

GAME = "UCUS98640"
MODS_DIR = "PSP/MODS/" + GAME
PROBE_DIR = "PSP/SGPROBE/" + GAME
FPS_MODES = ("30", "60", "unlimited")
DATA = Path(__file__).resolve().parent / "data" / "mods"
SETTINGS_MAX = 1024             # runtime buffer of settings.ini
FEATURE_MAX = 2048              # MOD_FEATURE_FILE_MAX
MOD_MAX = 16                    # packages in the runtime catalog


def _f(key, kind, lo, hi, default, label, help=""):
    return {"key": key, "type": kind, "min": lo, "max": hi, "default": default, "label": label, "help": help}


# Fields, ranges and defaults as the runtime registers them (runtime/mods/gameplay/*_feature.c).
BUILTIN = {
    "game-limits": {
        "name": "Game limits", "schema": 4,
        "description": "Jump and shoot limits: jump or shoot at any vehicle, jump zone and lock-on range.",
        "fields": [
            _f("jump-any-vehicle", "bool", 0, 1, 0, "Jump onto any vehicle"),
            _f("jump-range", "bool", 0, 1, 0, "Change the jump range"),
            _f("jump-zone-pct", "int", 25, 4000, 100, "Jump zone, %", "native 100; up to 4000 from build 70"),
            _f("show-jump-zone", "bool", 0, 1, 0, "Show the jump zone"),
            _f("shoot-any-vehicle", "bool", 0, 1, 0, "Shoot at any vehicle"),
            _f("target-range", "bool", 0, 1, 0, "Change the lock-on range"),
            _f("range-pct", "int", 25, 400, 100, "Lock-on range, %", "native 100"),
            _f("show-target-zone", "bool", 0, 1, 0, "Show the lock-on zone"),
            _f("jump-no-traffic", "bool", 0, 1, 0, "No jumps onto traffic", "jump only onto enemies and mission targets"),
            _f("instant-kill", "bool", 0, 1, 0, "Instant kill", "player bullets kill with one hit"),
        ]},
    "graphics": {
        "name": "Graphics", "schema": 1,
        "description": "Engine settings: draw distance, fog, curved surfaces.",
        "fields": [
            _f("draw-dist", "int", 500, 1024, 500, "Draw distance", "native 500; 640 a longer view, 768 further"),
            _f("fog-mode", "int", 0, 2, 0, "Fog", "0 native, 1 far (ends just before the draw distance), 2 none"),
            _f("curve-quality", "int", 0, 3, 0, "Curved surfaces detail", "0 native .. 3 finest"),
        ]},
    "vehicle-exit": {
        "name": "Vehicle exit", "schema": 1,
        "description": "Triangle leaves a stopped car and returns to it; walk and shoot. Jumps onto helicopters and boss cars.",
        "fields": [
            _f("jump-helicopter", "bool", 0, 1, 0, "Jump onto helicopters"),
            _f("jump-any-seat", "bool", 0, 1, 0, "Ignore mission seat locks"),
            _f("boss-landing", "bool", 0, 1, 0, "Landing spots for boss cars", "from the next mission load"),
        ]},
    "quick-start": {
        "name": "Quick start", "schema": 1,
        "description": "Skip the intro: title, intro movie and Press START go straight to loading the save.",
        "needs": "a mod runtime with the quick-start feature",
        "fields": [
            _f("skip-intro", "bool", 0, 1, 0, "Skip intro"),
        ]},
}


class StickError(Exception):
    pass


# --- formats ---------------------------------------------------------------------------------

def _ascii_text(data, limit):
    """Text the runtime accepts: printable ASCII, LF or CRLF, last byte LF. Lines without CR."""
    if not data or len(data) > limit or not data.endswith(b"\n"):
        return None
    for i, c in enumerate(data):
        if c not in (10, 13) and not 32 <= c <= 126:
            return None
        if c == 13 and (i + 1 == len(data) or data[i + 1] != 10):
            return None
    return [ln[:-1] if ln.endswith("\r") else ln for ln in data.decode("ascii").split("\n")[:-1]]


def _mod_id(s):
    """mod_id() of the runtime: 1..39 characters of a-z, 0-9, '-', '_'."""
    return 0 < len(s) < 40 and all(c in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in s)


def parse_fps(data):
    for m in FPS_MODES:
        if data == ("SGP_FPS 1\nfps=%s\n" % m).encode("ascii"):
            return m
    return None


def fps_bytes(mode):
    if mode not in FPS_MODES:
        raise StickError("fps must be one of %s" % ", ".join(FPS_MODES))
    return ("SGP_FPS 1\nfps=%s\n" % mode).encode("ascii")


def parse_settings(data):
    """[(id, 0|1)] in file order, or None when the file is not a valid PFMODSET 1."""
    lines = _ascii_text(data, SETTINGS_MAX)
    if not lines or lines[0] != "PFMODSET 1":
        return None
    out, seen = [], set()
    for ln in lines[1:]:
        if not ln:
            continue
        k, sep, v = ln.partition("=")
        if not sep or not _mod_id(k) or v not in ("0", "1") or k in seen or len(seen) == MOD_MAX:
            return None
        seen.add(k)
        out.append((k, int(v)))
    return out


def settings_bytes(pairs):
    if len(pairs) > MOD_MAX:
        raise StickError("settings.ini would list more than %d packages" % MOD_MAX)
    data = ("PFMODSET 1\n" + "".join("%s=%d\n" % (k, v) for k, v in pairs)).encode("ascii")
    if len(data) > SETTINGS_MAX:
        raise StickError("settings.ini would exceed %d bytes" % SETTINGS_MAX)
    return data


def _fields(mod_id):
    return BUILTIN[mod_id]["fields"]


def defaults(mod_id):
    return {f["key"]: f["default"] for f in _fields(mod_id)}


def parse_feature(mod_id, data):
    """{key: int} of a valid features/<id>.ini, else None (the runtime's strict rules)."""
    spec = BUILTIN[mod_id]
    lines = _ascii_text(data, FEATURE_MAX)
    if not lines or lines[0] != "PFFEATURESET 1":
        return None
    fields = {f["key"]: f for f in spec["fields"]}
    seen, values = set(), {}
    for ln in lines[1:]:
        if not ln:
            continue
        k, sep, v = ln.partition("=")
        if not sep or k in seen:
            return None
        seen.add(k)
        if k == "feature":
            if v != mod_id:
                return None
        elif k == "schema":
            if not v.isdigit() or int(v) != spec["schema"]:
                return None
        elif k.startswith("value.") and k[6:] in fields:
            f = fields[k[6:]]
            try:
                n = int(v)
            except ValueError:
                return None
            if v.strip() != v or not f["min"] <= n <= f["max"]:
                return None
            values[k[6:]] = n
        else:
            return None
    if seen != {"feature", "schema"} | {"value." + k for k in fields}:
        return None
    return values


def feature_bytes(mod_id, values):
    spec = BUILTIN[mod_id]
    out = "PFFEATURESET 1\nfeature=%s\nschema=%d\n" % (mod_id, spec["schema"])
    for f in spec["fields"]:
        v = values.get(f["key"], f["default"])
        if isinstance(v, bool):
            v = int(v)
        if not isinstance(v, int) or not f["min"] <= v <= f["max"]:
            raise StickError("%s: %s must be %d..%d" % (mod_id, f["key"], f["min"], f["max"]))
        out += "value.%s=%d\n" % (f["key"], v)
    return out.encode("ascii")


# --- disk ------------------------------------------------------------------------------------

def _read(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except FileNotFoundError:
        return None


def _write_safe(path, data, valid_old):
    """The runtime's save order: <stem>.tmp, verified; a valid old file becomes <stem>.bak; rename.
    An old file the runtime cannot read is kept as <stem>.old (the runtime never reads it)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stem = path.with_suffix("")
    tmp, bak = stem.with_suffix(".tmp"), stem.with_suffix(".bak")
    with open(tmp, "wb") as fh:
        fh.write(data)
    if _read(tmp) != data:
        raise StickError("write check failed: %s" % tmp)
    if path.exists():
        if valid_old:
            if bak.exists():
                os.remove(bak)
            os.replace(path, bak)
        else:
            os.replace(path, stem.with_suffix(".old"))
    os.replace(tmp, path)


def package_files(mod_id):
    """[(relative path in the package, bytes)] of a bundled package."""
    base = DATA / mod_id
    out = []
    for dp, _ds, fs in os.walk(base):
        for f in sorted(fs):
            full = Path(dp) / f
            out.append((full.relative_to(base).as_posix(), full.read_bytes()))
    return sorted(out)


def _check_root(root):
    r = Path(root)
    if not str(root).strip() or not r.is_dir():
        raise StickError("memory stick folder not found: %s" % root)
    return r


def read_state(root):
    r = _check_root(root)
    mods = r / MODS_DIR
    fps_raw = _read(r / PROBE_DIR / "fps.ini")
    fps = parse_fps(fps_raw) if fps_raw is not None else None
    set_raw = _read(mods / "settings.ini")
    pairs = parse_settings(set_raw) if set_raw is not None else None
    on = dict(pairs or [])
    out = {"root": str(r), "psp_folder": (r / "PSP").is_dir(),
           "fps": fps or "30", "fps_file": "missing" if fps_raw is None else ("ok" if fps else "invalid"),
           "settings_file": "missing" if set_raw is None else ("ok" if pairs is not None else "invalid"),
           "other_packages": [k for k, _v in (pairs or []) if k not in BUILTIN], "mods": {}}
    for mod_id, spec in BUILTIN.items():
        files = package_files(mod_id)
        have = [(rel, _read(mods / mod_id / rel)) for rel, _b in files]
        state = "missing" if all(b is None for _r, b in have) else (
            "same" if all(b == data for (_r, b), (_r2, data) in zip(have, files)) else "different")
        values, source = defaults(mod_id), "default"
        if spec["schema"]:
            for name, src in (("%s.ini" % mod_id, "file"), ("%s.bak" % mod_id, "backup")):
                raw = _read(mods / "features" / name)
                v = parse_feature(mod_id, raw) if raw is not None else None
                if v is not None:
                    values, source = v, src
                    break
                if raw is not None and src == "file":
                    source = "invalid"
        out["mods"][mod_id] = {"package": state, "enabled": bool(on.get(mod_id, 0)),
                               "values": values, "values_source": source}
    from . import loader_install
    out["loader"] = loader_install.read_state(r)
    return out


def plan(root, want):
    """(actions, conflicts): what apply() would write. Nothing is written here."""
    r = _check_root(root)
    mods = r / MODS_DIR
    actions, conflicts = [], []
    fps = want.get("fps")
    if fps is not None:
        path = r / PROBE_DIR / "fps.ini"
        raw = _read(path)
        data = fps_bytes(fps)
        if raw != data:
            if raw is not None and parse_fps(raw) is None:
                conflicts.append({"path": str(path), "why": "not an fps.ini the runtime reads"})
            actions.append({"kind": "file", "path": path, "data": data, "valid_old": parse_fps(raw or b"") is not None})
    wanted = want.get("mods") or {}
    removed = list(want.get("remove") or [])
    for mod_id in list(wanted) + removed:
        if mod_id not in BUILTIN:
            raise StickError("unknown bundled mod: %s" % mod_id)
    for mod_id in removed:
        if (wanted.get(mod_id) or {}).get("enabled"):
            raise StickError("%s is both installed and removed" % mod_id)
    set_path = mods / "settings.ini"
    raw = _read(set_path)
    pairs = parse_settings(raw) if raw is not None else []
    if pairs is None:
        conflicts.append({"path": str(set_path), "why": "not a PFMODSET 1 file; replacing it drops its lines"})
        pairs = []
    new_pairs = list(pairs)
    for mod_id, w in wanted.items():
        bit = 1 if w.get("enabled") else 0
        for i, (k, _v) in enumerate(new_pairs):
            if k == mod_id:
                new_pairs[i] = (k, bit)
                break
        else:
            if mod_id not in removed:
                new_pairs.append((mod_id, bit))
        if not w.get("enabled"):
            continue
        for rel, data in package_files(mod_id):
            path = mods / mod_id / rel
            old = _read(path)
            if old == data:
                continue
            if old is not None:
                conflicts.append({"path": str(path), "why": "differs from the bundled package"})
            actions.append({"kind": "file", "path": path, "data": data, "plain": True, "keep_old": old is not None})
        if BUILTIN[mod_id]["schema"]:
            vals = dict(defaults(mod_id))
            vals.update(w.get("values") or {})
            data = feature_bytes(mod_id, vals)
            path = mods / "features" / ("%s.ini" % mod_id)
            old = _read(path)
            if old != data:
                valid = old is not None and parse_feature(mod_id, old) is not None
                if old is not None and not valid:
                    conflicts.append({"path": str(path), "why": "not a settings file the runtime reads"})
                actions.append({"kind": "file", "path": path, "data": data, "valid_old": valid})
    for mod_id in removed:
        # only our own package: files equal to the bundled ones go; a changed file stays (reported)
        new_pairs = [(k, v) for k, v in new_pairs if k != mod_id]
        for rel, data in package_files(mod_id):
            path = mods / mod_id / rel
            old = _read(path)
            if old is None:
                continue
            actions.append({"kind": "delete" if old == data else "keep", "path": path, "package": mod_id})
    if (wanted or removed) and (raw is None or new_pairs != pairs or parse_settings(raw) is None):
        data = settings_bytes(new_pairs)
        if data != raw:
            actions.append({"kind": "file", "path": set_path, "data": data,
                            "valid_old": raw is not None and parse_settings(raw) is not None})
    if want.get("loader"):
        from . import loader_install
        try:
            more, more_conflicts = loader_install.plan(r, want["loader"])
        except loader_install.LoaderError as e:
            raise StickError(str(e))
        actions += more
        conflicts += more_conflicts
    return actions, conflicts


def apply(root, want, force=False):
    """Write the wanted state. With conflicts and force=False nothing is written."""
    actions, conflicts = plan(root, want)
    if conflicts and not force:
        return {"ok": False, "written": [], "conflicts": conflicts}
    written, removed, kept = [], [], []
    for a in actions:
        if a["kind"] == "keep":
            kept.append(str(a["path"]))
            continue
        if a["kind"] == "delete":
            os.remove(a["path"])
            removed.append(str(a["path"]))
            top = Path(root) / MODS_DIR / a["package"]
            d = a["path"].parent
            while d != top.parent and d.is_dir() and not any(d.iterdir()):
                d.rmdir()                   # empty folders of the removed package, up to <id>/
                d = d.parent
            continue
        if a.get("plain"):
            a["path"].parent.mkdir(parents=True, exist_ok=True)
            tmp = Path(str(a["path"]) + ".tmp")
            tmp.write_bytes(a["data"])
            if a.get("keep_old"):           # the user's own version of a package file
                os.replace(a["path"], str(a["path"]) + ".old")
            os.replace(tmp, a["path"])
        else:
            _write_safe(a["path"], a["data"], a.get("valid_old", False))
        written.append(str(a["path"]))
    return {"ok": True, "written": written, "removed": removed, "kept": kept, "conflicts": conflicts}
