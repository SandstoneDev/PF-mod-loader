"""
pflib.handling - handling mods for PF USA UCUS98640 vehicles (.psppve).

A .psppve file is a ready object image of the game's Vehicle (Vehicle::Process F8F44 only
relocates pointers), so the handling parameters live in the file: engine, gearbox, final
drive, grip, steering, brakes, suspension and the rigid body mass. The layout and formulas
in this module come from static analysis of the USA executable, checked by reading the
values back in PPSSPP.

Only the four-wheel class (main+4 == 1, 34 USA cars) is editable here. Bikes, boats and
helicopters have other layouts (helicopter flight is code, not data).

Offsets below are relative to Vehicle_Main, which starts at file 0xB0. Edits keep the file
size and never touch pointers. Coupled fields are rewritten together:
  omega_max -> 1/omega_max;  mass -> 1/mass, inverse inertia x m/m', suspension preloads x m'/m.

The result is delivered as a PFMOD 1 data package (runtime provider, canonical 61+):
  resource=data/vehicles/<name>.psppve|files/data/vehicles/<name>.psppve|<bytes>|<fnv1a>
The package holds the edited game file: keep it on the user's machine, do not publish it.

CLI:
  python -m pflib.handling show  (--file F | --iso ISO --vehicle Pursuit)
  python -m pflib.handling make  (--file F | --iso ISO --vehicle Pursuit) --out DIR --id ID
                                 [--set field=value ...] [--scale field=factor ...]
"""
import argparse
import os
import struct
import sys

MAIN = 0xB0
WHEELS = 4
KIND_4WHEEL = 1
BUILD = "a21871faf40b3b47fa4c1d1c6c25fb1b6f10df2be9b6e18488d9facd9fb5890e"

# name: (main offset, help). All f32. Per-wheel / per-suspension fields are listed separately.
FIELDS = {
    "gear_mult": (0x1C, "final drive multiplier, 1.0"),
    "grip_lat_road": (0x140, "lateral grip on road"),
    "grip_lat_off": (0x144, "lateral grip off road"),
    "grip_long_road": (0x148, "longitudinal grip on road"),
    "grip_long_off": (0x14C, "longitudinal grip off road"),
    "grip_scale": (0x150, "common grip multiplier, 1.0"),
    "drag_cd": (0x170, "Cd (force not read by 4Wheel code found so far)"),
    "omega_max": (0x1B0, "max engine speed, rad/s (837.76 = 8000 rpm)"),
    "omega_idle": (0x1B8, "idle engine speed, rad/s"),
    "spin_free": (0x1BC, "engine spin-up without load"),
    "spin_gear": (0x1C0, "engine spin-up in gear, main acceleration lever"),
    "final_drive": (0x7E0, "final drive ratio"),
    "steer_rear_k": (0x7E8, "rear lateral grip x (1 + K*|steer|)"),
    "max_steer": (0x7EC, "max steering angle, rad"),
    "assist_v0": (0x7F4, "yaw assist starts at this speed"),
    "assist_v1": (0x7F8, "yaw assist full at this speed"),
    "assist_limit": (0x804, "yaw assist correction limit per step"),
}
WHEEL_FIELDS = {"brake": (0x80, "wheel brake force"), "steer_k": (0x84, "share of steering angle")}
SUSP_FIELDS = {"spring": (0x60, "spring k, N/m"), "damper": (0x64, "damper c, N*s/m")}
OMEGA_INV = 0x1B4
GEARS, UP, DOWN, GEAR_COUNT = 0x1E0, 0x204, 0x228, 0x24C
WHEEL, WHEEL_STEP, R_EFF = 0x260, 0xD0, 0x78
SUSP, SUSP_STEP, PRELOAD = 0x5A0, 0x90, 0x6C
RB_PTR, RB_MASS, RB_INV_MASS, RB_INV_INERTIA = 0x0C, 0x160, 0x164, (0x50, 0x64, 0x78)


def fnv1a(data):
    h = 2166136261
    for c in data:
        h = ((h ^ c) * 16777619) & 0xFFFFFFFF
    return h


def _f(d, o):
    return struct.unpack_from("<f", d, o)[0]


def _u(d, o):
    return struct.unpack_from("<I", d, o)[0]


def check(data):
    """Same structural check as the PFMODS runtime applies to a .psppve resource."""
    n = len(data)
    if n < 0x1000 or _u(data, 0) != 0xB0:
        return False
    for o in (4, 8):
        v = _u(data, o)
        if v <= 0xB4 or v >= n or v & 3:
            return False
    for o in (0x5C, 0x80):
        v = _u(data, o)
        if v and (v <= 0xB4 or v >= n or v & 3):
            return False
    return data[0xB4] in (1, 3, 4, 5)


def _rb(data):
    rb = _u(data, MAIN + RB_PTR)
    if not (0 < rb < len(data) - 0x200):
        raise ValueError("rigid body offset out of the file: 0x%x" % rb)
    return rb


def read(data):
    """Decode the handling fields of a four-wheel .psppve. Raises ValueError otherwise."""
    if not check(data):
        raise ValueError("not a USA .psppve object image")
    kind = data[0xB4]
    out = {"id": _u(data, MAIN), "kind": kind}
    if kind != KIND_4WHEEL:
        out["editable"] = False
        return out
    out["editable"] = True
    for name, (o, _) in FIELDS.items():
        out[name] = _f(data, MAIN + o)
    count = _u(data, MAIN + GEAR_COUNT)
    if not 3 <= count <= 8:
        raise ValueError("gear count %d" % count)
    out["gear_count"] = count
    out["gears"] = [_f(data, MAIN + GEARS + 4 * i) for i in range(count)]
    out["shift_up"] = [_f(data, MAIN + UP + 4 * i) for i in range(count)]
    out["shift_down"] = [_f(data, MAIN + DOWN + 4 * i) for i in range(count)]
    w = MAIN + WHEEL
    out["r_eff"] = [_f(data, w + WHEEL_STEP * i + R_EFF) for i in range(WHEELS)]
    for name, (o, _) in WHEEL_FIELDS.items():
        out[name] = [_f(data, w + WHEEL_STEP * i + o) for i in range(WHEELS)]
    s = MAIN + SUSP
    for name, (o, _) in SUSP_FIELDS.items():
        out[name] = [_f(data, s + SUSP_STEP * i + o) for i in range(WHEELS)]
    out["preload"] = [_f(data, s + SUSP_STEP * i + PRELOAD) for i in range(WHEELS)]
    rb = _rb(data)
    out["mass"] = _f(data, rb + RB_MASS)
    out["vmax"] = vmax(out)
    # Layout guard: the exporter writes preloads that sum to m*9.81 in every USA car.
    if abs(sum(out["preload"]) - out["mass"] * 9.81) > 0.01 * out["mass"] * 9.81:
        raise ValueError("preloads do not match the mass: layout differs")
    return out


def vmax(f):
    """Vmax = omega_max * avg(r_eff) / (final * gear_mult * top gear), function 10BDBC."""
    top = f["gears"][f["gear_count"] - 1]
    return f["omega_max"] * (sum(f["r_eff"]) / len(f["r_eff"])) / (f["final_drive"] * f["gear_mult"] * top)


def edit(data, set_values=None, scale=None):
    """Return a new file with the changes. set_values/scale: {field: value}. Fields: FIELDS, WHEEL_FIELDS
    and SUSP_FIELDS (applied to all four), "mass", "gears" (list, forward gears only, same count),
    "shift_up"/"shift_down" (list, one value per gear incl. reverse and neutral, share of omega_max)."""
    before = read(data)
    if not before["editable"]:
        raise ValueError("only four-wheel vehicles (kind 1) are editable, this one is kind %d" % before["kind"])
    d = bytearray(data)
    want = {}
    for k, v in (set_values or {}).items():
        want[k] = v
    for k, factor in (scale or {}).items():
        cur = before[k] if k in before else None
        if cur is None:
            raise KeyError(k)
        want[k] = [x * factor for x in cur] if isinstance(cur, list) else cur * factor
    for k, v in want.items():
        if k in FIELDS:
            v = float(v)
            if not v == v or v in (float("inf"), float("-inf")):
                raise ValueError(k)
            if k in ("omega_max", "final_drive", "gear_mult") and v <= 0:
                raise ValueError("%s must be > 0" % k)
            struct.pack_into("<f", d, MAIN + FIELDS[k][0], v)
            if k == "omega_max":
                struct.pack_into("<f", d, MAIN + OMEGA_INV, 1.0 / v)
        elif k in WHEEL_FIELDS or k in SUSP_FIELDS:
            base, step, o = (WHEEL, WHEEL_STEP, WHEEL_FIELDS[k][0]) if k in WHEEL_FIELDS else (SUSP, SUSP_STEP, SUSP_FIELDS[k][0])
            vals = v if isinstance(v, list) else [float(v)] * WHEELS
            if len(vals) != WHEELS:
                raise ValueError("%s needs %d values" % (k, WHEELS))
            for i, x in enumerate(vals):
                struct.pack_into("<f", d, MAIN + base + step * i + o, float(x))
        elif k == "gears":
            vals = [float(x) for x in v]
            n = before["gear_count"]
            if len(vals) != n - 2 or any(x <= 0 for x in vals):
                raise ValueError("gears: %d positive forward ratios expected" % (n - 2))
            for i, x in enumerate(vals):
                struct.pack_into("<f", d, MAIN + GEARS + 4 * (i + 2), x)
        elif k in ("shift_up", "shift_down"):
            vals = [float(x) for x in v]
            n = before["gear_count"]
            if len(vals) != n or any(not 0.0 <= x <= 1.0 for x in vals):
                raise ValueError("%s: %d values in 0..1 expected (index 0 reverse, 1 neutral)" % (k, n))
            for i, x in enumerate(vals):
                struct.pack_into("<f", d, MAIN + (UP if k == "shift_up" else DOWN) + 4 * i, x)
        elif k == "mass":
            m, m2 = before["mass"], float(v)
            if m2 <= 0:
                raise ValueError("mass must be > 0")
            rb = _rb(data)
            struct.pack_into("<f", d, rb + RB_MASS, m2)
            struct.pack_into("<f", d, rb + RB_INV_MASS, 1.0 / m2)
            for o in RB_INV_INERTIA:
                struct.pack_into("<f", d, rb + o, _f(data, rb + o) * m / m2)
            for i in range(WHEELS):
                o = MAIN + SUSP + SUSP_STEP * i + PRELOAD
                struct.pack_into("<f", d, o, _f(data, o) * m2 / m)
        else:
            raise KeyError("unknown field %s" % k)
    out = bytes(d)
    read(out)  # still consistent
    assert len(out) == len(data)
    return out


def package(data, vehicle, out_dir, pid, name=None, description=None, author="me", version="1.0.0", priority=10):
    """Write a PFMOD 1 package folder <out_dir>/<pid> with one .psppve resource. Returns the mod.ini text."""
    if not check(data):
        raise ValueError("file fails the runtime check")
    target = "data/vehicles/%s.psppve" % vehicle.lower()
    p = os.path.join(out_dir, pid)
    f = os.path.join(p, "files", *target.split("/"))
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "wb") as fp:
        fp.write(data)
    ini = ("PFMOD 1\nid=%s\nname=%s\nversion=%s\nauthor=%s\ndescription=%s\ndisc=UCUS98640\nbuild=%s\npriority=%d\n"
           "resource=%s|files/%s|%d|%08x\n") % (pid, name or pid, version, author, description or "Handling mod: " + vehicle,
                                               BUILD, priority, target, target, len(data), fnv1a(data))
    with open(os.path.join(p, "mod.ini"), "w", newline="\n") as fp:
        fp.write(ini)
    return ini


def from_iso(iso_path, vehicle):
    """Read Data/Vehicles/<vehicle>.psppve from the USA ISO (ALL.PAK), in memory."""
    import pycdlib
    iso = pycdlib.PyCdlib()
    iso.open(iso_path)
    base = None
    try:
        for dirname, _dirs, files in iso.walk(iso_path="/"):
            for f in files:
                full = dirname.rstrip("/") + "/" + f
                if full.split(";")[0].lower() == "/psp_game/usrdir/all.pak":
                    base = iso.get_record(iso_path=full).extent_location() * 2048
    finally:
        iso.close()
    if base is None:
        raise ValueError("ALL.PAK not found in the ISO")
    want = ("data/vehicles/%s.psppve" % vehicle).lower()
    with open(iso_path, "rb") as fp:
        fp.seek(base)
        hdr = fp.read(0x8C)
        if hdr[:4] != b"\x02PAK":
            raise ValueError("ALL.PAK not found")
        count, strsz = struct.unpack_from("<II", hdr, 4)
        ents = fp.read(count * 16)
        names = fp.read(strsz)
        for i in range(count):
            off, size, _misc, toff = struct.unpack_from("<IIII", ents, i * 16)
            name = names[toff:names.index(b"\0", toff)].decode("latin1").replace("\\", "/")
            if name.lower() == want:
                fp.seek(base + off)
                return fp.read(size)
    raise KeyError(want)


def _value(text):
    if "," in text:
        return [float(x) for x in text.split(",")]
    return float(text)


def _pairs(items):
    out = {}
    for it in items or []:
        k, _, v = it.partition("=")
        if not v:
            raise SystemExit("expected field=value: %s" % it)
        out[k.strip()] = _value(v.strip())
    return out


def _print(f):
    for k, v in f.items():
        if isinstance(v, float):
            v = round(v, 4)
        elif isinstance(v, list):
            v = [round(x, 4) for x in v]
        print("%-15s %s" % (k, v))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pflib.handling", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("show", "make", "fields"):
        s = sub.add_parser(name)
        if name != "fields":
            s.add_argument("--file")
            s.add_argument("--iso")
            s.add_argument("--vehicle", default="Pursuit")
        if name == "make":
            s.add_argument("--out", required=True)
            s.add_argument("--id", required=True)
            s.add_argument("--name")
            s.add_argument("--description")
            s.add_argument("--author", default="me")
            s.add_argument("--set", action="append", help="field=value (lists: a,b,c,d)")
            s.add_argument("--scale", action="append", help="field=factor")
    a = ap.parse_args(argv)
    if a.cmd == "fields":
        for k, (o, h) in FIELDS.items():
            print("%-15s main+0x%03X  %s" % (k, o, h))
        for k, (o, h) in {**WHEEL_FIELDS, **SUSP_FIELDS}.items():
            print("%-15s x4         %s" % (k, h))
        print("%-15s            rigid body mass, kg (inertia and preloads follow)" % "mass")
        print("%-15s            forward gear ratios, comma list" % "gears")
        print("%-15s            upshift share of omega_max per gear (all gears), comma list" % "shift_up")
        print("%-15s            downshift share per gear, comma list" % "shift_down")
        return 0
    if a.file:
        data = open(a.file, "rb").read()
    elif a.iso:
        data = from_iso(a.iso, a.vehicle)
    else:
        raise SystemExit("--file or --iso required")
    if a.cmd == "show":
        _print(read(data))
        return 0
    before = read(data)
    new = edit(data, _pairs(a.set), _pairs(a.scale))
    after = read(new)
    ini = package(new, a.vehicle, a.out, a.id, a.name, a.description, a.author)
    print("vmax %.3f -> %.3f" % (before["vmax"], after["vmax"]))
    for k in after:
        if after[k] != before.get(k):
            print("  %s: %s -> %s" % (k, before.get(k), after[k]))
    print(ini, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
