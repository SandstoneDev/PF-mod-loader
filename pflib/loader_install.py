"""
pflib.loader_install - the mod runtime as a plugin on the memory stick. The game image is not read
or changed: the console or the emulator loads the user's own game as usual and our code
installs its hooks in memory.

Two targets:

  ppsspp  PSP/PLUGINS/pfmods/plugin.ini, PFMODS.PRX, SDBG.PRX
          PPSSPP loads PFMODS.PRX for UCUS98640 before the game starts (memory = 64 gives the game
          the extended memory the runtime needs). The user turns plugins on in PPSSPP's settings.
  cfw     SEPLUGINS/pfmods/PFK.PRX, PFMODS.PRX, SDBG.PRX and one line of
          SEPLUGINS/PLUGINS.TXT: "UCUS98640, <dev>:/SEPLUGINS/pfmods/PFK.PRX, on|off".
          For a PSP that runs homebrew and kernel plugins. Other lines of PLUGINS.TXT are kept.

Turning the loader off writes "UCUS98640 = false" in plugin.ini or "off" in the PLUGINS.TXT line;
nothing is deleted. The PRX files come from a verified kit (pflib.kit.load_kit: PFMODS, SDBG,
no PFBASE) plus PFK.PRX from the kit's "extra_files" (role "pfk", same size and SHA256 check). A PFBASE.PRX
listed by an older kit is not installed: the plugin path does not use it.

    TARGETS
    read_state(root) -> dict
    plan(root, want) -> (actions, conflicts)   actions in pflib.memstick's format
        want = {"target": "ppsspp"|"cfw", "enabled": bool, "kit": "<kit.json>", "device": "ms0"|"ef0"}
"""
import hashlib
import json
from pathlib import Path

GAME = "UCUS98640"
PPSSPP_DIR = "PSP/PLUGINS/pfmods"
CFW_DIR = "SEPLUGINS/pfmods"
CFW_LIST = "SEPLUGINS/PLUGINS.TXT"
TARGETS = ("ppsspp", "cfw")
DEVICES = ("ms0", "ef0")
FILES = {"ppsspp": (("pfmods", "PFMODS.PRX"), ("sdbg", "SDBG.PRX")),
         "cfw": (("pfk", "PFK.PRX"), ("pfmods", "PFMODS.PRX"), ("sdbg", "SDBG.PRX"))}
LIST_MAX = 64 * 1024


class LoaderError(Exception):
    pass


def plugin_ini(enabled):
    """plugin.ini of the PPSSPP plugin (CRLF, as PPSSPP's own samples)."""
    return ("[options]\r\nversion = 1\r\ntype = prx\r\nfilename = PFMODS.PRX\r\nname = PF Mods\r\nmemory = 64\r\n"
            "[games]\r\n%s = %s\r\n" % (GAME, "true" if enabled else "false")).encode("ascii")


def is_our_ini(data):
    return data in (plugin_ini(True), plugin_ini(False))


def cfw_path(device):
    return "%s:/%s/PFK.PRX" % (device, CFW_DIR)


def _is_our_line(line):
    parts = [p.strip() for p in line.split(",")]
    return len(parts) == 3 and parts[1].lower().split(":", 1)[-1] == "/" + CFW_DIR.lower() + "/pfk.prx"


def list_with_line(old, device, enabled):
    """PLUGINS.TXT bytes with our line set (replaced in place or appended). Returns (bytes, changed_line)."""
    text = old.decode("latin-1") if old else ""
    eol = "\r\n" if "\r\n" in text or not text else "\n"
    lines = text.split(eol)
    if lines and lines[-1] == "":
        lines.pop()
    ours = "%s, %s, %s" % (GAME, cfw_path(device), "on" if enabled else "off")
    for i, ln in enumerate(lines):
        if _is_our_line(ln):
            lines[i] = ours
            break
    else:
        lines.append(ours)
    return (eol.join(lines) + eol).encode("latin-1"), ours


def load_files(kit_json, target):
    """{name on the stick: bytes} for the target, from a verified kit."""
    from .kit import load_kit, KitError
    try:
        kit = load_kit(kit_json)
    except KitError as e:
        raise LoaderError(str(e))
    blobs = dict(kit.blobs)
    if target == "cfw":
        meta = json.loads(Path(kit_json).read_text(encoding="utf-8"))
        extra = {f.get("role"): f for f in meta.get("extra_files", [])}
        f = extra.get("pfk")
        if not f:
            raise LoaderError("the kit has no PFK.PRX (extra_files role 'pfk'): the CFW loader needs it")
        base = Path(kit_json).parent.resolve()
        p = (base / f["path"]).resolve()
        if base not in p.parents or not p.is_file():
            raise LoaderError("kit file missing or outside the kit: %s" % f["path"])
        data = p.read_bytes()
        if len(data) != f.get("bytes") or hashlib.sha256(data).hexdigest() != f.get("sha256"):
            raise LoaderError("kit file %s does not match kit.json (size or SHA256)" % f["path"])
        blobs["pfk"] = data
    missing = [name for role, name in FILES[target] if role not in blobs]
    if missing:
        raise LoaderError("the kit has no %s: the %s loader needs it" % (", ".join(missing), target))
    return {name: blobs[role] for role, name in FILES[target]}


def read_state(root):
    from .memstick import _read
    r = Path(root)
    ini = _read(r / PPSSPP_DIR / "plugin.ini")
    lst = _read(r / CFW_LIST)
    line = None
    if lst is not None:
        line = next((ln.strip() for ln in lst.decode("latin-1").splitlines() if _is_our_line(ln)), None)
    return {"ppsspp": {"installed": (r / PPSSPP_DIR / "PFMODS.PRX").is_file(),
                       "plugin_ini": "missing" if ini is None else (
                           "on" if ini == plugin_ini(True) else "off" if ini == plugin_ini(False) else "foreign")},
            "cfw": {"installed": (r / CFW_DIR / "PFK.PRX").is_file(), "line": line,
                    "enabled": bool(line and line.lower().endswith(", on"))}}


def plan(root, want):
    """(actions, conflicts) for pflib.memstick.apply. Nothing is written here."""
    from .memstick import _read
    r = Path(root)
    target = want.get("target")
    if target not in TARGETS:
        raise LoaderError("loader target must be one of %s" % ", ".join(TARGETS))
    device = want.get("device") or "ms0"
    if device not in DEVICES:
        raise LoaderError("device must be one of %s" % ", ".join(DEVICES))
    enabled = bool(want.get("enabled"))
    actions, conflicts = [], []
    folder = r / (PPSSPP_DIR if target == "ppsspp" else CFW_DIR)
    if enabled:
        if not want.get("kit"):
            raise LoaderError("a kit.json is needed to install the loader")
        for name, data in load_files(want["kit"], target).items():
            path = folder / name
            old = _read(path)
            if old == data:
                continue
            if old is not None:
                conflicts.append({"path": str(path), "why": "a different %s is already there" % name})
            actions.append({"kind": "file", "path": path, "data": data, "plain": True, "keep_old": old is not None})
    elif not folder.is_dir():
        return actions, conflicts         # nothing installed, nothing to turn off
    if target == "ppsspp":
        path = folder / "plugin.ini"
        old = _read(path)
        data = plugin_ini(enabled)
        if old != data:
            if old is not None and not is_our_ini(old):
                conflicts.append({"path": str(path), "why": "plugin.ini was not written by this tool"})
            actions.append({"kind": "file", "path": path, "data": data, "valid_old": old is not None and is_our_ini(old)})
    else:
        path = r / CFW_LIST
        old = _read(path)
        if old is not None and len(old) > LIST_MAX:
            raise LoaderError("PLUGINS.TXT is larger than %d bytes" % LIST_MAX)
        data, _line = list_with_line(old, device, enabled)
        if old != data:
            actions.append({"kind": "file", "path": path, "data": data, "valid_old": old is not None})
    return actions, conflicts
