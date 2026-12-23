"""Decode-sweep self-test: run every pflib decoder over all real game files,
report ok/fail counts + sample errors. Catches regressions/edge-case bugs.

Usage: python sweep_formats.py [GAME_DIR]
GAME_DIR (or $PF_GAME_DIR) is your own unpacked game data, a folder with Data/."""
import sys, os, glob, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PF_GAME_DIR")
if not ROOT or not os.path.isdir(ROOT):
    sys.exit("usage: python sweep_formats.py GAME_DIR  (or set PF_GAME_DIR)")
CAP = 250  # max files per format

from pflib import texture, model, chview, particle, datstats, fnt, stf, chunk, vehicles


def files(pat):
    return glob.glob(os.path.join(ROOT, "**", pat), recursive=True)[:CAP]


def sweep(name, pattern, fn):
    fs = files(pattern)
    ok = fail = 0
    errs = []
    for f in fs:
        try:
            with open(f, "rb") as fh:
                fn(fh.read(), f)
            ok += 1
        except Exception as e:
            fail += 1
            if len(errs) < 4:
                errs.append(f"{os.path.basename(f)}: {type(e).__name__}: {e}")
    status = "OK" if fail == 0 else "FAIL"
    print(f"[{status}] {name:14} {ok}/{ok+fail} ok" + (("  ! " + " | ".join(errs)) if errs else ""))


sweep("pspptx", "*.pspptx", lambda d, f: texture.decode_pspptx(d))
sweep("psppve", "*.psppve", lambda d, f: model.decode(d))
sweep("pspp3d", "*.pspp3d", lambda d, f: model.decode(d))
sweep("pob", "*.pob", lambda d, f: model.decode(d))
sweep("pspl3d", "*.pspl3d", lambda d, f: model.decode(d))
sweep("chpsp", "*.chpsp", lambda d, f: chview.build(d))
sweep("pspppprt", "*.pspppprt", lambda d, f: particle.parse(d))
sweep("fnt", "*.fnt", lambda d, f: (fnt.decode_atlas(d), fnt.glyphs(d)))
sweep("stf", "*.stf", lambda d, f: stf.list_files(d))
sweep("pspptb", "*.pspptb", lambda d, f: [texture.bundle_decode(d, e["index"]) for e in texture.bundle_entries(d)])
sweep("pspchunk", "*.pspchunk", lambda d, f: chunk.decode(d))
sweep("dat", "*.dat", lambda d, f: datstats.parse(d, f) if datstats.detect(f) else None)
print("sweep done")
