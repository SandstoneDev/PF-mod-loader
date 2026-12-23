"""
pflib.textgrid - id x language string grid over a whole project, for both games.

  PF1  Data/Text/<PREFIX>_<LANG>.dat (Latin-1, pflib.textdat); groups by prefix (pflib.uitext).
  PFEJ <dir>/<Name>_<LANG>.datpsp (UTF-16, pflib.datpsp) in MAIN.PAK: data_psp/Text (Common,
       Frontend, Game, Weapons), data_psp/Chains/ActN/Text, data_psp/Missions/<M>/Text
       (Mission<N>, Mission<N>_FE). A group is one directory + name; its language files are
       parallel by string id. Europe has 11 languages, the USA AM (English)/FR/SP.

API (the codec is chosen from the project's GameProfile.text_codec):
  list_groups(project)                     [{key, name, dir, category, langs, count}]
  load_grid(project, key)                  {key, name, dir, category, langs, rels, counts, rows}
  build_lang(project, key, lang, strings)  (rel, bytes); string count is locked per file
  save_lang(project, key, lang, strings)   rel (written into working/)
  font_charset(project)                    characters the game can draw (PFEJ fonts + original text) or None
  missing_chars(strings, charset)          characters of `strings` the fonts lack
  export_rows(project, keys=None) / import_rows(project, rows)   flat rows for TSV round trips
Unchanged strings give the original bytes (datpsp keeps its pooling mode and tail).
"""
import json
import os
import re
from struct import error as struct_error

from . import datpsp as _datpsp, pspfnt as _pspfnt, stf as _stf, textdat as _textdat, uitext as _uitext

STF_MOUNT = ".stf__unpacked/"
FONT_CACHE = "font-charset.json"
_CONTROL = set("\n\r\t")


def codec(project):
    return getattr(project.profile, "text_codec", "textdat")


def _langs_order(project):
    return list(getattr(project.profile, "text_langs", ()) or ())


def _sorted_langs(project, present):
    order = _langs_order(project)
    return [l for l in order if l in present] + sorted(l for l in present if l not in order)


# ----------------------------- PFEJ -----------------------------
def _pfej_files(project):
    """{key: {LANG: rel}} for every .datpsp in the data PAK (not in mounted STF folders)."""
    mount = project.profile.data_pak_mount
    out = {}
    for rel in project.list_files():
        low = rel.lower()
        if not low.endswith(".datpsp") or STF_MOUNT in low or mount not in low:
            continue
        nl = _datpsp.lang_of(rel)
        if not nl:
            continue
        d = rel.rsplit("/", 1)[0]
        out.setdefault(d + "/" + nl[0], {})[nl[1]] = rel
    return out


def _logical_dir(project, d):
    low = d.lower()
    m = project.profile.data_pak_mount
    i = low.rfind(m)
    return d[i + len(m):] if i >= 0 else d


def category(dir_logical):
    parts = dir_logical.replace("\\", "/").strip("/").split("/")
    low = [p.lower() for p in parts]
    if len(low) >= 3 and low[-3] == "missions":
        return ("Multiplayer " if low[-2].startswith("mp") else "Mission ") + parts[-2]
    if len(low) >= 3 and low[-3] == "chains":
        return "Chains " + parts[-2]
    return "Common"


def _cat_order(cat):
    if cat == "Common":
        return 0
    if cat.startswith("Chains"):
        return 1
    if cat.startswith("Mission"):
        return 2
    return 3


def _natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def _read_strings(project, rel):
    data = project.read_bytes(rel)
    if codec(project) == "datpsp":
        return _datpsp.read(data)["strings"]
    return _textdat.read(data)["strings"]


def _pf1_text_dir(project):
    for rel in project.list_files():
        low = rel.lower()
        if low.endswith(".dat") and "/data/text/" in "/" + low and STF_MOUNT not in low:
            return rel.rsplit("/", 1)[0]
    return None


def _pf1_files(project):
    td = _pf1_text_dir(project)
    if not td:
        return {}
    g = _uitext.group(os.listdir(project.wpath(td)))
    return {prefix: {l: td + "/" + n for l, n in langs.items()} for prefix, langs in g.items()}


def _files(project):
    return _pfej_files(project) if codec(project) == "datpsp" else _pf1_files(project)


def _describe(project, key):
    if codec(project) == "datpsp":
        d, name = key.rsplit("/", 1)
        ld = _logical_dir(project, d)
        return name, ld, category(ld)
    return key, None, _uitext.category(key)


def list_groups(project):
    files = _files(project)
    out = []
    for key, langs in files.items():
        name, d, cat = _describe(project, key)
        present = _sorted_langs(project, langs)
        ref = langs.get("EN") or langs.get("AM") or langs[present[0]]
        try:
            count = len(_read_strings(project, ref))
        except (OSError, ValueError):
            count = 0
        out.append({"key": key, "name": name, "dir": d, "category": cat, "langs": present, "count": count})
    if codec(project) == "datpsp":
        out.sort(key=lambda g: (_cat_order(g["category"]), _natural(g["category"]), _natural(g["name"])))
    else:
        out.sort(key=lambda g: _uitext.sort_key(g["key"]))
    return out


def _group(project, key):
    files = _files(project).get(key)
    if not files:
        raise KeyError(key)
    return files


def load_grid(project, key):
    """rows[i][j] = string i of language langs[j], None when that file has fewer strings."""
    files = _group(project, key)
    langs = _sorted_langs(project, files)
    cols = {l: _read_strings(project, files[l]) for l in langs}
    counts = {l: len(cols[l]) for l in langs}
    n = max(counts.values()) if counts else 0
    rows = [[cols[l][i] if i < counts[l] else None for l in langs] for i in range(n)]
    name, d, cat = _describe(project, key)
    return {"key": key, "name": name, "dir": d, "category": cat, "codec": codec(project), "langs": langs,
            "rels": {l: files[l] for l in langs}, "counts": counts, "rows": rows}


def build_lang(project, key, lang, strings):
    """(rel, new bytes) of one language file; raises KeyError (no file) or ValueError (count, encoding)."""
    files = _group(project, key)
    lang = str(lang).upper()
    rel = files.get(lang)
    if not rel:
        raise KeyError("%s_%s" % (key, lang))
    orig = project.wpath(rel).read_bytes()
    strings = ["" if s is None else str(s) for s in strings]
    if codec(project) == "datpsp":
        return rel, _datpsp.rebuild(orig, strings)
    cur = _textdat.read(orig)
    if len(strings) != len(cur["strings"]):
        raise ValueError("count mismatch: %d != %d" % (len(strings), len(cur["strings"])))
    if strings == cur["strings"]:
        return rel, orig
    try:
        return rel, _textdat.build(strings, cur["version"], cur["flags"])
    except UnicodeEncodeError as e:
        raise ValueError("PF1 text is Latin-1: %s" % e)


def save_lang(project, key, lang, strings):
    rel, data = build_lang(project, key, lang, strings)
    if project.wpath(rel).read_bytes() != data:
        project.replace_file(rel, data)
    return rel


# ----------------------------- fonts -----------------------------
def _font_sources(project):
    """[(label, bytes)] of the PFEJ fonts: mounted StaticData folder first, else the STF itself."""
    out = []
    for rel in project.list_files():
        low = rel.lower()
        if low.endswith(".pspfnt") and STF_MOUNT in low:
            out.append((rel.rsplit("/", 1)[-1], project.read_bytes(rel)))
    if out:
        return out
    for rel in project.list_files():
        low = rel.lower()
        if low.endswith("staticdata.stf") and STF_MOUNT not in low:
            payload = _stf._payload(project.read_bytes(rel))
            for m in _stf._list_payload(payload):
                if m["name"].lower().endswith(".pspfnt"):
                    out.append((m["name"].replace("\\", "/").rsplit("/", 1)[-1],
                                payload[m["offset"]:m["offset"] + m["size"]]))
    return out


def _original_text_chars(project):
    """Characters of the original (pristine) string tables: the space and the button-icon codes
    (e.g. U+00B5/U+00B6 in the sniper hints) are drawn although no font maps them."""
    out = set()
    for langs in _pfej_files(project).values():
        for rel in langs.values():
            try:
                for s in _datpsp.read(project.read_bytes(rel, pristine=True))["strings"]:
                    out.update(s)
            except (OSError, ValueError):
                continue
    return out


def font_charset(project):
    """{'chars': str, 'fonts': {name: glyph count}, 'from_text': str} for PFEJ, None for PF1 or when no
    font is found. chars = what at least one game font maps + every character of the original string
    tables (from_text: those the fonts do not map, e.g. space and button icons). Cached in
    <project>/font-charset.json."""
    if codec(project) != "datpsp":
        return None
    cache = project.root / FONT_CACHE
    try:
        return json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    chars, fonts = None, {}
    for label, data in _font_sources(project):
        try:
            cov = set(_pspfnt.coverage(data))
        except (ValueError, IndexError, struct_error):
            continue
        fonts[label] = len(cov)
        chars = cov if chars is None else chars | cov
    if chars is None:
        return None
    extra = (_original_text_chars(project) | {" "}) - chars - _CONTROL
    out = {"chars": "".join(sorted(chars | extra)), "fonts": fonts, "from_text": "".join(sorted(extra))}
    try:
        cache.write_text(json.dumps(out), encoding="utf-8")
    except OSError:
        pass
    return out


def missing_chars(strings, charset):
    """Sorted characters of `strings` that are not in `charset` (control characters ignored)."""
    if charset is None:
        return []
    have = set(charset if isinstance(charset, str) else charset.get("chars", ""))
    miss = set()
    for s in strings:
        if s:
            miss.update(c for c in s if c not in have and c not in _CONTROL)
    return sorted(miss)


# ----------------------------- flat rows (TSV) -----------------------------
def export_rows(project, keys=None):
    """[(key, id, lang, text)] for every string of the selected groups."""
    out = []
    for g in list_groups(project):
        if keys and g["key"] not in keys:
            continue
        grid = load_grid(project, g["key"])
        for i, row in enumerate(grid["rows"]):
            for lang, s in zip(grid["langs"], row):
                if s is not None:
                    out.append((g["key"], i, lang, s))
    return out


def import_rows(project, rows):
    """Apply (key, id, lang, text) rows; returns the list of rewritten rels. Unknown keys/langs raise."""
    edits = {}
    for key, i, lang, text in rows:
        edits.setdefault((key, str(lang).upper()), {})[int(i)] = text
    written = []
    for (key, lang), by_id in sorted(edits.items()):
        grid = load_grid(project, key)
        if lang not in grid["langs"]:
            raise KeyError("%s_%s" % (key, lang))
        j = grid["langs"].index(lang)
        strings = [row[j] for row in grid["rows"][:grid["counts"][lang]]]
        for i, text in by_id.items():
            if not 0 <= i < len(strings):
                raise ValueError("%s_%s: id %d out of range (0..%d)" % (key, lang, i, len(strings) - 1))
            strings[i] = text
        rel, data = build_lang(project, key, lang, strings)
        if project.wpath(rel).read_bytes() != data:
            project.replace_file(rel, data)
            written.append(rel)
    return written


def escape_tsv(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\r", "\\r").replace("\n", "\\n")


def unescape_tsv(s):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            out.append({"t": "\t", "r": "\r", "n": "\n", "\\": "\\"}.get(n, "\\" + n))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)
