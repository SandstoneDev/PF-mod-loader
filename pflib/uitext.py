"""pflib.uitext — menu/HUD localization string-table grid.

Same Data/Text/<PREFIX>_<LANG>.dat string-table format as dialogue (loader
sub_4A8D8 @0x4A8D8): the 5 languages (EN/FR/GE/IT/SP) are byte-parallel by index.
Where dialogue.py is the per-mission, voice-linked view of M*_ files, uitext is
the generic id x language grid over ALL prefixes (FEC_/FE_/CS_/G<n>_/M<n>_).
Edit-in-place only: a file's string count is immutable so languages stay aligned
by id.
"""
import glob
import os
import re

from . import textdat

LANGS = ["EN", "FR", "GE", "IT", "SP"]
_NAME = re.compile(r"^(.+)_(EN|FR|GE|IT|SP)\.dat$", re.I)
_CAT_ORDER = {"Frontend Common": 0, "Frontend": 1, "Case Select": 2,
              "Gang / game-mode": 3}


def group(names):
    """{prefix: {LANG: filename}} for every <PREFIX>_<LANG>.dat basename in names.
    LANG key is uppercased; the filename is kept verbatim. Non-matching ignored."""
    out = {}
    for n in names:
        b = os.path.basename(str(n).replace("\\", "/"))
        m = _NAME.match(b)
        if not m:
            continue
        out.setdefault(m.group(1), {})[m.group(2).upper()] = b
    return out


def category(prefix):
    if prefix == "FEC":
        return "Frontend Common"
    if prefix == "FE":
        return "Frontend"
    if prefix == "CS":
        return "Case Select"
    if re.match(r"^G\d+$", prefix):
        return "Gang / game-mode"
    m = re.match(r"^M(\d+)$", prefix)
    if m:
        return "Mission " + m.group(1)
    return "Other"


def sort_key(prefix):
    cat = category(prefix)
    if cat.startswith("Mission"):
        return (5, int(prefix[1:]), prefix)
    m = re.match(r"^[A-Za-z]+(\d+)$", prefix)
    num = int(m.group(1)) if m else 0
    return (_CAT_ORDER.get(cat, 4), num, prefix)


def _names(text_dir):
    return [os.path.basename(p) for p in glob.glob(os.path.join(str(text_dir), "*.dat"))]


def _read(text_dir, name):
    with open(os.path.join(str(text_dir), name), "rb") as f:
        return textdat.read(f.read())["strings"]


def list_groups(text_dir):
    """[{prefix, category, langs:[present in LANG order], count}] sorted by sort_key.
    count = string count of the group's EN file (fallback: first present lang)."""
    g = group(_names(text_dir))
    out = []
    for prefix in sorted(g, key=sort_key):
        langs = [l for l in LANGS if l in g[prefix]]
        ref = g[prefix].get("EN") or g[prefix][langs[0]]
        try:
            count = len(_read(text_dir, ref))
        except Exception:
            count = 0
        out.append({"prefix": prefix, "category": category(prefix),
                    "langs": langs, "count": count})
    return out


def load_grid(text_dir, prefix):
    """{prefix, category, langs, rels:{LANG:name}, counts:{LANG:n}, rows} for one
    group. rows length = max count across present langs; a cell is the string or
    None when that lang has fewer strings than the row index. Raises KeyError if
    the prefix has no files."""
    files = group(_names(text_dir)).get(prefix)
    if not files:
        raise KeyError(prefix)
    langs = [l for l in LANGS if l in files]
    cols = {l: _read(text_dir, files[l]) for l in langs}
    counts = {l: len(cols[l]) for l in langs}
    n = max(counts.values()) if counts else 0
    rows = [[cols[l][i] if i < counts[l] else None for l in langs] for i in range(n)]
    return {"prefix": prefix, "category": category(prefix), "langs": langs,
            "rels": dict(files), "counts": counts, "rows": rows}


def build_lang(text_dir, prefix, lang, strings):
    """(filename, bytes) for one language's rebuilt .dat. Rejects a string-count
    change (keeps id alignment across languages). Raises KeyError if the file is
    absent, ValueError on count mismatch."""
    lang = lang.upper()
    files = group(_names(text_dir)).get(prefix) or {}
    name = files.get(lang)
    if not name:
        raise KeyError("%s_%s" % (prefix, lang))
    orig = _read(text_dir, name)
    if len(strings) != len(orig):
        raise ValueError("count mismatch: %d != %d" % (len(strings), len(orig)))
    return name, textdat.build([str(s) for s in strings])
