"""
pflib.imgindex - index of a game image: where every project file lives inside the ISO.

A project shows the files of the ISO and, for each PAK of the profile, the PAK entries under
'<pak>__unpacked/'. ISO9660 files are contiguous, and PAK entries are plain byte ranges of the
PAK, so every project file is one byte range (absolute offset, size) of the ISO. The index
holds these ranges; nothing is extracted to build it (only directory records and PAK indexes
are read, a few MB).

    build(iso_path, paks, progress=None) -> dict      read the image
    save(path, index) / load(path) -> dict | None
    image_key(path) -> [abs path, size, mtime_ns]     cache key of the source image
    copy_out(iso_path, items, progress, cancel)       stream ranges to files (extraction engine)

Index dict:
    format      INDEX_FORMAT
    files       {rel: [offset, size]}    every file the project shows, plus the PAK files themselves
    containers  [pak rel, ...]           PAK files (as in the ISO); hidden in the tree, not exported
    paks        {pak rel: {"offset", "size", "index_size"}}

Names follow what the eager open wrote to disk: ISO names without ';1', PAK entry names split on
'/' and '\\' with '', '.', '..' and segments containing ':' dropped (pflib.pak._dst); for a name
listed twice the later directory entry wins.
"""
import json
import os
import queue
import struct
import threading

from . import pak as _pak

INDEX_FORMAT = "pf-image-index 1"
SECTOR = 2048
CHUNK = 1 << 20
MOUNT_SUFFIX = "__unpacked"


class Cancelled(Exception):
    """copy_out stopped because cancel was set; files finished before stay, no partial file is left."""


def image_key(path):
    st = os.stat(path)
    return [os.path.abspath(path), st.st_size, st.st_mtime_ns]


def _iso_files(iso_path):
    """{rel: [offset, size]} of every ISO file (rel without leading '/' and ';version')."""
    import pycdlib
    iso = pycdlib.PyCdlib()
    iso.open(iso_path)
    try:
        out = {}
        for dirname, _dirs, files in iso.walk(iso_path="/"):
            for f in files:
                full = dirname.rstrip("/") + "/" + f
                rec = iso.get_record(iso_path=full)
                rel = full.split(";")[0].lstrip("/")
                out[rel] = [rec.extent_location() * SECTOR, rec.data_length]
        return out
    finally:
        iso.close()


def _entry_parts(name):
    return [s for s in name.replace("\\", "/").split("/") if s not in ("", ".", "..") and ":" not in s]


def pak_entries(index_bytes):
    """[(name parts joined by '/', offset, size)] of a PAK index; a name listed twice keeps the later
    directory entry (as pflib.pak.unpack). Names with nothing usable left are skipped.
    Names that differ only in case were one file on the Windows disk the eager open wrote to: the
    entry written last (offset order) gave the bytes, the one written first the name. Kept so."""
    ents = _pak.read_index(index_bytes)
    last = {}
    for i, e in enumerate(ents):
        parts = _entry_parts(e["name"])
        if parts:
            last["/".join(parts)] = i
    groups = {}
    for name, i in last.items():
        groups.setdefault(name.lower(), []).append((ents[i]["offset"], i, name))
    out = []
    for g in groups.values():
        g.sort()
        i = g[-1][1]
        out.append((g[0][2], ents[i]["offset"], ents[i]["size"]))
    return out


def build(iso_path, paks, progress=None, strict=True):
    """Index of an ISO for a profile whose PAKs are `paks` (ISO paths, any case).
    strict=False: a PAK whose index cannot be read stays a plain file (reason in index['errors'])."""
    if progress is not None:
        progress("Reading the image directory", 0.0)
    files = _iso_files(iso_path)
    lower = {rel.lower(): rel for rel in files}
    containers, pak_info, errors = [], {}, []
    with open(iso_path, "rb") as f:
        for i, prel in enumerate(paks):
            rel = lower.get(prel.lower())
            if rel is None:
                continue
            off, size = files[rel]
            if progress is not None:
                progress("Reading the index of %s" % rel.rsplit("/", 1)[-1], 0.2 + 0.8 * i / max(1, len(paks)))
            f.seek(off)
            try:
                idx = _pak._read_index_fp(f)
                if len(idx) > size:
                    raise ValueError("PAK index truncated")
                entries = pak_entries(idx)
                for name, eoff, esize in entries:
                    if eoff + esize > size:
                        raise ValueError("entry %s runs past the end of the PAK" % name)
            except (ValueError, AssertionError, IndexError, struct.error) as e:
                if strict:
                    raise ValueError("%s: %s" % (rel, e)) from e
                errors.append("%s: %s" % (rel, e))
                continue
            for name, eoff, esize in entries:
                files[rel + MOUNT_SUFFIX + "/" + name] = [off + eoff, esize]
            containers.append(rel)
            pak_info[rel] = {"offset": off, "size": size, "index_size": len(idx)}
    return {"format": INDEX_FORMAT, "files": files, "containers": containers, "paks": pak_info,
            "errors": errors}


def save(path, index):
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(index, fh, separators=(",", ":"))
    os.replace(tmp, path)


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            idx = json.load(fh)
    except (OSError, ValueError):
        return None
    return idx if isinstance(idx, dict) and idx.get("format") == INDEX_FORMAT else None


def read_range(iso_path, offset, size):
    with open(iso_path, "rb") as f:
        f.seek(offset)
        data = f.read(size)
    if len(data) != size:
        raise EOFError("image truncated at %d" % offset)
    return data


def _publish(tmp, dst):
    """Move a finished temporary file to dst unless dst exists already (an edit made meanwhile, or
    the same file extracted by another thread, wins): never overwrites. True when dst was written."""
    try:
        if os.name == "nt":
            os.rename(tmp, dst)             # fails when dst exists
            return True
        try:
            os.link(tmp, dst)               # fails when dst exists
        except FileExistsError:
            raise
        except OSError:
            if os.path.exists(dst):
                raise FileExistsError(dst)
            os.replace(tmp, dst)
            return True
        os.remove(tmp)
        return True
    except FileExistsError:
        os.remove(tmp)
        return False


def _writer(q, errors, mtime_ns=None):
    """Writer thread of copy_out: ('open', dsts) / ('data', bytes) / ('close', None) / None (stop)."""
    outs, tmps, dsts = [], [], []
    try:
        while True:
            item = q.get()
            if item is None:
                return
            kind, val = item
            if errors:
                continue                      # drain after an error; copy_out raises it
            if kind == "open":
                dsts = val
                tmps = ["%s.part-%d-%d" % (d, os.getpid(), threading.get_ident()) for d in dsts]
                outs = [open(t, "wb") for t in tmps]
            elif kind == "data":
                for o in outs:
                    o.write(val)
            elif kind == "close":
                for o in outs:
                    o.close()
                for t, d in zip(tmps, dsts):
                    if _publish(t, d) and mtime_ns is not None:
                        os.utime(d, ns=(mtime_ns, mtime_ns))
                outs, tmps, dsts = [], [], []
            elif kind == "abort":
                for o in outs:
                    o.close()
                for t in tmps:
                    try:
                        os.remove(t)
                    except OSError:
                        pass
                outs, tmps, dsts = [], [], []
    except BaseException as e:            # noqa: BLE001 - reported to the reader thread
        errors.append(e)
        for o in outs:
            try:
                o.close()
            except OSError:
                pass
        for t in tmps:
            try:
                os.remove(t)
            except OSError:
                pass


def copy_out(iso_path, items, progress=None, cancel=None, label="Extracting", mtime_ns=None):
    """Stream byte ranges of the image to files.

    items: [(offset, size, [dst path, ...], display name)]. Ranges are read once in offset order
    (sequential on a hard disk) and each is written to all its destinations by a writer thread, so
    reading and writing overlap. A file is written as '<dst>.part' and renamed when complete: an
    interrupted run never leaves a half file under the real name. Returns the bytes copied.
    progress(msg, frac) by bytes; cancel: threading.Event-like (is_set()) checked between chunks.
    mtime_ns: modification time given to every file written (a lazy project uses the image's, so an
    unedited extracted file is recognised by size and time without reading it).
    """
    items = sorted(items, key=lambda it: it[0])
    total = sum(it[1] for it in items) or 1
    done = 0
    made = set()
    q = queue.Queue(maxsize=8)
    errors = []
    th = threading.Thread(target=_writer, args=(q, errors, mtime_ns), daemon=True)
    th.start()
    last_pct = -1
    try:
        with open(iso_path, "rb") as f:
            pos = None
            for n, (off, size, dsts, name) in enumerate(items):
                if errors:
                    break
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                for d in dsts:
                    parent = os.path.dirname(d)
                    if parent not in made:
                        os.makedirs(parent, exist_ok=True)
                        made.add(parent)
                q.put(("open", list(dsts)))
                if pos != off:
                    f.seek(off)
                left = size
                while left > 0:
                    if cancel is not None and cancel.is_set():
                        q.put(("abort", None))
                        raise Cancelled()
                    b = f.read(min(CHUNK, left))
                    if not b:
                        q.put(("abort", None))
                        raise EOFError("image truncated at %d (%s)" % (off + size - left, name))
                    q.put(("data", b))
                    left -= len(b)
                    done += len(b)
                    if progress is not None:
                        pct = int(1000 * done / total)
                        if pct != last_pct:
                            last_pct = pct
                            progress("%s %s (%d/%d)" % (label, name, n + 1, len(items)), done / total)
                q.put(("close", None))
                pos = off + size
                if progress is not None and size == 0:
                    progress("%s %s (%d/%d)" % (label, name, n + 1, len(items)), done / total)
    finally:
        q.put(("abort", None))            # no-op after a completed file; drops a half-written one
        q.put(None)
        th.join()
    if errors:
        raise errors[0]
    return done
