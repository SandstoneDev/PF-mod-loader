"""
pflib.pfmod - PFMOD 1 data packages for the PF USA runtime (PFMODS.PRX, build 61 and later).

A package overrides game files by logical path on the game loader (0x43D5C), before the
STF/PAK choice, so one resource works in every mission that loads that path. This module
mirrors the runtime rules so a package that passes here is accepted by the game:

  * manifest (runtime manifest parser): keys, printable ASCII, field lengths, priority
    0..999, at most 4 resources, logical path syntax, FNV-1a 32;
  * resource kinds (runtime resource providers): HUD texture, INP, .psppve, .pspptx;
  * budget (runtime mod service): 16 distinct resources, 3 MiB per run.

The package holds game files edited by the user. It stays on the user's machine: do not
publish it.
"""
import os
import re
import struct

DISC = "UCUS98640"
BUILD = "a21871faf40b3b47fa4c1d1c6c25fb1b6f10df2be9b6e18488d9facd9fb5890e"
FILE_MAX = 384 * 1024
RES_MAX = 4
PATH_MAX = 160
MANIFEST_MAX = 4096
LOAD_SLOTS = 16
LOAD_BYTES = 3 * 1024 * 1024
HUD_TARGET = "data/osd/osd_main.pspptx"
HUD_BYTES = 66592
_HUD_HEADER = bytes([0x20, 4, 0, 0, 0x20, 0, 0, 0, 0xcc, 0xcc, 0xcc, 0xcc, 0, 1, 0, 1, 0, 1, 5, 3, 0, 1, 0, 0,
                     0, 8, 0, 0, 7, 1, 0, 0])
FIELD_CAP = {"name": 64, "version": 24, "author": 64, "description": 192}


def fnv1a(data):
    h = 2166136261
    for c in data:
        h = ((h ^ c) * 16777619) & 0xFFFFFFFF
    return h


def mod_id(text):
    """mod_core.c mod_id: 1..39 chars of a-z 0-9 - _."""
    return bool(text) and len(text) < 40 and re.fullmatch(r"[a-z0-9_-]+", text) is not None


def logical_path(text):
    """mod_core.c mod_path: '/' separators, no empty/./.. parts, [A-Za-z0-9/_.-], lower case, < 160.
    Returns the normalised path or None."""
    if not text:
        return None
    p = text.replace("\\", "/")
    if len(p) >= PATH_MAX or not re.fullmatch(r"[A-Za-z0-9/_.\-]+", p):
        return None
    if any(part in ("", ".", "..") for part in p.split("/")):
        return None
    return p.lower()


def _u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def kind(target, size):
    """Resource kind by target path and size, as pf_res_kind: 'hud', 'inp', 'vehicle', 'texture' or None."""
    t = logical_path(target)
    if t is None:
        return None
    if t == HUD_TARGET:
        return "hud" if size == HUD_BYTES else None
    if not t.startswith("data/") or size > FILE_MAX:
        return None
    if t.endswith(".inp") and len(t) > 4:
        return "inp" if size >= 16 else None
    if t.startswith("data/vehicles/") and t.endswith(".psppve") and len(t) > len("data/vehicles/.psppve"):
        return "vehicle" if size >= 0x1000 else None
    if t.endswith(".pspptx") and len(t) > 7:
        return "texture" if size >= 0x40 else None
    return None


def valid(target, data):
    """Whole-file check, as pf_res_valid. Returns (ok, reason)."""
    k = kind(target, len(data))
    n = len(data)
    if k is None:
        return False, "unsupported path or size"
    if k == "hud":
        return (data[:32] == _HUD_HEADER, "HUD texture header differs")
    if k == "inp":
        if n < 8 or data[0] != 1:
            return False, "not a binary INP (byte 0 must be 1)"
        root = _u32(data, 4)
        return (8 <= root < n and not root & 3, "INP root offset out of the file")
    if k == "vehicle":
        if _u32(data, 0) != 0xB0:
            return False, "not a vehicle object image (+0 != 0xB0)"
        for o in (4, 8):
            v = _u32(data, o)
            if v <= 0xB4 or v >= n or v & 3:
                return False, "vehicle offset +%d out of the file" % o
        for o in (0x5C, 0x80):
            v = _u32(data, o)
            if v and (v <= 0xB4 or v >= n or v & 3):
                return False, "vehicle offset +0x%X out of the file" % o
        return (data[0xB4] in (1, 3, 4, 5), "unknown vehicle kind %d" % data[0xB4])
    # texture: three layouts of the shipped corpus, palette format 3
    if n < 0x14:
        return False, "texture header too short"
    pix, pal = _u32(data, 0), _u32(data, 4)
    w, h, bw = struct.unpack_from("<HHH", data, 0xC)
    pf, plf = data[0x12], data[0x13]
    if plf != 3:
        return False, "palette format %d (3 expected)" % plf
    layouts = {(5, 0x20, 0x420): 8, (4, 0x20, 0x60): 4, (3, 0, 0x20): 32}
    bits = layouts.get((pf, pal, pix))
    if bits is None:
        return False, "texture layout fmt %d pal 0x%X pix 0x%X not supported" % (pf, pal, pix)
    if not w or not h or w > 512 or h > 512 or bw < w or bw > 512:
        return False, "texture size %dx%d buffer %d" % (w, h, bw)
    return (pix + bw * h * bits // 8 <= n, "texture pixels past the end of the file")


def _check_text(key, value):
    if not value or len(value) >= FIELD_CAP.get(key, 1 << 30):
        raise ValueError("%s: 1..%d characters" % (key, FIELD_CAP.get(key, 0) - 1))
    if any(not 32 <= ord(c) <= 126 for c in value):
        raise ValueError("%s: printable ASCII only (the runtime refuses other bytes)" % key)


def manifest(pid, resources, name=None, version="1.0.0", author="me", description=None, priority=10):
    """mod.ini text. resources: [(target, file, data)]."""
    if not mod_id(pid):
        raise ValueError("id: 1..39 characters a-z 0-9 - _")
    name = name or pid
    description = description or "Data mod"
    for k, v in (("name", name), ("version", version), ("author", author), ("description", description)):
        _check_text(k, v)
    if not 0 <= int(priority) <= 999:
        raise ValueError("priority: 0..999")
    if not 1 <= len(resources) <= RES_MAX:
        raise ValueError("a package holds 1..%d resources" % RES_MAX)
    lines = ["PFMOD 1", "id=" + pid, "name=" + name, "version=" + version, "author=" + author,
             "description=" + description, "disc=" + DISC, "build=" + BUILD, "priority=%d" % int(priority)]
    seen = set()
    for target, file, data in resources:
        t, f = logical_path(target), logical_path(file)
        if t is None or f is None or not f.startswith("files/"):
            raise ValueError("bad resource path: %s | %s" % (target, file))
        if t in seen:
            raise ValueError("duplicate target %s" % t)
        seen.add(t)
        ok, why = valid(t, data)
        if not ok:
            raise ValueError("%s: %s" % (t, why))
        lines.append("resource=%s|%s|%d|%08x" % (t, f, len(data), fnv1a(data)))
    text = "\n".join(lines) + "\n"
    if len(text) > MANIFEST_MAX:
        raise ValueError("mod.ini longer than %d bytes" % MANIFEST_MAX)
    return text


def export(out_dir, pid, resources, **meta):
    """Write <out_dir>/<pid>/mod.ini and files/<target>. resources: [(target, data)].
    Returns {'dir', 'manifest', 'bytes', 'warnings'}."""
    items = [(logical_path(t), "files/" + (logical_path(t) or ""), d) for t, d in resources]
    text = manifest(pid, items, **meta)
    root = os.path.join(out_dir, pid)
    for t, f, d in items:
        path = os.path.join(root, *f.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fp:
            fp.write(d)
    with open(os.path.join(root, "mod.ini"), "w", newline="\n", encoding="ascii") as fp:
        fp.write(text)
    total = sum((len(d) + 2047) & ~2047 for _, _, d in items)
    warnings = ["The package contains game files edited by you: keep it on your machine, do not publish it."]
    if total > LOAD_BYTES:
        warnings.append("Over the runtime budget (%d bytes > 3 MiB): later resources will be refused." % total)
    return {"dir": root, "manifest": text, "bytes": total, "warnings": warnings}


def parse_manifest(text):
    """Minimal reader for checks in the UI: {'id','priority','resources':[(target,file,bytes,hash)]}."""
    out = {"resources": []}
    lines = text.split("\n")
    if not lines or lines[0].strip() != "PFMOD 1":
        raise ValueError("first line is not PFMOD 1")
    for ln in lines[1:]:
        ln = ln.rstrip("\r")
        if not ln:
            continue
        k, _, v = ln.partition("=")
        if k == "resource":
            parts = v.split("|")
            if len(parts) != 4:
                raise ValueError("bad resource line")
            out["resources"].append((logical_path(parts[0]), logical_path(parts[1]), int(parts[2]), int(parts[3], 16)))
        elif k == "priority":
            out["priority"] = int(v)
        else:
            out[k] = v
    return out
