import os, json, shutil, logging, threading
from pathlib import Path
from . import adapters as _adapters, image as _image, imgindex as _imgindex, pak as _pak, profile as _profile

log = logging.getLogger(__name__)

KNOWN_PAKS = ["PSP_GAME/USRDIR/ALL.PAK", "PSP_GAME/USRDIR/MusicPSP.pak"]   # PF1 (profile.paks)
MOUNT_SUFFIX = "__unpacked"
SCHEMA = 2
LAZY_SCHEMA = 3                 # project.json of a lazy project (working/ holds only extracted/edited files)
IMAGE_INDEX = "image-index.json"
INDEX_SUFFIX = _pak.INDEX_SUFFIX

def _actual_rel(base, rel):
    """`rel` with the on-disk case of each existing component (ISO names are case-insensitive);
    `rel` unchanged when it exists as written or is missing."""
    if (Path(base) / rel).exists():
        return rel
    cur, out = Path(base), []
    for part in rel.split("/"):
        try:
            hit = next((n for n in os.listdir(cur) if n.lower() == part.lower()), None)
        except OSError:
            return rel
        if hit is None:
            return rel
        out.append(hit)
        cur = cur / hit
    return "/".join(out)


class Project:
    def __init__(self, root):
        self.root = Path(root)
        self.working = self.root / "working"
        self.pristine = self.root / "pristine"
        self._meta = self.root / "project.json"
        self._profile = None
        self._lazy = None           # project.json 'lazy', read once
        self._index = None          # image index of a lazy project (pflib.imgindex)
        self._lower = None          # {rel.lower(): rel} of the index
        self._sorted = None         # sorted [(rel.lower(), rel)] for directory prefixes
        self._lock = threading.Lock()

    @property
    def profile(self):
        """GameProfile of the project: project.json 'profile', else detected from working/
        (PARAM.SFO id or PFEJ disc structure), else pf1-usa. Cached."""
        if self._profile is None:
            self._profile = _profile.of(self)
        return self._profile

    @classmethod
    def open(cls, image_path, project_dir, progress=None, lazy=False):
        """Open an image into project_dir (an earlier project there is replaced).

        lazy=False: extract everything into working/ and copy it to pristine/ (the original layout).
        lazy=True: read only the image index (ISO directory + PAK indexes); files are extracted into
        working/ when first used (wpath/materialize) or all at once by export_all(). Profiles with a
        game adapter (another game) always open eagerly."""
        if lazy:
            return cls._open_lazy(image_path, project_dir, progress)
        p = cls(project_dir)
        p.root.mkdir(parents=True, exist_ok=True)
        from . import cso as _cso
        # a CSO is inflated once, straight to <project>/_source.iso (detection and extraction read it)
        img = _image.open_image(image_path, iso_out=str(p.root / "_source.iso") if _cso.is_cso(image_path) else None)
        prof, facts = _profile.detect(img.iso_path)
        known = facts.get("source") in ("sfo", "umd_data")
        p._profile = prof
        if p.working.exists():
            shutil.rmtree(p.working)
        if progress is not None:
            progress("Mounting image", 0.02)
        adapter = _adapters.of(prof)
        if adapter is not None:
            ex_cb = (lambda m, f: progress(m, 0.05 + 0.6 * f)) if progress is not None else None
            img.extract(str(p.working), progress=ex_cb)
            mounts = p._adapter_mount(adapter, prof, known, progress)
        else:
            mounts = p._extract_eager(img.iso_path, prof, known, progress)
        meta = {"kind": img.kind, "paks": mounts, "profile": prof.key, "disc_id": facts.get("disc_id"),
                "schema": SCHEMA}
        meta["iso_path"] = img.iso_path if img.kind == "cso" else image_path
        p._meta.write_text(json.dumps(meta))
        if progress is not None:
            progress("Done", 1.0)
        return p

    def _adapter_mount(self, adapter, prof, known, progress):
        """Game adapter (pflib.adapters): it unpacks the archives and fills pristine/."""
        if self.pristine.exists():
            shutil.rmtree(self.pristine)
        try:
            mounts = list(adapter.mount(self, progress) or [])
        except Exception as e:
            log.warning("adapter %s mount failed: %s", prof.adapter, e)
            if known:
                shutil.rmtree(self.working, ignore_errors=True)
                shutil.rmtree(self.pristine, ignore_errors=True)
                raise RuntimeError(f"mounting the archives failed ({prof.key}): {e}") from e
            mounts = []
        if not self.pristine.exists():
            if progress is not None:
                progress("Creating backup snapshot", 0.85)
            shutil.copytree(self.working, self.pristine)
        return mounts

    def _extract_eager(self, iso, prof, known, progress):
        """PF1 / PFEJ eager open in one pass over the image: every ISO file and every PAK entry goes to
        working/ and, in the same write, to pristine/ (PFEJ: no PAK copy in pristine/, only its index).
        Same files and bytes as extract + unpack + copytree, without reading them back."""
        p = self
        cb = progress or (lambda m, f: None)
        try:
            index = _imgindex.build(iso, prof.paks, strict=known)
        except Exception as e:
            raise RuntimeError(f"unpacking the PAK index failed ({prof.key}): {e}") from e
        for err in index.get("errors", []):
            log.warning("unpacking %s", err)
        if p.pristine.exists():
            shutil.rmtree(p.pristine)
        containers = list(index["containers"])
        both = prof.game == "pf1"
        items = []
        for rel, (off, size) in index["files"].items():
            dsts = [os.fspath(p.working / rel)]
            if both or rel not in containers:
                dsts.append(os.fspath(p.pristine / rel))
            items.append((off, size, dsts, rel.rsplit("/", 1)[-1]))
        try:
            _imgindex.copy_out(iso, items, progress=lambda m, f: cb(m, 0.05 + 0.85 * f))
        except Exception:
            if known:
                shutil.rmtree(p.working, ignore_errors=True)
                shutil.rmtree(p.pristine, ignore_errors=True)
            raise
        cb("Creating backup snapshot", 0.92)
        if not both:
            for rel in containers:
                info = index["paks"][rel]
                (p.pristine / rel).parent.mkdir(parents=True, exist_ok=True)
                with open(str(p.pristine / rel) + INDEX_SUFFIX, "wb") as fh:
                    fh.write(_imgindex.read_range(iso, info["offset"], info["index_size"]))
        # pristine/ carries the times of working/, as the copytree snapshot did
        for _off, _size, dsts, _n in items:
            if len(dsts) == 2:
                st = os.stat(dsts[0])
                os.utime(dsts[1], ns=(st.st_atime_ns, st.st_mtime_ns))
        return containers

    def _builtin_mount(self, prof, known, progress):
        """PF1 / PFEJ: unpack the profile's PAKs and write pristine/ (PFEJ: PAK index only)."""
        p = self
        mounts = []
        for rel in prof.paks:
            rel = _actual_rel(p.working, rel)
            pak_file = p.working / rel
            if pak_file.exists():
                try:
                    if progress is not None:
                        progress(f"Unpacking {rel}", 0.35)
                        pak_progress = lambda d, t, _rel=rel: progress(
                            f"Unpacking {_rel} {d}/{t}", 0.35 + 0.4 * d / max(t, 1)
                        )
                    else:
                        pak_progress = None
                    _pak.unpack(
                        str(pak_file),
                        str(p.working / (rel + MOUNT_SUFFIX)),
                        progress=pak_progress,
                    )
                    mounts.append(rel)
                except (AssertionError, Exception) as e:
                    log.warning("unpacking %s failed: %s", rel, e)
                    if known:
                        # A disc we know must unpack; a half-mounted project would build a broken image.
                        # Drop the fresh working/ so nothing half-made is left; pristine/ and
                        # project.json are not written before this point.
                        shutil.rmtree(p.working, ignore_errors=True)
                        raise RuntimeError(f"unpacking {rel} failed ({prof.key}): {e}") from e
        if p.pristine.exists():
            shutil.rmtree(p.pristine)
        if progress is not None:
            progress("Creating backup snapshot", 0.85)
        if prof.game == "pf1":
            shutil.copytree(p.working, p.pristine)
        else:
            # PFEJ: no second copy of the PAK in pristine/, only its index (enough to rebuild it)
            skip = {os.path.normcase(os.path.normpath(str(p.working / rel))) for rel in mounts}
            shutil.copytree(p.working, p.pristine, ignore=lambda d, names: [
                n for n in names if os.path.normcase(os.path.normpath(os.path.join(d, n))) in skip])
            for rel in mounts:
                with open(str(p.pristine / rel) + INDEX_SUFFIX, "wb") as fh:
                    fh.write(_pak.read_index_file(str(p.working / rel)))
        return mounts

    @classmethod
    def open_existing(cls, project_dir):
        """Re-attach to a previously unpacked project folder — no extraction.
        Expects the folder to contain working/, pristine/ and project.json."""
        p = cls(project_dir)
        if not p._meta.exists():
            raise FileNotFoundError(
                f"not a PF project folder (no project.json in {project_dir}). "
                "Pick the folder you exported to when you first opened the image."
            )
        if not p.working.exists():
            raise FileNotFoundError(f"project folder has no 'working' directory: {project_dir}")
        return p

    # --- lazy projects -------------------------------------------------------------------------

    @classmethod
    def _open_lazy(cls, image_path, project_dir, progress=None):
        """Index-only open (see open()). The index is cached in <project>/image-index.json and reused
        when the same image (path, size, mtime) is opened into the same folder again; a CSO is
        inflated once to <project>/_source.iso and reused the same way."""
        from . import cso as _cso
        p = cls(project_dir)
        p.root.mkdir(parents=True, exist_ok=True)
        cb = progress or (lambda m, f: None)
        src = os.fspath(image_path)
        key = _imgindex.image_key(src)
        cached = _imgindex.load(p.root / IMAGE_INDEX)
        if cached is not None and cached.get("image") != key:
            cached = None
        kind = "cso" if _cso.is_cso(src) else "iso"
        iso = src
        if kind == "cso":
            iso = str(p.root / "_source.iso")
            if cached is None or not os.path.isfile(iso) or os.path.getsize(iso) != cached.get("iso_size"):
                cached = None
                cb("Inflating CSO", 0.02)
                _cso.cso_to_iso(src, iso, progress=lambda f: cb("Inflating CSO", 0.02 + 0.6 * f))
        if cached is not None:
            prof = _profile.PROFILES.get(cached.get("profile")) or _profile.get(cached["profile"])
            facts = cached.get("facts") or {}
        else:
            cb("Identifying the game", 0.65)
            prof, facts = _profile.detect_iso(iso)
        if _adapters.of(prof) is not None:
            # game adapters (another game) mount their own archives: eager open
            return cls.open(image_path, project_dir, progress=progress, lazy=False)
        known = facts.get("source") in ("sfo", "umd_data")
        if cached is not None:
            index = cached
            cb("Using the cached image index", 0.8)
        else:
            try:
                index = _imgindex.build(iso, prof.paks, progress=lambda m, f: cb(m, 0.7 + 0.2 * f),
                                        strict=known)
            except Exception as e:
                raise RuntimeError(f"reading the image index failed ({prof.key}): {e}") from e
            for err in index.get("errors", []):
                log.warning("PAK index: %s", err)
            index.update(image=key, profile=prof.key, iso_size=os.path.getsize(iso),
                         facts={k: v for k, v in facts.items() if isinstance(v, (str, int, float, list, type(None)))})
            _imgindex.save(p.root / IMAGE_INDEX, index)
        cb("Preparing the project folder", 0.92)
        for d in (p.working, p.pristine):
            if d.exists():
                shutil.rmtree(d)
        p.working.mkdir(parents=True)
        # the original PAK indexes: enough to rebuild a PAK (pak_index_source)
        for rel, info in index.get("paks", {}).items():
            dst = Path(str(p.pristine / rel) + INDEX_SUFFIX)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(_imgindex.read_range(iso, info["offset"], info["index_size"]))
        for name in ("stf-index.json", "stf-index-pristine.json"):
            try:
                os.remove(p.root / name)
            except OSError:
                pass
        meta = {"kind": kind, "paks": list(index.get("containers", [])), "profile": prof.key,
                "disc_id": facts.get("disc_id"), "schema": LAZY_SCHEMA, "lazy": True,
                "iso_path": iso, "image": src}
        p._meta.write_text(json.dumps(meta))
        p._profile, p._lazy = prof, True
        p._set_index(index)
        cb("Done", 1.0)
        return p

    @property
    def lazy(self):
        """True for a project opened with lazy=True (working/ holds only extracted or edited files)."""
        if self._lazy is None:
            try:
                self._lazy = bool(self._meta_data().get("lazy"))
            except (OSError, ValueError):
                self._lazy = False
        return self._lazy

    def _set_index(self, index):
        self._index = index
        self._lower = {rel.lower(): rel for rel in index["files"]}
        self._sorted = sorted(self._lower.items())

    def image_index(self):
        """The image index of a lazy project (pflib.imgindex), or None."""
        if not self.lazy:
            return None
        if self._index is None:
            idx = _imgindex.load(self.root / IMAGE_INDEX)
            if idx is None:
                raise FileNotFoundError(f"lazy project without {IMAGE_INDEX}: {self.root}")
            self._set_index(idx)
        return self._index

    def _iso(self):
        return self._meta_data()["iso_path"]

    @staticmethod
    def _norm(rel):
        return os.fspath(rel).replace("\\", "/").strip("/")

    def _canon(self, rel):
        """Rel of the index entry named `rel` (case-insensitive), or None."""
        if self.image_index() is None:
            return None
        r = self._norm(rel)
        return r if r in self._index["files"] else self._lower.get(r.lower())

    def _under(self, rel):
        """Index rels below directory `rel` (case-insensitive); every file for rel ''."""
        self.image_index()
        import bisect
        pre = self._norm(rel).lower()
        pre = pre + "/" if pre else ""
        i = bisect.bisect_left(self._sorted, (pre, ""))
        out = []
        while i < len(self._sorted) and self._sorted[i][0].startswith(pre):
            out.append(self._sorted[i][1])
            i += 1
        return out

    def image_range(self, rel):
        """(offset, size) of image file `rel` in the source ISO (lazy projects); KeyError otherwise."""
        c = self._canon(rel)
        if c is None:
            raise KeyError(rel)
        return tuple(self._index["files"][c])

    def in_image(self, rel):
        """True when `rel` is a file of the image (lazy projects; False for eager ones)."""
        return self._canon(rel) is not None

    def _missing(self, rels, base):
        return [r for r in rels if not os.path.exists(base / r)]

    def _extract(self, rels, base, progress=None, cancel=None, label="Extracting"):
        files = self._index["files"]
        items = [(files[r][0], files[r][1], [os.fspath(base / r)], r.rsplit("/", 1)[-1]) for r in rels]
        return _imgindex.copy_out(self._iso(), items, progress=progress, cancel=cancel, label=label,
                                  mtime_ns=self._stamp())

    def _stamp(self):
        """Modification time of every extracted file: the image's (see same_as_image)."""
        key = self._index.get("image")
        return key[2] if isinstance(key, list) and len(key) == 3 else None

    def materialize(self, rel, pristine=False):
        """Lazy project: make sure `rel` exists on disk, extracting it from the image when missing.
        A directory gets every image file below it. Existing files are never overwritten (edits stay).
        pristine=True extracts into pristine/ instead (the original bytes). Eager projects: no-op."""
        if not self.lazy:
            return
        base = self.pristine if pristine else self.working
        c = self._canon(rel)
        rels = [c] if c is not None else [r for r in self._under(rel) if r not in self._index["containers"]]
        todo = self._missing(rels, base)
        if todo:
            with self._lock:
                todo = self._missing(todo, base)
                if todo:
                    self._extract(todo, base)

    def wpath(self, rel):
        """Path of `rel` under working/, extracted first when the project is lazy. Use it for every
        read of a project file; writes may use it too (the file is then replaced)."""
        self.materialize(rel)
        return self.working / rel

    def ppath(self, rel):
        """Path of the original (unedited) `rel`: pristine/ of an eager project; for a lazy one the
        original is extracted from the image into pristine/ on first use."""
        self.materialize(rel, pristine=True)
        return self.pristine / rel

    def read_bytes(self, rel, pristine=False):
        """Bytes of `rel` (the original with pristine=True) without extracting it to disk."""
        base = self.pristine if pristine else self.working
        path = base / rel
        if path.is_file() or not self.lazy:
            return path.read_bytes()
        c = self._canon(rel)
        if c is None:
            return path.read_bytes()        # raises FileNotFoundError
        off, size = self._index["files"][c]
        return _imgindex.read_range(self._iso(), off, size)

    def isdir(self, rel):
        """True for a directory of the project (on disk, or of the image in a lazy project)."""
        if (self.working / rel).is_dir():
            return True
        return self.lazy and self._canon(rel) is None and bool(self._under(rel))

    def same_as_image(self, rel):
        """Lazy project: True when working/<rel> holds exactly the image bytes of `rel`."""
        c = self._canon(rel)
        path = self.working / rel
        if c is None or not path.is_file():
            return False
        off, size = self._index["files"][c]
        st = path.stat()
        if st.st_size != size:
            return False
        if self._stamp() is not None and st.st_mtime_ns == self._stamp():
            return True                     # extracted and not written since (an edit sets a new time)
        with open(path, "rb") as a, open(self._iso(), "rb") as b:
            b.seek(off)
            left = size
            while left > 0:
                n = min(_imgindex.CHUNK, left)
                x, y = a.read(n), b.read(n)
                if x != y or not x:
                    return False
                left -= n
        return True

    def edited_rels(self):
        """Lazy project: working files that are not the image bytes (new files included). PAK files
        and mounted .stf containers are skipped, as in the eager edit scan."""
        paks = {r.lower() for r in self._paks()}
        out = []
        for dp, _dirs, fs in os.walk(self.working):
            for f in fs:
                if ".part-" in f:
                    continue
                wf = os.path.join(dp, f)
                rel = os.path.relpath(wf, self.working).replace("\\", "/")
                if rel.lower() in paks:
                    continue
                if rel.lower().endswith(".stf") and os.path.isdir(wf + MOUNT_SUFFIX):
                    continue
                if not self.same_as_image(rel):
                    out.append(rel)
        return sorted(out)

    def export_status(self):
        """{'lazy', 'files', 'bytes', 'on_disk', 'on_disk_bytes'}: how much of the image is in working/."""
        if not self.lazy:
            return {"lazy": False}
        idx = self.image_index()
        rels = [r for r in idx["files"] if r not in idx["containers"]]
        have = [r for r in rels if os.path.exists(self.working / r)]
        return {"lazy": True, "files": len(rels), "bytes": sum(idx["files"][r][1] for r in rels),
                "on_disk": len(have), "on_disk_bytes": sum(idx["files"][r][1] for r in have)}

    def export_all(self, progress=None, cancel=None):
        """Lazy project: extract every image file that is not in working/ yet (PAK entries into their
        '__unpacked' folders; the PAK files themselves stay in the image). Edited and already
        extracted files are kept. The bytes equal the eager open's working/ files. Can be cancelled
        (pflib.imgindex.Cancelled) and resumed. Returns {'files', 'bytes'} written."""
        if not self.lazy:
            return {"files": 0, "bytes": 0}
        idx = self.image_index()
        rels = [r for r in idx["files"] if r not in idx["containers"]]
        todo = self._missing(rels, self.working)
        n = self._extract(todo, self.working, progress=progress, cancel=cancel, label="Exporting")
        if progress is not None:
            progress("Exported %d files" % len(todo), 1.0)
        return {"files": len(todo), "bytes": n}

    def wfile(self, rel):
        """fullpath(rel) (containment-checked) with the file extracted first in a lazy project."""
        path = self.fullpath(rel)
        self.materialize(rel)
        return path

    def _meta_data(self):
        return json.loads(self._meta.read_text())

    def list_files(self):
        meta = self._meta_data()
        hidden = set(meta.get("paks", []))
        if meta.get("lazy"):
            # image files (extracted or not) + files that exist only in working/ (new, STF mounts)
            idx = self.image_index()
            out = [r for r in idx["files"] if r not in hidden]
            known = {r.lower() for r in idx["files"]}
            for dp, _, fs in os.walk(self.working):
                for f in fs:
                    if ".part-" in f:
                        continue
                    rel = os.path.relpath(os.path.join(dp, f), self.working).replace("\\", "/")
                    if rel.lower() not in known and rel not in hidden:
                        out.append(rel)
            return sorted(out)
        out = []
        for dp, _, fs in os.walk(self.working):
            for f in fs:
                rel = os.path.relpath(os.path.join(dp, f), self.working).replace("\\", "/")
                if rel in hidden:
                    continue
                out.append(rel)
        return sorted(out)

    def fullpath(self, rel, base=None):
        """Resolve `rel` under working/ (or `base`), rejecting absolute paths and
        any '..' that escapes the directory. Returns a safe absolute Path. Raises
        ValueError on escape. The single containment point for every path the web
        UI / CLI builds from a user-supplied rel — prevents arbitrary read/write
        outside the project (e.g. rel='C:/...' or '../../boot.ini')."""
        base = base or self.working
        b = base.resolve()
        p = (base / rel).resolve()
        if p != b and b not in p.parents:
            raise ValueError("path escapes project: %r" % (rel,))
        return p

    def replace_file(self, rel, data):
        dst = self.fullpath(rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        with open(dst, "wb") as f:
            f.write(data)

    def restore(self, rel):
        if self.lazy and self.in_image(rel):
            dst = self.fullpath(rel)
            with self._lock:
                if dst.exists():
                    os.remove(dst)
            self.materialize(rel)           # the image bytes again
            return
        src = self.fullpath(rel, self.pristine)
        dst = self.fullpath(rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    def restore_all(self):
        if self.lazy:
            # every file goes back to the image: drop working/ (extracted copies included)
            with self._lock:
                shutil.rmtree(self.working)
                self.working.mkdir(parents=True)
            return
        shutil.rmtree(self.working)
        idx = {os.path.normcase(os.path.normpath(str(self.pristine / rel) + INDEX_SUFFIX))
               for rel in self._paks()}
        extra = _adapters.method(self.profile, "restore_paths")
        if extra is not None:
            idx |= {os.path.normcase(os.path.normpath(str(self.pristine / rel))) for rel in (extra(self) or ())}
        shutil.copytree(self.pristine, self.working, ignore=lambda d, names: [
            n for n in names if os.path.normcase(os.path.normpath(os.path.join(d, n))) in idx])

    def _paks(self):
        try:
            return list(self._meta_data().get("paks", []))
        except (OSError, ValueError):
            return []

    def pak_index_source(self, rel):
        """Where build() reads the original index of PAK `rel`: pristine/<rel>.index.bin (PFEJ),
        else the pristine copy of the PAK (PF1), else None."""
        idx = Path(str(self.pristine / rel) + INDEX_SUFFIX)
        if idx.exists():
            return idx
        orig = self.pristine / rel
        return orig if orig.exists() else None

    def _repack_stfs(self, progress=None):
        """Re-pack any mounted .stf (<x>.stf + <x>.stf__unpacked/ dir, any case) so edits to
        the extracted files flow back into the .stf before PAK repack / ISO build. stf.repack
        keeps the layout and wrapper (PF1 tail276 gzip output unchanged)."""
        from . import stf as _stf
        mounts = []
        for dp, dirs, _ in os.walk(self.working):
            for d in dirs:
                if d.lower().endswith(".stf" + MOUNT_SUFFIX.lower()):
                    orig = os.path.join(dp, d[:-len(MOUNT_SUFFIX)])
                    if os.path.exists(orig):
                        mounts.append((os.path.join(dp, d), orig))
        for i, (mount, orig) in enumerate(mounts):
            if progress is not None:
                progress(f"Re-packing {os.path.basename(orig)} ({i + 1}/{len(mounts)})",
                         0.05 + 0.30 * (i / max(1, len(mounts))))
            repl = {}
            for fdp, _2, fns in os.walk(mount):
                for fn in fns:
                    full = os.path.join(fdp, fn)
                    rel = os.path.relpath(full, mount).replace("\\", "/")
                    with open(full, "rb") as fh:
                        repl[rel] = fh.read()
            with open(orig, "rb") as fh:
                old = fh.read()
            model, old_payload, new_payload = _stf.repack_plan(old, repl)
            if new_payload == old_payload:
                continue    # unedited mount: keep the original bytes (no new deflate stream)
            with open(orig, "wb") as fh:
                fh.write(_stf.wrap_like(model, new_payload))

    def build(self, out_path, progress=None):
        adapter = _adapters.of(self.profile)
        if adapter is not None:
            adapter.build(self, out_path, progress)
            return
        if self.lazy:
            self._build_lazy(out_path, progress)
            return
        if progress is not None:
            progress("Re-packing edited level archives (.stf)", 0.03)
        self._repack_stfs(progress)
        meta = self._meta_data()
        paks = meta.get("paks", [])
        keep = self.profile.game != "pf1"      # PFEJ: keep the original PAK header and layout
        for i, rel in enumerate(paks):
            mount = self.working / (rel + MOUNT_SUFFIX)
            orig_pak = self.pak_index_source(rel)
            if mount.exists() and orig_pak is not None:
                if progress is not None:
                    progress(f"Repacking {os.path.basename(rel)} ({i + 1}/{len(paks)})",
                             0.38 + 0.12 * i)
                _pak.repack(str(mount), str(orig_pak), str(self.working / rel), keep_header=keep)
        from . import iso as _iso, cso as _cso
        iso_src = meta["iso_path"]
        iso_cb = (lambda m, f: progress(m, 0.55 + 0.43 * f)) if progress is not None else None
        if out_path.lower().endswith(".cso"):
            tmp = out_path + ".tmp.iso"
            _iso.rebuild(iso_src, str(self.working), tmp, progress=iso_cb)
            if progress is not None:
                progress("Compressing to CSO", 0.98)
            _cso.iso_to_cso(tmp, out_path)
            os.remove(tmp)
        else:
            _iso.rebuild(iso_src, str(self.working), out_path, progress=iso_cb)
        if progress is not None:
            progress("Done", 1.0)

    def _build_lazy(self, out_path, progress=None):
        """Build of a lazy project. Files that are not in working/ come from the image. A PAK is
        rebuilt only when one of its entries was edited; its unedited entries are streamed from the
        image (the same bytes the eager build reads from the extracted folder). The rebuilt PAK is
        a temporary file under <project>/_build, removed afterwards."""
        from . import iso as _iso, cso as _cso
        if progress is not None:
            progress("Re-packing edited level archives (.stf)", 0.03)
        self._repack_stfs(progress)
        meta = self._meta_data()
        idx = self.image_index()
        iso_src = meta["iso_path"]
        keep = self.profile.game != "pf1"
        tmpdir = self.root / "_build"
        overrides = {}
        try:
            for i, rel in enumerate(meta.get("paks", [])):
                mount = self.working / (rel + MOUNT_SUFFIX)
                changed = False
                for dp, _d, fs in os.walk(mount):
                    for f in fs:
                        if ".part-" in f:
                            continue
                        r = os.path.relpath(os.path.join(dp, f), self.working).replace("\\", "/")
                        if self.in_image(r) and not self.same_as_image(r):
                            changed = True
                            break
                    if changed:
                        break
                if not changed:
                    continue                # unedited PAK: the image keeps its own bytes
                if progress is not None:
                    progress(f"Repacking {os.path.basename(rel)}", 0.38 + 0.12 * i)
                info = idx["paks"][rel]
                index_src = self.pak_index_source(rel)
                ranges = {name.lower(): (iso_src, info["offset"] + off, size)
                          for name, off, size in _imgindex.pak_entries(_pak.read_index_file(index_src))}

                def fallback(name, _r=ranges):   # case-insensitive, as the extracted folder was
                    return _r.get("/".join(_imgindex._entry_parts(name)).lower())
                out = tmpdir / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                _pak.repack(str(mount), str(index_src), str(out), keep_header=keep, fallback=fallback)
                overrides[rel] = str(out)
            iso_cb = (lambda m, f: progress(m, 0.55 + 0.43 * f)) if progress is not None else None
            if out_path.lower().endswith(".cso"):
                tmp = out_path + ".tmp.iso"
                _iso.rebuild(iso_src, str(self.working), tmp, progress=iso_cb, overrides=overrides)
                if progress is not None:
                    progress("Compressing to CSO", 0.98)
                _cso.iso_to_cso(tmp, out_path)
                os.remove(tmp)
            else:
                _iso.rebuild(iso_src, str(self.working), out_path, progress=iso_cb, overrides=overrides)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        if progress is not None:
            progress("Done", 1.0)
