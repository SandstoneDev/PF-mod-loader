"""pflib.kit - the mod runtime kit: our own binaries plus kit.json with their sizes and SHA256.

A kit holds only our code (PFMODS.PRX, SDBG.PRX, optional PFK.PRX ...). load_kit() checks every
file against kit.json and refuses any file whose hash is a known game file. The plugin install
(pflib.loader_install) takes its files from a verified kit.

kit.json: {"format": "pf-patch-kit 1", "build", "title", "disc_id", "files": [{"role", "path",
"bytes", "sha256"}], "extra_files": [...]}. Roles in "files": pfmods and sdbg are required
(PPSSPP plugin); a PSP also needs the "extra_files" role pfk (kernel loader for a PSP that runs
plugins). pfbase and bootstrap may be listed by older kits (other uses of the runtime); the plugin
install does not use them.
"""
from __future__ import annotations

import hashlib
import json
import os
import zipfile
from dataclasses import dataclass
from pathlib import Path

KIT_FORMAT = "pf-patch-kit 1"
DISC_ID = "UCUS98640"
# role -> name on the stick or disc (None: not a module)
KIT_ROLES = {"pfmods": "PFMODS.PRX", "sdbg": "SDBG.PRX", "pfbase": "PFBASE.PRX", "bootstrap": None}
PLUGIN_ROLES = frozenset({"pfmods", "sdbg"})        # what the plugin install needs
LOADER_MARK = b"PFLOADER build="     # string of the runtime that can start as a plugin (pf_loader)
# SHA256 of game files (USA UCUS98640) that must never be inside a kit: the disc image, the disc
# EBOOT.BIN, the executable and its known prepared form.
GAME_FILE_SHA256 = frozenset({
    "24ab5267303ab4e1264729236666d3837b3b69d91545df09e09f9f4cf68b76dd",
    "6a4d7949d9b0c03c13d60cfefa1a2eeb7676d5422ca9cdbf97fcca933ebd7f4a",
    "a21871faf40b3b47fa4c1d1c6c25fb1b6f10df2be9b6e18488d9facd9fb5890e",
    "852a7dc3eae1e686ecce7b51c0b87964cdfdc571d4b40f777a5a8e5de3e9e38f",
})


class KitError(Exception):
    """A refusal with a human-readable reason. Nothing is left behind on refusal."""


def sha(data):
    return hashlib.sha256(data).hexdigest()


@dataclass
class Kit:
    path: Path
    meta: dict
    blobs: dict          # role -> bytes

    @property
    def build(self):
        return self.meta["build"]

    @property
    def title(self):
        return self.meta.get("title") or f"mod runtime v{self.build}"

    def hashes(self):
        return {f["role"]: {"path": f["path"], "bytes": f["bytes"], "sha256": f["sha256"]}
                for f in self.meta["files"]}


def load_kit(kit_json, *, disc_id=DISC_ID, forbidden=GAME_FILE_SHA256, required=PLUGIN_ROLES):
    """Read kit.json and verify every file's size and SHA256. `required`: roles that must be
    listed; every listed role must be one of KIT_ROLES."""
    kit_json = Path(kit_json)
    if not kit_json.is_file():
        raise KitError(f"kit.json not found: {kit_json}")
    try:
        meta = json.loads(kit_json.read_text(encoding="utf-8"))
    except ValueError as e:
        raise KitError(f"kit.json is not valid JSON: {e}")
    if meta.get("format") != KIT_FORMAT:
        raise KitError(f"unsupported kit format {meta.get('format')!r}")
    if meta.get("disc_id") != disc_id:
        raise KitError(f"kit is for {meta.get('disc_id')!r}, not {disc_id}")
    roles = {f.get("role"): f for f in meta.get("files", [])}
    if not set(required) <= set(roles) or not set(roles) <= set(KIT_ROLES):
        raise KitError(f"kit must list the roles {sorted(required)} (allowed: {sorted(KIT_ROLES)})")
    blobs = {}
    for role, f in roles.items():
        p = (kit_json.parent / f["path"]).resolve()
        if kit_json.parent.resolve() not in p.parents:
            raise KitError(f"kit path escapes the kit directory: {f['path']}")
        if not p.is_file():
            raise KitError(f"kit file missing: {p}")
        data = p.read_bytes()
        if len(data) != f.get("bytes") or sha(data) != f.get("sha256"):
            raise KitError(f"kit file {f['path']} does not match kit.json (size or SHA256)")
        if sha(data) in forbidden:
            raise KitError(f"kit file {f['path']} is a game file")
        blobs[role] = data
    return Kit(kit_json, meta, blobs)


BUNDLED_KIT = Path(__file__).resolve().parent / "data" / "kit" / "kit.json"
# Extra places to look for a kit after the standard ones: callables -> path or None.
FALLBACKS = []


def default_kit(bundled=None):
    """kit.json used when none is given: $PF_PATCH_KIT (explicit override), else the kit that ships with
    the tool (pflib/data/kit/kit.json), else <user data dir>/kit/kit.json, else a registered fallback.
    None when there is none."""
    env = os.environ.get("PF_PATCH_KIT", "").strip()
    if env:
        return env
    from .userdata import data_dir
    for p in (Path(bundled) if bundled else BUNDLED_KIT, Path(data_dir()) / "kit" / "kit.json"):
        if p.is_file():
            return str(p)
    for fb in FALLBACKS:
        p = fb()
        if p:
            return p
    return None


NO_KIT = ("no mod runtime kit chosen: download the kit from the Releases page and choose its folder, "
          "its kit.json or the .zip")
KIT_ZIP_MAX = 64 << 20          # a kit is a few MB; refuse anything far larger


def resolve(path):
    """kit.json for what the user picked: a kit.json file, a folder that holds kit.json (directly or in
    its only subfolder, as an unpacked release archive often is), or the downloaded .zip itself. A .zip is
    unpacked once into <user data dir>/kits/<sha256 prefix>/ (plain file names only, size limited) and
    checked with load_kit. Returns the path of kit.json; raises KitError with a reason otherwise."""
    p = Path(str(path).strip().strip('"'))
    if not str(p) or not p.exists():
        raise KitError(f"not found: {p}")
    if p.is_file() and p.suffix.lower() == ".zip":
        return str(_unpack_zip(p))
    if p.is_file():
        if p.name.lower() != "kit.json":
            raise KitError("choose the kit folder, its kit.json or the downloaded .zip")
        return str(p)
    if (p / "kit.json").is_file():
        return str(p / "kit.json")
    subs = [d for d in p.iterdir() if d.is_dir() and (d / "kit.json").is_file()]
    if len(subs) == 1:
        return str(subs[0] / "kit.json")
    raise KitError(f"no kit.json in {p}")


def _unpack_zip(zpath):
    from .userdata import data_dir
    data = zpath.read_bytes()
    if len(data) > KIT_ZIP_MAX:
        raise KitError("the .zip is too large for a mod runtime kit")
    dest = Path(data_dir()) / "kits" / sha(data)[:16]
    if (dest / "kit.json").is_file():
        load_kit(dest / "kit.json")
        return dest / "kit.json"
    try:
        zf = zipfile.ZipFile(zpath)
    except zipfile.BadZipFile:
        raise KitError("not a valid .zip")
    files = [i for i in zf.infolist() if not i.is_dir()]
    names = [i.filename.replace("\\", "/").rsplit("/", 1)[-1] for i in files]
    if sum(i.file_size for i in files) > KIT_ZIP_MAX or len(files) > 64:
        raise KitError("the .zip holds too much for a mod runtime kit")
    if "kit.json" not in names:
        raise KitError("the .zip has no kit.json")
    tmp = dest.with_name(dest.name + ".tmp")
    if tmp.exists():
        import shutil
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    for info, name in zip(files, names):
        if not name or name.startswith(".") or name != Path(name).name:
            continue
        sub = info.filename.replace("\\", "/").rsplit("/", 1)[0] if "/" in info.filename.replace("\\", "/") else ""
        if sub and sub.split("/")[-1] == "licenses":
            (tmp / "licenses").mkdir(exist_ok=True)
            (tmp / "licenses" / name).write_bytes(zf.read(info))
        else:
            (tmp / name).write_bytes(zf.read(info))
    try:
        load_kit(tmp / "kit.json")
    except KitError:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    tmp.replace(dest)
    return dest / "kit.json"


def plugin_support(kit_json):
    """What a kit can install as a plugin: {"ppsspp": bool, "cfw": bool, "reason": str}.
    PPSSPP needs a PFMODS.PRX with the plugin loader; a PSP also needs PFK.PRX (extra_files role pfk,
    checked by size and SHA256). Nothing is hard-wired: everything comes from kit.json and its files."""
    out = {"ppsspp": False, "cfw": False, "reason": ""}
    if not kit_json:
        out["reason"] = NO_KIT
        return out
    try:
        kit = load_kit(kit_json)
    except KitError as e:
        out["reason"] = "kit: %s" % e
        return out
    if LOADER_MARK not in kit.blobs.get("pfmods", b""):
        out["reason"] = "this kit (build %s) has no plugin loading; it needs a newer mod runtime" % kit.build
        return out
    out["ppsspp"] = True
    from . import loader_install
    try:
        loader_install.load_files(kit_json, "cfw")
        out["cfw"] = True
    except loader_install.LoaderError as e:
        out["reason"] = "PSP: %s" % e
    return out
