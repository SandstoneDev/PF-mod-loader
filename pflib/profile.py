"""
pflib.profile - which game (and which disc) a project holds.

Pursuit Force (PF1) and Pursuit Force: Extreme Justice (PFEJ) share the platform layer
(ISO/CSO, the PAK container, INP trees, pspptx textures, VIB/VDB audio) but differ in the
STF container layout, the PAK list, the data root ('Data\\' vs 'Data_PSP\\') and the whole
game-data layer. A GameProfile carries those differences; modules get it as a parameter
(there is no global "PFEJ mode").

  detect(image_path) -> (GameProfile, facts)     ISO/CSO, read-only, nothing unpacked
  detect_dir(working_dir) -> (GameProfile, facts) an extracted image (project working/)
  of(project) -> GameProfile                      project.json key, else detect_dir, else pf1-usa
  register(profile)                               add a game profile from another package (another game)

A profile with `adapter` set hands mount/build/copies to the container adapter registered under that
name (pflib.adapters); packages listed in pflib.adapters.KNOWN_MODULES are imported lazily and register
their profiles and adapters themselves.

Detection order: PARAM.SFO DISC_ID -> UMD_DATA.BIN id -> disc structure (USRDIR/FE.PAK or a MAIN.PAK
with the 'PAK ' v1 magic -> another registered game, USRDIR/MAIN.PAK -> PFEJ, USRDIR/ALL.PAK -> PF1)
-> 'PursuitForce2' build path in the PAK header (+0x0C).
The structural fallbacks give 'pf1-unknown' / 'pfej-unknown' with a warning in facts.
No game bytes live here, only disc ids and layout constants.
"""
import dataclasses
import json
import os
import shutil
import struct
import tempfile
from dataclasses import dataclass

SFO_PATH = "PSP_GAME/PARAM.SFO"
UMD_PATH = "UMD_DATA.BIN"
USRDIR = "PSP_GAME/USRDIR"
PAK_HEAD = 0x8C                 # PAK header bytes read for the build-path sniff
PFEJ_MARK = b"pursuitforce2"    # lower-cased; header +0x0C holds the PAK tool's build path


@dataclass(frozen=True)
class GameProfile:
    key: str                 # 'pf1-usa' | 'pf1-eu' | 'pfej-eu' | 'pfej-usa' | 'pfej-review' | 'pfej-demo' | '*-unknown'
    game: str                # 'pf1' | 'pfej'
    disc_ids: tuple          # SFO DISC_ID without the dash
    paks: tuple              # PAK paths inside the ISO (as recorded, '/' separators)
    data_roots: tuple        # logical data root(s), lower case: ('data',) | ('data_psp',)
    stf_layout: str          # 'tail276' | 'head272' (layout used for NEW STF)
    stf_wrappers: tuple      # ('gzip',) | ('gzip', 'raw')
    stf_scope_re: str        # regex over a lower-case '/' path naming a mission STF
    inp_flavor: str          # 'pf1' | 'pfej'  (writer for NEW INP files)
    text_codec: str          # 'textdat' | 'datpsp'
    text_langs: tuple
    audio_langs: tuple
    movie_root: str          # PF1: ISO folder; PFEJ: logical path inside the PAK
    pmf_track_langs: tuple
    mission_codec: str       # 'msp' | 'msdpsp'
    capabilities: frozenset
    eboot_literals: str      # 'generated:pf_eboot_paths.txt' (pflib.userdata) | 'elf:PSP_GAME/SYSDIR/BOOT.BIN'
    notes: tuple = ()
    title: str = ""
    adapter: str = ""        # '' = built-in PF1/PFEJ containers; else a pflib.adapters name

    def has(self, cap):
        return cap in self.capabilities

    @property
    def pak_mounts(self):
        """Lower-case mount prefixes of the unpacked PAKs: ('all.pak__unpacked/', ...)."""
        return tuple(os.path.basename(p).lower() + "__unpacked/" for p in self.paks)

    @property
    def data_pak(self):
        """File name (as in the ISO) of the game-data PAK, the first of `paks`: ALL.PAK / MAIN.PAK.
        Copies of game files live there and in the STF; PF1 MusicPSP.pak is not a data PAK."""
        return self.paks[0].split("/")[-1]

    @property
    def data_pak_mount(self):
        """Lower-case mount prefix of the data PAK: 'all.pak__unpacked/' / 'main.pak__unpacked/'."""
        return self.pak_mounts[0]

    def to_dict(self):
        d = dataclasses.asdict(self)
        d["capabilities"] = sorted(self.capabilities)
        d["pak_mounts"] = list(self.pak_mounts)
        for k, v in d.items():
            if isinstance(v, tuple):
                d[k] = list(v)
        return d


# Capabilities. The PF1 hubs keep their own names ('missions.edit' is the MSP mission editor,
# 'dialogue'/'uitext' the Latin-1 .dat editors) so the web UI can hide them per game.
PF1_CAPS = frozenset({
    "text", "uitext", "dialogue", "textures", "audio", "movies", "surfaces",
    "missions.view", "missions.positions", "missions.edit", "models.view",
    "characters", "vehicles", "weapons", "tweaks"})
PF1_USA_EXTRA = frozenset({"trainer", "patcher", "pfmod"})
PFEJ_CAPS = frozenset({"text", "textures", "audio", "movies", "surfaces", "missions.view"})

PF1_SCOPE_RE = r"missionspp/(?P<lvl>[^/]+)/(?P<mode>\w+)\.stf$"
PFEJ_SCOPE_RE = r"missions/(?P<lvl>[^/]+)/(?P<mode>mission)\.stf$"

PFEJ_EU_LANGS = ("EN", "FR", "IT", "GE", "SP", "PO", "DU", "DA", "SW", "FI", "NO")
PFEJ_EU_AUDIO = ("EN", "FR", "IT", "GE", "SP")
PFEJ_US_LANGS = ("AM", "EN", "FR", "SP")
PFEJ_US_AUDIO = ("EN", "FR", "SP")

_PF1 = dict(
    game="pf1",
    paks=("PSP_GAME/USRDIR/ALL.PAK", "PSP_GAME/USRDIR/MusicPSP.pak"),
    data_roots=("data",), stf_layout="tail276", stf_wrappers=("gzip",), stf_scope_re=PF1_SCOPE_RE,
    inp_flavor="pf1", text_codec="textdat", text_langs=("EN", "FR", "GE", "IT", "SP"), audio_langs=(),
    movie_root="PSP_GAME/USRDIR/MOVIES", pmf_track_langs=(), mission_codec="msp",
    eboot_literals="generated:pf_eboot_paths.txt")

_PFEJ = dict(
    game="pfej",
    paks=("PSP_GAME/USRDIR/MAIN.PAK",),
    data_roots=("data_psp",), stf_layout="head272", stf_wrappers=("gzip", "raw"), stf_scope_re=PFEJ_SCOPE_RE,
    inp_flavor="pfej", text_codec="datpsp", mission_codec="msdpsp", movie_root="data_psp/movies",
    capabilities=PFEJ_CAPS, eboot_literals="elf:PSP_GAME/SYSDIR/BOOT.BIN")


def _mk(key, base, **kw):
    d = dict(base)
    d.update(kw)
    return GameProfile(key=key, **d)


PROFILES = {p.key: p for p in (
    _mk("pf1-usa", _PF1, disc_ids=("UCUS98640",), capabilities=PF1_CAPS | PF1_USA_EXTRA,
        title="Pursuit Force (USA)"),
    _mk("pf1-eu", _PF1, disc_ids=("UCES00019",), capabilities=PF1_CAPS, title="Pursuit Force (Europe)"),
    _mk("pf1-unknown", _PF1, disc_ids=(), capabilities=PF1_CAPS, title="Pursuit Force (unknown disc)",
        notes=("disc id not recognised; PF1 assumed from the disc structure",)),
    _mk("pfej-eu", _PFEJ, disc_ids=("UCES00694",), text_langs=PFEJ_EU_LANGS, audio_langs=PFEJ_EU_AUDIO,
        pmf_track_langs=PFEJ_EU_AUDIO, title="Pursuit Force: Extreme Justice (Europe)"),
    _mk("pfej-usa", _PFEJ, disc_ids=("UCUS98703",), text_langs=PFEJ_US_LANGS, audio_langs=PFEJ_US_AUDIO,
        pmf_track_langs=PFEJ_US_AUDIO, title="Pursuit Force: Extreme Justice (USA)",
        notes=("PMF track order for USA is a hypothesis",)),
    _mk("pfej-review", _PFEJ, disc_ids=("UCET00965",), text_langs=PFEJ_EU_LANGS + ("AM", "JP", "KO"),
        audio_langs=PFEJ_EU_AUDIO, pmf_track_langs=PFEJ_EU_AUDIO,
        title="Pursuit Force: Extreme Justice (review build)",
        notes=("review build: EBOOT is older than the MSDPSP mission data; check mission edits on EU/demo",
               "the EBOOT carries disc id UCES00694")),
    _mk("pfej-demo", _PFEJ, disc_ids=("UCUS98718",), text_langs=PFEJ_US_LANGS, audio_langs=PFEJ_US_AUDIO,
        pmf_track_langs=PFEJ_US_AUDIO, title="Pursuit Force: Extreme Justice (USA demo)",
        notes=("the EBOOT carries disc id UCUS98703",)),
    _mk("pfej-unknown", _PFEJ, disc_ids=(), text_langs=PFEJ_EU_LANGS, audio_langs=PFEJ_EU_AUDIO,
        pmf_track_langs=PFEJ_EU_AUDIO, title="Pursuit Force: Extreme Justice (unknown disc)",
        notes=("disc id not recognised; PFEJ assumed from the disc structure",)),
)}

DEFAULT = PROFILES["pf1-usa"]
_BY_DISC = {d: p for p in PROFILES.values() for d in p.disc_ids}


def _load_known():
    from . import adapters as _adapters
    _adapters.load_known()


def register(profile):
    """Add (or replace) a GameProfile: known by key, by its disc ids and, for of(), by its game."""
    if not isinstance(profile, GameProfile):
        raise TypeError("register() takes a GameProfile")
    PROFILES[profile.key] = profile
    for d in profile.disc_ids:
        _BY_DISC[d] = profile
    return profile


def get(key):
    """Profile by key; KeyError for an unknown key."""
    if key not in PROFILES:
        _load_known()
    return PROFILES[key]


def by_disc_id(disc_id):
    """Profile for a DISC_ID ('UCES00694' or 'UCES-00694'), or None."""
    if not disc_id:
        return None
    did = str(disc_id).replace("-", "").strip().upper()
    if did not in _BY_DISC:
        _load_known()
    return _BY_DISC.get(did)


def by_game(game):
    """First registered profile of a game ('pf1' -> pf1-usa; a registered game -> its first profile)."""
    _load_known()
    for p in PROFILES.values():
        if p.game == game and not p.key.endswith("-unknown"):
            return p
    return None


def all_pak_mounts():
    """Every PAK mount prefix of every profile (lower case), for profile-less callers."""
    out = []
    for p in PROFILES.values():
        for m in p.pak_mounts:
            if m not in out:
                out.append(m)
    return tuple(out)


def all_data_pak_mounts():
    """Mount prefix of every profile's data PAK (lower case), for profile-less callers."""
    return tuple(dict.fromkeys(p.data_pak_mount for p in PROFILES.values()))


def all_data_roots():
    out = []
    for p in PROFILES.values():
        for r in p.data_roots:
            if r not in out:
                out.append(r)
    return tuple(out)


# --- detection -----------------------------------------------------------------------------

def _umd_id(raw):
    """'UCUS-98718|...' -> 'UCUS98718' (or None)."""
    try:
        s = raw[:64].split(b"|", 1)[0].decode("ascii").strip("\0 ")
    except UnicodeDecodeError:
        return None
    s = s.replace("-", "").upper()
    return s if len(s) == 9 and s[:4].isalpha() and s[4:].isdigit() else None


def _decide(facts, sfo_raw, umd_raw, usrdir_names, read_pak_head):
    """Shared decision for ISO and directory sources.
    usrdir_names: {UPPER NAME: name as recorded}; read_pak_head(name) -> first bytes of that PAK."""
    from . import isoread as _isoread
    warnings = facts.setdefault("warnings", [])
    if sfo_raw is not None:
        try:
            sfo = _isoread.parse_sfo(sfo_raw)
            facts["disc_id"] = sfo.get("DISC_ID")
            facts["title"] = sfo.get("TITLE")
        except (ValueError, struct.error):
            warnings.append("PARAM.SFO unreadable")
    p = by_disc_id(facts.get("disc_id"))
    if p is not None:
        facts["source"] = "sfo"
        return p
    if umd_raw is not None:
        uid = _umd_id(umd_raw)
        if uid:
            facts.setdefault("disc_id", uid)
            p = by_disc_id(uid)
            if p is not None:
                facts["source"] = "umd_data"
                return p
    if facts.get("disc_id"):
        warnings.append("unknown disc id %s" % facts["disc_id"])
    game = None
    _load_known()
    if game is None and "MAIN.PAK" in usrdir_names:
        game, facts["source"] = "pfej", "structure:MAIN.PAK"
    elif game is None and "ALL.PAK" in usrdir_names:
        game, facts["source"] = "pf1", "structure:ALL.PAK"
    for up, name in ([] if game not in (None, "pf1") else sorted(usrdir_names.items())):
        if not up.endswith(".PAK"):
            continue
        try:
            head = read_pak_head(name)
        except Exception:
            continue
        if head[:4] == b"\x02PAK" and PFEJ_MARK in head[0x0C:PAK_HEAD].lower():
            game, facts["source"] = "pfej", "pak-header:" + up
            break
    if game is None:
        facts["source"] = "default"
        warnings.append("no PARAM.SFO id and no known PAK; PF1 assumed")
        game = "pf1"
    p = PROFILES[game + "-unknown"]
    warnings.extend(p.notes)
    return p


def detect_iso(iso_path):
    """(GameProfile, facts) of a plain ISO; reads PARAM.SFO / UMD_DATA.BIN and 0x8C bytes of a PAK."""
    import pycdlib
    from . import isoread as _isoread
    facts = {"path": os.fspath(iso_path), "warnings": []}
    with open(iso_path, "rb") as fp:
        iso = pycdlib.PyCdlib()
        iso.open_fp(fp)
        try:
            def children(d):
                try:
                    return _isoread._children(iso, d)
                except Exception:
                    return {}
            game = children("/PSP_GAME")
            root = children("/")
            usr = children("/" + USRDIR)
            sfo_raw = _isoread._read(iso, "/PSP_GAME/" + game["PARAM.SFO"]) if "PARAM.SFO" in game else None
            umd_raw = _isoread._read(iso, "/" + root["UMD_DATA.BIN"]) if "UMD_DATA.BIN" in root else None

            def pak_head(name):
                with iso.open_file_from_iso(iso_path="/" + USRDIR + "/" + name) as f:
                    return f.read(PAK_HEAD)
            facts["usrdir"] = sorted(n.split(";")[0] for n in usr.values())
            prof = _decide(facts, sfo_raw, umd_raw, usr, pak_head)
        finally:
            iso.close()
    return prof, facts


def detect(image_path):
    """(GameProfile, facts) for an ISO or CSO image. A CSO is inflated to a temporary ISO first."""
    from . import cso as _cso
    path = os.fspath(image_path)
    if _cso.is_cso(path):
        tmp = tempfile.mkdtemp(prefix="pfprofile_")
        try:
            iso = os.path.join(tmp, "image.iso")
            _cso.cso_to_iso(path, iso)
            prof, facts = detect_iso(iso)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        facts["path"] = path
        facts["kind"] = "cso"
        return prof, facts
    prof, facts = detect_iso(path)
    facts["kind"] = "iso"
    return prof, facts


def _dir_children(d):
    try:
        return {n.upper(): n for n in os.listdir(d) if os.path.isfile(os.path.join(d, n))}
    except OSError:
        return {}


def detect_dir(working_dir):
    """(GameProfile, facts) for an extracted image (a project's working/ or pristine/)."""
    w = os.fspath(working_dir)
    facts = {"path": w, "warnings": [], "kind": "dir"}
    game = _dir_children(os.path.join(w, "PSP_GAME"))
    root = _dir_children(w)
    usr_dir = os.path.join(w, *USRDIR.split("/"))
    usr = _dir_children(usr_dir)

    def read(d, name, n=1 << 16):
        with open(os.path.join(d, name), "rb") as f:
            return f.read(n)
    sfo_raw = read(os.path.join(w, "PSP_GAME"), game["PARAM.SFO"]) if "PARAM.SFO" in game else None
    umd_raw = read(w, root["UMD_DATA.BIN"], 64) if "UMD_DATA.BIN" in root else None
    facts["usrdir"] = sorted(usr.values())
    prof = _decide(facts, sfo_raw, umd_raw, usr, lambda name: read(usr_dir, name, PAK_HEAD))
    return prof, facts


def of(project):
    """Profile of a Project: its cached .profile, project.json 'profile', else detect_dir(working)
    when the disc id is known or the structure says PFEJ, else pf1-usa (old PF1 projects)."""
    cached = getattr(project, "_profile", None)
    if cached is not None:
        return cached
    prof = None
    try:
        meta = json.loads(project._meta.read_text())
        key = meta.get("profile")
        if key and key not in PROFILES:
            _load_known()
        if key in PROFILES:
            prof = PROFILES[key]
        elif not key and meta.get("game") and meta.get("game") != "pf1":
            prof = by_game(meta["game"])     # projects of a game adapter made before 'profile' existed
    except (OSError, ValueError, AttributeError):
        pass
    if prof is None:
        prof = for_legacy_dir(project.working)
    try:
        project._profile = prof
    except AttributeError:
        pass
    return prof


def for_legacy_dir(working_dir):
    """Profile of a project without a 'profile' key: a known PARAM.SFO id, a PFEJ disc
    structure, else pf1-usa (every project made before profiles existed is PF1)."""
    try:
        prof, facts = detect_dir(working_dir)
    except Exception:
        return DEFAULT
    if facts.get("source") in ("sfo", "umd_data") or prof.game != "pf1":
        return prof
    return DEFAULT


__all__ = ["GameProfile", "PROFILES", "DEFAULT", "get", "by_disc_id", "by_game", "register", "detect", "detect_iso",
           "detect_dir", "of", "for_legacy_dir", "all_pak_mounts", "all_data_pak_mounts", "all_data_roots"]
