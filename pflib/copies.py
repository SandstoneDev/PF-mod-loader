"""
pflib.copies - every copy of a game file inside a project, and which one the game loads.

The game looks in the active mission STF first, then in ALL.PAK (LoadFileFromPak). Many
data files exist in both places: in the USA image Weapons.inp, Surfaces.inp, AttackPattern.inp,
CameraEditor.inp and MissionUnlocks.inp have 79 copies (ALL.PAK + 78 mission STF), and
Pursuit.psppve sits in ALL.PAK and 18 STF. Editing only the ALL.PAK copy does not reach the
missions that carry their own copy. Copies are not always byte-identical: Weapons.inp, Surfaces.inp and CameraEditor.inp have two
byte layouts (ALL.PAK vs mission STF) with the same INP tree. A sync compares INP by content
(parsed tree), rewrites the copies whose content equals the original of the edited copy and
reports copies with other content.

The STF member index (name, sha1/12, size) is cached in <project>/stf-index.json and
stf-index-pristine.json, keyed by STF size and mtime, so summaries need no extraction.

Game differences come from the project's GameProfile (pflib.profile): the data PAK mount
(PF1 'ALL.PAK__unpacked/', PFEJ 'MAIN.PAK__unpacked/'), the data root ('data/' or 'data_psp/')
and the mission STF pattern (PF1 missionspp/<lvl>/<mode>.stf, PFEJ missions/<M>/mission.stf).
Names compare case-insensitively. Profile-less helpers accept every known game.
"""
import hashlib
import json
import os
import re

from . import adapters as _adapters, profile as _profile, script as _script, stf as _stf

PAK_MOUNT = "all.pak__unpacked/"        # PF1 data PAK mount (kept for old callers)
STF_MOUNT = ".stf__unpacked/"
INDEX = "stf-index.json"
INDEX_PRISTINE = "stf-index-pristine.json"


def pak_mounts(prof=None):
    """Mount prefixes of the data PAK(s): one for a profile, every game's when prof is None."""
    return (prof.data_pak_mount,) if prof is not None else _profile.all_data_pak_mounts()


def data_roots(prof=None):
    return tuple(prof.data_roots) if prof is not None else _profile.all_data_roots()


def _scope_res(prof=None):
    if prof is not None:
        pats = [prof.stf_scope_re]
    else:
        pats = list(dict.fromkeys(p.stf_scope_re for p in _profile.PROFILES.values()))
    return [re.compile(p) for p in pats if p]      # an empty pattern (game without mission STF) matches nothing


def logical(rel, profile=None):
    """Game logical path (lower case, '/') of a project rel or STF member name, or None.
    A profile with a game adapter that provides logical() answers itself."""
    if profile is not None and getattr(profile, "adapter", ""):
        fn = _adapters.method(profile, "logical")
        if fn is not None:
            return fn(rel)
    r = rel.replace("\\", "/")
    low = r.lower()
    i = low.rfind(STF_MOUNT)
    if i >= 0:
        return low[i + len(STF_MOUNT):].lstrip("/")
    for m in pak_mounts(profile):
        i = low.rfind(m)
        if i >= 0:
            return low[i + len(m):].lstrip("/")
    if "/" not in low.strip("/") or any(low.startswith(root + "/") for root in data_roots(profile)):
        return low.lstrip("/")
    return None


def scope(stf_rel, profile=None):
    """Human scope of an STF: 'City02 Mission', 'StaticData (global)'."""
    parts = stf_rel.replace("\\", "/").split("/")
    name = parts[-1]
    base = name[:-4] if name.lower().endswith(".stf") else name
    low = "/".join(parts).lower()
    if len(parts) >= 3 and any(rx.search(low) for rx in _scope_res(profile)):
        return "%s %s" % (parts[-2], base)
    if base.lower() == "staticdata":
        return "StaticData (global)"
    return base


def _stf_rels(project):
    mounts = pak_mounts(project.profile)
    return [f for f in project.list_files()
            if f.lower().endswith(".stf") and any(m in f.lower() for m in mounts)]


def _digest(b):
    return hashlib.sha1(b).hexdigest()[:12]


def _lazy(project):
    return bool(getattr(project, "lazy", False))


def _rb(project, rel, pristine=False):
    """Bytes of a project file (the original with pristine=True). A lazy project reads files that
    are not extracted straight from the image."""
    if _lazy(project):
        return project.read_bytes(rel, pristine=pristine)
    return ((project.pristine if pristine else project.working) / rel).read_bytes()


def _has(project, rel, pristine=False):
    if _lazy(project) and project.in_image(rel):
        return True
    return ((project.pristine if pristine else project.working) / rel).exists()


def _index(project, base, cache_name, progress=None):
    cache_path = project.root / cache_name
    try:
        cache = json.loads(cache_path.read_text())
    except (OSError, ValueError):
        cache = {}
    out, changed = {}, False
    other = None                    # lazy: the other cache holds the same image ranges
    rels = _stf_rels(project)
    for i, rel in enumerate(rels):
        path = base / rel
        if path.exists():
            st = path.stat()
            key = [st.st_size, st.st_mtime_ns]
            load = path.read_bytes
        elif _lazy(project) and project.in_image(rel):
            # not extracted: indexed straight from the image range (key = that range)
            key = ["image"] + list(project.image_range(rel))
            load = lambda _r=rel: project.read_bytes(_r, pristine=base == project.pristine)
        else:
            continue
        ent = cache.get(rel)
        if (not ent or ent.get("key") != key) and key[0] == "image":
            if other is None:
                try:
                    other = json.loads((project.root / (INDEX_PRISTINE if cache_name == INDEX else INDEX)).read_text())
                except (OSError, ValueError):
                    other = {}
            o = other.get(rel)
            if o and o.get("key") == key:
                ent, changed = o, True
        if not ent or ent.get("key") != key:
            if progress:
                progress("Indexing %s (%d/%d)" % (scope(rel, project.profile), i + 1, len(rels)), i / max(1, len(rels)))
            payload = _stf._payload(load())
            members = [[f["name"], _digest(payload[f["offset"]:f["offset"] + f["size"]]), f["size"]]
                       for f in _stf._list_payload(payload)]
            ent = {"key": key, "members": members}
            changed = True
        out[rel] = ent
    if changed or set(cache) != set(out):
        cache_path.write_text(json.dumps(out))
    return out


def stf_index(project, progress=None):
    """{stf_rel: [[member name, sha1/12 of its bytes, size], ...]} for every STF, cached on disk."""
    return {rel: ent["members"] for rel, ent in _index(project, project.working, INDEX, progress).items()}


def stf_index_pristine(project, progress=None):
    return {rel: ent["members"] for rel, ent in _index(project, project.pristine, INDEX_PRISTINE, progress).items()}


def _mount_file(project, stf_rel, member):
    parts = [s for s in member.replace("\\", "/").split("/") if s not in ("", ".", "..")]
    return project.working / (stf_rel + "__unpacked") / os.path.join(*parts)


def find(project, target, progress=None):
    """All copies of a logical path: [{'where': 'pak'|'stf', 'rel', 'stf', 'member', 'mounted', 'scope'}].
    'rel' is the project file to open in editors (PAK file, or the mounted STF member if mounted)."""
    fn = _adapters.method(project.profile, "find")
    if fn is not None:
        return fn(project, target, progress=progress)
    t = target.replace("\\", "/").lower()
    prof = project.profile
    pak_name, mount = prof.data_pak, prof.data_pak_mount
    out = []
    for rel in project.list_files():
        low = rel.lower()
        if mount in low and STF_MOUNT not in low and logical(rel, prof) == t:
            out.append({"where": "pak", "rel": rel, "stf": None, "member": None, "mounted": False,
                        "scope": "%s (missions without their own copy)" % pak_name})
    for stf_rel, members in stf_index(project, progress).items():
        for m, sha, size in members:
            if logical(m, prof) == t:
                mf = _mount_file(project, stf_rel, m)
                mounted = mf.exists()
                out.append({"where": "stf", "rel": str(mf.relative_to(project.working)).replace("\\", "/") if mounted else None,
                            "stf": stf_rel, "member": m, "mounted": mounted, "scope": scope(stf_rel, prof), "member_sha": sha,
                            "bytes": size})
    return out


def read(project, copy, pristine=False):
    if copy["where"] == "pak":
        return _rb(project, copy["rel"], pristine)
    if copy["mounted"] and not pristine:
        return _mount_file(project, copy["stf"], copy["member"]).read_bytes()
    return _stf.extract(_rb(project, copy["stf"], pristine), copy["member"])


def _sha(b):
    return _digest(b)


def content_key(target, data):
    """Digest of the content: for INP the parsed tree (the USA image has byte variants of Weapons.inp,
    Surfaces.inp and CameraEditor.inp with the same tree: ALL.PAK vs mission STF layout), else the bytes."""
    if target.lower().endswith(".inp"):
        try:
            return "t" + hashlib.sha1(json.dumps(_script.parse(data).to_dict(), sort_keys=True).encode()).hexdigest()[:11]
        except Exception:
            pass
    return _digest(data)


class _Keys:
    """digest -> content key, reading one copy per distinct digest."""
    def __init__(self, project, target):
        self.project, self.target, self.keys = project, target, {}

    def get(self, digest, copy, pristine):
        if digest not in self.keys:
            self.keys[digest] = content_key(self.target, read(self.project, copy, pristine=pristine))
        return self.keys[digest]


def summary(project, target, progress=None):
    """Copies with their current and original digests (from the STF index, no extraction), grouped into
    byte variants of the original image."""
    fn = _adapters.method(project.profile, "summary")
    if fn is not None:
        return fn(project, target, progress=progress)
    copies = find(project, target, progress)
    pristine = {rel: {m: sha for m, sha, _ in members} for rel, members in stf_index_pristine(project, progress).items()}
    for c in copies:
        if c["where"] == "pak" or c["mounted"]:
            data = _rb(project, c["rel"])
            cur = _digest(data)
            size = len(data)
        else:
            cur, size = c["member_sha"], None
        if c["where"] == "pak":
            orig = _digest(_rb(project, c["rel"], True)) if _has(project, c["rel"], True) else None
        else:
            orig = pristine.get(c["stf"], {}).get(c["member"])
        c["sha"], c["orig_sha"], c["edited"] = cur, orig, orig is not None and cur != orig
        if size is not None:
            c["bytes"] = size
    keys = _Keys(project, target)
    for c in copies:
        c["orig_content"] = keys.get(c["orig_sha"], c, True) if c["orig_sha"] else None
    variants, byte_variants = {}, {}
    for c in copies:
        variants[c["orig_content"]] = variants.get(c["orig_content"], 0) + 1
        byte_variants[c["orig_sha"]] = byte_variants.get(c["orig_sha"], 0) + 1
    return {"target": target.lower(), "copies": copies, "variants": variants, "byte_variants": byte_variants,
            "edited": sum(1 for c in copies if c["edited"])}


def sync(project, target, data, source_original=None, include_variants=False, progress=None):
    """Write `data` into every copy of `target`. By default only copies whose current content equals
    the content of `source_original` (the original of the copy the user edited; INP compared as a
    tree, other files as bytes) or already equal `data` are rewritten; copies with other content are
    reported and left alone. Returns the per-copy result."""
    fn = _adapters.method(project.profile, "sync")
    if fn is not None:
        return fn(project, target, data, source_original=source_original, include_variants=include_variants,
                  progress=progress)
    copies = find(project, target, progress)
    by_stf, done = {}, []
    want = _digest(data)
    orig = content_key(target, source_original) if source_original is not None else None
    keys = _Keys(project, target)
    for c in copies:
        # unmounted STF members are compared by their indexed digest: one extraction per distinct digest
        cur = c["member_sha"] if c["where"] == "stf" and not c["mounted"] else _digest(read(project, c))
        if cur == want:
            done.append(dict(c, result="already"))
            continue
        if orig is not None and not include_variants and keys.get(cur, c, False) != orig:
            done.append(dict(c, result="skipped: other content"))
            continue
        if c["where"] == "pak":
            project.replace_file(c["rel"], data)
            done.append(dict(c, result="written"))
        elif c["mounted"]:
            # build() re-packs mounted STF from their folder, so write there
            project.replace_file(str(_mount_file(project, c["stf"], c["member"]).relative_to(project.working)), data)
            done.append(dict(c, result="written (mounted)"))
        else:
            by_stf.setdefault(c["stf"], []).append(c)
    for i, (stf_rel, items) in enumerate(sorted(by_stf.items())):
        if progress:
            progress("Re-packing %s (%d/%d)" % (scope(stf_rel, project.profile), i + 1, len(by_stf)), i / max(1, len(by_stf)))
        blob = _rb(project, stf_rel)
        new = _stf.repack(blob, {c["member"]: data for c in items})
        project.replace_file(stf_rel, new)
        done.extend(dict(c, result="written") for c in items)
    if by_stf:
        stf_index(project)  # refresh the cache keys of rewritten STF
    return done
