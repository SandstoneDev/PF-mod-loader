"""pflib.dialogue — dialogue/localization editor model.

RE (EBOOT base 0): subtitle text lives in Data\\Text\\M{n}_{LANG}.dat (loader
sub_4A8D8 @0x4A8D8, getter sub_5F88C @0x5F88C) — a flat indexed string table,
the 5 languages byte-parallel by index. Voice-over audio lives in
Data\\Sounds\\Speech\\m{n}_{lang}.VIB/.VDB (PS-ADPCM; VIB parser sub_1FD0C);
each sample name encodes speaker+line (e.g. EN\\M1\\M1_Chief_02_EN.VAG).

The text-index <-> audio-sample link and the in-game firing order are compiled
into mission code, NOT present in any editable data file. So this tool edits the
per-mission, per-index localized string table (the only safe write target) and
exposes the speech bank (grouped by speaker) as reference playback.
"""
import glob
import os
import re

from . import textdat, bank

LANGS = ["EN", "FR", "GE", "IT", "SP"]
_SPEAKER = re.compile(r"M\d+_([A-Za-z0-9]+)_\d+", re.I)
# spoken-line heuristic: has terminal punctuation / lower-case words, not an all-caps HUD token
_SENT = re.compile(r"[a-zà-ÿ].*[.!?…\"']\s*$")


def list_missions(text_dir):
    """Mission numbers that have a M{n}_EN.dat (sorted)."""
    text_dir = str(text_dir)
    ns = set()
    for f in glob.glob(os.path.join(text_dir, "M*_EN.dat")) + glob.glob(os.path.join(text_dir, "M*_en.dat")):
        m = re.match(r"M(\d+)_[A-Za-z]{2}\.dat$", os.path.basename(f), re.I)
        if m:
            ns.add(int(m.group(1)))
    return sorted(ns)


def _lang_path(text_dir, n, lang):
    for cand in (f"M{n}_{lang}.dat", f"M{n}_{lang.lower()}.dat", f"M{n}_{lang.upper()}.dat"):
        p = os.path.join(str(text_dir), cand)
        if os.path.exists(p):
            return p
    return None


def _is_dialogue(s):
    return bool(s) and len(s) > 6 and bool(_SENT.search(s)) and "\x00" not in s


_COMMON_CACHE = {}

def _common_strings(text_dir):
    """Set of strings shared across many missions = system/UI/front-end text
    (memory-card prompts, "FIRE", "Disk Error"...). The .dat is a big shared
    prefix + a small per-mission dialogue block at the tail; mission dialogue is
    the strings UNIQUE to one mission, so anything appearing in several missions
    is non-dialogue. Cached per text_dir (one scan of all M*_EN.dat)."""
    key = str(text_dir)
    if key in _COMMON_CACHE:
        return _COMMON_CACHE[key]
    from collections import Counter
    miss = list_missions(text_dir)
    cnt = Counter()
    for n in miss:
        p = _lang_path(str(text_dir), n, "EN")
        if not p:
            continue
        try:
            cnt.update(set(textdat.read(open(p, "rb").read())["strings"]))
        except Exception:
            pass
    thr = max(3, len(miss) // 4)          # appears in >= 1/4 of missions -> shared/system
    common = {s for s, c in cnt.items() if c >= thr}
    _COMMON_CACHE[key] = common
    return common


def load_mission(text_dir, n, langs=LANGS):
    """{mission, n, count, langs, rows:[{index, is_dialogue, text:{LANG:str}}]}.
    Rows are every string index (parallel across languages)."""
    text_dir = str(text_dir)
    cols, present = {}, []
    for lg in langs:
        p = _lang_path(text_dir, n, lg)
        if p:
            cols[lg] = textdat.read(open(p, "rb").read())["strings"]
            present.append(lg)
    count = max((len(v) for v in cols.values()), default=0)
    common = _common_strings(text_dir)
    rows = []
    for i in range(count):
        txt = {lg: (cols[lg][i] if i < len(cols.get(lg, [])) else "") for lg in present}
        en = txt.get("EN") or next(iter(txt.values()), "")
        # dialogue = mission-unique, non-empty (system/UI strings are shared across missions)
        is_dlg = bool(en) and en not in common and "\x00" not in en
        rows.append({"index": i, "is_dialogue": is_dlg, "text": txt})
    return {"mission": f"M{n}", "n": n, "count": count, "langs": present, "rows": rows}


def build_lang(text_dir, n, lang, strings):
    """Re-encode one language's M{n}_{LANG}.dat from edited strings (byte-safe;
    offsets rebuilt). Returns (rel_name, bytes) — caller writes via the project."""
    p = _lang_path(text_dir, n, lang)
    name = os.path.basename(p) if p else f"M{n}_{lang}.dat"
    return name, textdat.build(list(strings))


def _bank_base(speech_dir, n, lang):
    for cand in (f"m{n}_{lang.lower()}", f"m{n}_{lang}", f"M{n}_{lang}", f"m{n}_{lang.upper()}"):
        if os.path.exists(os.path.join(str(speech_dir), cand + ".VIB")):
            return os.path.join(str(speech_dir), cand)
    return None


def speech_samples(speech_dir, n, lang):
    """[{sample_index, name, speaker, rate, duration_s}] for a mission's voice bank."""
    base = _bank_base(speech_dir, n, lang)
    if not base:
        return []
    out = []
    for i, s in enumerate(bank.parse_vib(open(base + ".VIB", "rb").read())["samples"]):
        m = _SPEAKER.search(s["name"])
        dur = (s["size"] / 16 * 28 / s["rate"]) if s.get("rate") else 0.0
        out.append({"sample_index": i, "name": s["name"],
                    "speaker": (m.group(1) if m else None),
                    "rate": s["rate"], "duration_s": round(dur, 2)})
    return out


def decode_sample(speech_dir, n, lang, sample_index):
    """Decode one voice sample to WAV bytes (reference playback)."""
    base = _bank_base(speech_dir, n, lang)
    if not base or not os.path.exists(base + ".VDB"):
        raise FileNotFoundError("no speech bank for that mission/language")
    vib = bank.parse_vib(open(base + ".VIB", "rb").read())
    vdb = open(base + ".VDB", "rb").read()
    s = vib["samples"][sample_index]
    return bank.decode_adpcm(vdb[s["offset"]:s["offset"] + s["size"]], s["rate"])
