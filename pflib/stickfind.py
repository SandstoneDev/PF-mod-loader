"""
pflib.stickfind - find where mods can be installed, without asking the user: PPSSPP memstick folders and
PSP memory sticks. Read-only: nothing here writes.

PPSSPP (Windows) keeps its memstick next to the executable ("<exe dir>/memstick", portable) unless the
file "installed.txt" sits next to the executable: then the memstick is the folder named on its first line,
or "Documents/PPSSPP" when that line is empty. The executable is looked for among the running processes
and in "Program Files" folders; "Documents/PPSSPP" is always checked. A folder counts when it holds
PSP/SYSTEM/ppsspp.ini (PPSSPP has run with it) or at least a PSP folder.

A PSP memory stick is a removable drive with a PSP folder in its root.

    find_places() -> [{"kind": "ppsspp"|"psp", "root", "label", "evidence"}]
"""
import os
from pathlib import Path


def _documents():
    """The user's Documents folder (the real one on Windows, also when it is redirected)."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:   # CSIDL_PERSONAL
                return Path(buf.value)
        except Exception:
            pass
    return Path.home() / "Documents"


def _is_ppsspp_exe(name):
    n = name.lower()
    return n.startswith("ppsspp") and n.endswith(".exe")


def running_ppsspp_dirs():
    try:
        import psutil
    except ImportError:
        return []
    out = []
    for p in psutil.process_iter(["name"]):
        try:
            if p.info["name"] and _is_ppsspp_exe(p.info["name"]):
                out.append(Path(p.exe()).parent)
        except Exception:
            continue
    return out


def installed_ppsspp_dirs(roots=None):
    """Folders named like PPSSPP under Program Files (all fixed drives) that hold a PPSSPP executable."""
    if roots is None:
        roots = []
        if os.name == "nt":
            for env in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
                if os.environ.get(env):
                    roots.append(Path(os.environ[env]))
            for d in _drives(removable=False):
                roots += [d / "Program Files", d / "Program Files (x86)"]
    out = []
    for r in dict.fromkeys(Path(x) for x in roots):
        try:      # only folders named like PPSSPP: a full scan of Program Files is slow on a busy disk
            subs = [s for s in r.iterdir() if "ppsspp" in s.name.lower() and s.is_dir()]
        except OSError:
            continue
        for s in subs:
            try:
                if any(_is_ppsspp_exe(f.name) for f in s.iterdir() if f.is_file()):
                    out.append(s)
            except OSError:
                continue
    return out


def memstick_of(exe_dir, documents=None):
    """PPSSPP's memstick folder for an executable folder (installed.txt rule)."""
    exe_dir = Path(exe_dir)
    marker = exe_dir / "installed.txt"
    if marker.is_file():
        try:
            first = marker.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        except OSError:
            first = []
        line = first[0].strip() if first else ""
        return Path(line) if line else Path(documents or _documents()) / "PPSSPP"
    return exe_dir / "memstick"


def _drives(removable):
    try:
        import psutil
        parts = psutil.disk_partitions(all=False)
    except Exception:
        return []
    out = []
    for p in parts:
        rem = "removable" in (p.opts or "").lower()
        if rem == removable and p.mountpoint:
            out.append(Path(p.mountpoint))
    return out


def psp_cards(drives=None):
    """Removable drives with a PSP folder in the root."""
    out = []
    for d in (_drives(removable=True) if drives is None else drives):
        try:
            if (Path(d) / "PSP").is_dir():
                out.append(Path(d))
        except OSError:
            continue
    return out


def _ppsspp_evidence(root):
    if (root / "PSP" / "SYSTEM" / "ppsspp.ini").is_file():
        return "PSP/SYSTEM/ppsspp.ini"
    if (root / "PSP").is_dir():
        return "PSP folder"
    return None


def find_places(exe_dirs=None, documents=None, drives=None, running_dirs=None):
    """Every place found, no duplicates, in this order: the user's own PPSSPP (installed copies, the
    installed.txt rule, Documents/PPSSPP), then PSP memory sticks, then emulators that are only found
    running (a portable or test copy somewhere else: source "running", never the default choice).
    Each place: {"kind": "ppsspp"|"psp", "source": "installed"|"documents"|"card"|"running", "root",
    "label", "evidence"}."""
    docs = Path(documents) if documents else _documents()
    if exe_dirs is None:
        exe_dirs = installed_ppsspp_dirs()
    if running_dirs is None:
        running_dirs = running_ppsspp_dirs()
    out, seen = [], set()

    def add(root, kind, source, label, evidence):
        try:
            key = os.path.normcase(str(Path(root).resolve()))
        except OSError:
            return
        if key in seen:
            return
        seen.add(key)
        out.append({"kind": kind, "source": source, "root": str(root), "label": label, "evidence": evidence})

    for r, src in [(memstick_of(e, docs), "installed") for e in exe_dirs] + [(docs / "PPSSPP", "documents")]:
        ev = _ppsspp_evidence(Path(r))
        if ev:
            add(r, "ppsspp", src, "PPSSPP: %s" % r, ev)
    for d in psp_cards(drives):
        add(d, "psp", "card", "PSP memory stick: %s" % d, "PSP folder")
    for e in running_dirs:
        r = memstick_of(e, docs)
        ev = _ppsspp_evidence(Path(r))
        if ev:
            add(r, "ppsspp", "running", "PPSSPP running from %s: %s" % (e, r), ev)
    return out
