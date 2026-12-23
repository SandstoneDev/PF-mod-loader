from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PFLIB = ROOT / "pflib"
VENDOR = ROOT / "tools" / "blender" / "io_scene_pspp3d" / "_pf"
MODULES = ["model", "fp16", "anim", "chpsp", "rig", "skin", "encode", "chtex"]

def test_vendor_matches_pflib():
    for m in MODULES:
        src = (PFLIB / f"{m}.py").read_text(encoding="utf-8")
        ven = (VENDOR / f"{m}.py").read_text(encoding="utf-8")
        assert src == ven, f"vendored _pf/{m}.py drifted from pflib/{m}.py — run tools/blender/sync_vendor.py"
