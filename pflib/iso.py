import contextlib, os, io, pycdlib
import pycdlib.pycdlib as _pyc


def _iso_paths(iso):
    """Yield (full_iso_path_with_version, clean_path_without_version) for every file."""
    for dirname, dirlist, filelist in iso.walk(iso_path="/"):
        for f in filelist:
            full = dirname.rstrip("/") + "/" + f
            yield full, full.split(";")[0]


def extract(iso_path, out_dir, progress=None):
    """Extract all files from an ISO9660 image to out_dir.

    Returns a list of relative paths for every file written. `progress(msg, frac)`
    (frac 0..1) is called per file when supplied.
    """
    iso = pycdlib.PyCdlib()
    iso.open(iso_path)
    written = []
    paths = list(_iso_paths(iso))
    total = len(paths) or 1
    for i, (full, clean) in enumerate(paths):
        rel = clean.lstrip("/")
        if progress is not None:
            progress(f"Extracting {os.path.basename(rel)} ({i + 1}/{total})", (i + 1) / total)
        dst = os.path.join(out_dir, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as fp:
            iso.get_file_from_iso_fp(fp, iso_path=full)
        written.append(rel)
    iso.close()
    return written


CHUNK = 1 << 20


def _same_content(iso, full, wf, size):
    """True when the ISO file `full` equals the working file `wf` (both `size` bytes); streamed."""
    with iso.open_file_from_iso(iso_path=full) as a, open(wf, "rb") as b:
        left = size
        while left > 0:
            n = min(CHUNK, left)
            x, y = a.read(n), b.read(n)
            if x != y or not x:
                return False
            left -= len(x)
    return True


def rebuild(orig_iso, working_dir, out_iso, progress=None, overrides=None):
    """Copy orig_iso to out_iso, replacing any files that differ in working_dir.

    overrides: {rel: path} - take these files from `path` instead of working_dir (a lazy project
    builds a changed PAK outside working/).

    Only modified files are replaced; unmodified files and the overall ISO
    structure (boot records, padding, PSP-specific layout) are preserved.
    Nothing is loaded whole: sizes are compared first, equal sizes are compared as
    a stream, and replaced files are handed to pycdlib as open file objects that
    are closed after the image is written.
    """
    iso = pycdlib.PyCdlib()
    iso.open(orig_iso)
    # The PSP game ISO is non-conformant: it carries lowercase / long filenames
    # (e.g. MusicPSP.pak, audiocodec.prx, *.pmf) that pycdlib tolerates on open
    # but rejects on add_fp via its A-Z/0-9/_ "d1" check. We re-add the SAME
    # verbatim names, so neutralize that char check for the duration of rebuild
    # (interchange level 3 already permits the lengths). Restored in finally.
    _orig_check = _pyc._check_d1_characters
    _pyc._check_d1_characters = lambda *_a, **_k: None
    # ExitStack closes the working files last, even when iso.close() raises
    with contextlib.ExitStack() as files_open:
        try:
            files = list(_iso_paths(iso))
            total = len(files) or 1
            for i, (full, clean) in enumerate(files):
                rel = clean.lstrip("/")
                if progress is not None and (i % 4 == 0 or i == total - 1):
                    progress(f"Checking {os.path.basename(rel)} ({i + 1}/{total})", 0.5 * (i + 1) / total)
                wf = (overrides or {}).get(rel) or os.path.join(working_dir, *rel.split("/"))
                if not os.path.isfile(wf):
                    continue
                size = os.path.getsize(wf)
                if size == iso.get_record(iso_path=full).data_length and _same_content(iso, full, wf, size):
                    continue
                fp = files_open.enter_context(open(wf, "rb"))
                iso.rm_file(iso_path=full)
                iso.add_fp(fp, size, full)
            if progress is not None:
                progress("Writing ISO image (this can take a minute)...", 0.55)
            iso.write(out_iso)
            if progress is not None:
                progress("ISO written", 1.0)
        finally:
            _pyc._check_d1_characters = _orig_check
            iso.close()
