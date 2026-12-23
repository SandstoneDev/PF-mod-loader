"""pflib.reachability — "will my edit actually reach the game?"

Classifies a project asset by how Pursuit Force loads it at runtime, so the editor
can warn before you waste time editing a file the game never reads. Prevents the
whole class of "edited but unchanged in-game" bugs (the canonical one: the frontend
menu draws from a combined atlas `frontendcombi_textures.pspp3d`, so editing the
loose `Data/Frontend/.../GameSelect_Maingame.pspptx` does nothing).

Grounded in RE workflow wpn0bscrw (IDA): the engine resolves ALL.PAK files by name
(PakFile_ReadDir 0x17400C / Pak_HashFilename 0x173A00 / LoadFileFromPak 0x488B8 —
byte offset irrelevant, so our repack is fine), via FOUR reference mechanisms:
  1. full literal path string in the EBOOT             -> LOADED
  2. runtime-built path (printf/strcat from a registry) -> LOADED_VIA_PATTERN
  3. inside a mounted .stf level bundle                 -> IN_LOADED_STF (repacked on build)
  4. by index out of a combined atlas (frontend combi)  -> the loose source is SHADOWED
Anything no loader requests -> UNREFERENCED (editing has no effect).

Public:
  eboot_literals(eboot_bytes) -> (paths:set, basenames:set)
  classify(rel, eboot_paths, *, in_stf=None, literals_known=True) -> Verdict(dict)
  Analyzer(eboot_path=None)  — convenience: locates/loads the literal set once.

Without the EBOOT literal set (no pf_eboot_paths.txt in the user data dir) mechanisms 1
and 5 cannot be checked; files that only they would place get UNKNOWN, not UNREFERENCED,
and the frontend shadow verdict drops to LOW confidence (some loose frontend files are
opened by name). The game's file index (PAK/STF) is no substitute: it names every file,
loaded or not.
"""
import os
import re

ASSET_EXT = ("pspptx", "pspppprt", "chpsp", "psppve", "pspp3d", "pob", "inp", "vag",
             "fnt", "dat", "stf", "at3", "pak", "pspl3d", "vib", "pmf", "pspptb",
             "eva", "vbf", "pspchunk", "vdb", "pph", "anp", "msp", "ppglo", "psppvs")

# The 31 mission/level names (EBOOT off_1DB018) used in runtime path construction.
MISSION_NAMES = (
    [f"freeway{i:02d}" for i in range(1, 7)] + [f"city{i:02d}" for i in range(1, 8)] +
    [f"desert{i:02d}" for i in range(1, 6)] + [f"coastal{i:02d}" for i in range(1, 7)] +
    [f"snow{i:02d}" for i in range(1, 7)] + ["elite01"])
_LV = "(?:%s)" % "|".join(MISSION_NAMES)

FRONTEND_COMBI = "Data/FrontEnd/frontendcombi_textures.pspp3d"
SHARED_BUNDLE = "Data/Vehicles/shared.pspptb"

# Frontend art is served from the combi atlas by index; loose source files under
# data/frontend are shadowed UNLESS a loader requests them by name (literal/pattern).
_FRONTEND_SHADOW_EXT = ("pspptx", "pspp3d", "pspl3d", "pspppprt")
# Dirs whose files are loaded by a runtime-built NAME (no literal dir ref): name/DB
# (text) and sound banks. Editing in place works as long as the basename is kept.
_NAME_BUILT_DIRS = ("data/text/", "data/sounds/")

# Runtime-constructed path patterns (printf/strcat builders).
_PATTERNS = [
    ("gallery",    re.compile(r"^data/frontend/gallery/picture_\d+\.pspptx$")),
    ("waterframe", re.compile(r"^data/effects/waterframe_\d{2}\.pspptx$")),
    ("waterframe", re.compile(r"^data/missions/[^/]+/waterframe_\d{2}\.pspptx$")),
    ("mission",    re.compile(r"^data/missions/" + _LV + r"/")),
    ("missionspp", re.compile(r"^data/missionspp/" + _LV + r"/")),
]


def _norm(p):
    return (p or "").replace("\\", "/").lower().lstrip("/")


def eboot_literals(eboot_bytes):
    """Extract the set of literal asset paths (and bare basenames) the EBOOT references.
    Whole-token match only (never substring) to avoid false positives like 'text' inside
    'arrowtexture.pspptx'. Returns (full_paths:set, basenames:set), both normalized."""
    rx = re.compile(r"[A-Za-z0-9_./\\\-]+\.(?:%s)\b" % "|".join(ASSET_EXT), re.I)
    paths, bases = set(), set()
    for run in re.findall(rb"[\x20-\x7e]{4,}", eboot_bytes):
        for tok in rx.findall(run.decode("latin1")):
            n = _norm(tok)
            bases.add(n.rsplit("/", 1)[-1])
            if "/" in n:
                paths.add(n)
    return paths, bases


def _to_game_path(rel):
    """Map an editor file rel to (game_relative_path, containing_stf_or_None).
    Editor rels look like 'PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/...' or, for a mounted
    level bundle, '.../<Bundle>.stf__unpacked/data\\missions\\<L>\\X'."""
    n = rel.replace("\\", "/")
    low = n.lower()
    stf = None
    # inside a mounted .stf? take everything before that mount as the bundle id
    i = low.find(".stf__unpacked/")
    if i != -1:
        stf = n[:i + 4]                      # '<...>/Mission.stf'
        inner = n[i + len(".stf__unpacked/"):]
        return _norm(inner), _norm(stf)
    # inside the ALL.PAK mount
    j = low.find("all.pak__unpacked/")
    if j != -1:
        return _norm(n[j + len("all.pak__unpacked/"):]), None
    return _norm(n), None


def classify(rel, eboot_paths, eboot_bases=None, in_stf=None, literals_known=True):
    """Verdict for one file. `eboot_paths`/`eboot_bases` from eboot_literals();
    literals_known=False when there is no literal set (verdict UNKNOWN where it decides).
    Returns {status, evidence, confidence, redirect, game_path}."""
    eboot_bases = eboot_bases or set()
    gp, stf = _to_game_path(rel)
    if in_stf is None:
        in_stf = stf

    def V(status, evidence, confidence="HIGH", redirect=None):
        return {"status": status, "evidence": evidence, "confidence": confidence,
                "redirect": redirect, "game_path": gp}

    base = gp.rsplit("/", 1)[-1]
    ext = base.rsplit(".", 1)[-1] if "." in base else ""

    # inside a mounted level bundle -> loaded, repacked into the .stf on Build
    if in_stf:
        return V("IN_LOADED_STF", "inside mounted level bundle %s; repacked into it on Build"
                 % os.path.basename(in_stf), redirect=in_stf)

    # dead / build-time-only
    if ext in ("ps2p3d", "ps2l3d") or base.startswith("demo_frontendcombi"):
        return V("UNREFERENCED", "demo/PS2 dead asset — not loaded at runtime")
    if gp in ("data/commonstaticdatalist.dat", "data/commonmissionstuff.dat"):
        return V("UNREFERENCED", "build-time preload manifest — never opened at runtime")

    # 1. full literal path in EBOOT
    if gp in eboot_paths:
        return V("LOADED", "exact path is referenced in the EBOOT")

    # 2. runtime-constructed path patterns
    for name, rx in _PATTERNS:
        if rx.match(gp):
            return V("LOADED_VIA_PATTERN", "runtime-built path (%s template)" % name)

    # 3. frontend combi-atlas shadow (the GameSelect class of bug)
    if gp.startswith("data/frontend/") and ext in _FRONTEND_SHADOW_EXT:
        if not literals_known:
            # without the literal set the loose files the game opens by name (and the
            # combined atlases themselves) cannot be told apart from atlas sources
            if base.startswith("frontendcombi_"):
                return V("UNKNOWN", "combined frontend atlas; no EBOOT path list to confirm "
                         "which one this game build opens", confidence="LOW")
            return V("SHADOWED_BY", "frontend usually draws this from the combined atlas by index; "
                     "without the EBOOT path list the files the game opens "
                     "by name are flagged too", confidence="LOW", redirect=FRONTEND_COMBI)
        return V("SHADOWED_BY", "frontend draws this from the combined atlas by index; "
                 "the loose file is a build-time source the game never opens",
                 redirect=FRONTEND_COMBI)

    # 4. name/DB-built dirs (text, sound banks) — loaded by built name, keep basename
    if any(gp.startswith(d) for d in _NAME_BUILT_DIRS):
        conf = "HIGH" if base in eboot_bases else "MEDIUM"
        return V("LOADED_VIA_PATTERN", "loaded by runtime-built name (%s); keep the filename"
                 % gp.split("/")[1], confidence=conf)

    # 5. basename-only EBOOT ref (weak)
    if base in eboot_bases:
        return V("LOADED_VIA_PATTERN", "basename referenced in EBOOT; path built at runtime",
                 confidence="MEDIUM")

    if not literals_known:
        return V("UNKNOWN", "no EBOOT path list (pf_eboot_paths.txt in the user data dir): "
                 "cannot tell whether the game names this file", confidence="LOW")
    return V("UNREFERENCED", "no literal, pattern, .stf or name reference found — "
             "editing this may have no effect in-game", confidence="MEDIUM")


# --- convenience: locate the literal set ------------------------------------------
def _generated_list():
    """pf_eboot_paths.txt in the user data directory (pflib.userdata), or None."""
    from . import userdata
    return userdata.ensure(userdata.PATHS_FILE)


class Analyzer:
    """Loads the EBOOT literal set once, then classifies files: the list in the user data
    directory (pf_eboot_paths.txt), else no literal set (verdicts that need it are UNKNOWN)."""

    def __init__(self, eboot_path=None):
        self.source = None
        data = None
        if data is not None:
            self.paths, self.bases = eboot_literals(data)
        elif _generated_list():
            listed = _generated_list()
            self.paths = set()
            with open(listed, encoding="utf-8") as f:
                for ln in f:
                    ln = ln.strip()
                    if ln:
                        self.paths.add(ln)
            self.bases = {p.rsplit("/", 1)[-1] for p in self.paths}
            self.source = listed
        else:
            self.paths, self.bases = set(), set()
            self.source = None

    @property
    def has_literals(self):
        """True when a literal set was loaded."""
        return self.source is not None

    def classify(self, rel, in_stf=None):
        return classify(rel, self.paths, self.bases, in_stf=in_stf, literals_known=self.has_literals)
