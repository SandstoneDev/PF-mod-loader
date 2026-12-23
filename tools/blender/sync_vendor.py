"""Copy canonical pflib pure modules into the Blender addon's _pf/ vendor dir.
Run after editing any pflib module the addon depends on. (Blender's bundled
Python cannot import the pf-mod-suite venv, so the addon ships its own copies.)"""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent      # pf-mod-suite/
PFLIB = ROOT / "pflib"
VENDOR = Path(__file__).resolve().parent / "io_scene_pspp3d" / "_pf"
MODULES = ["model", "fp16", "anim", "chpsp", "rig", "skin", "encode", "chtex"]

def main():
    VENDOR.mkdir(parents=True, exist_ok=True)
    (VENDOR / "__init__.py").write_text("", encoding="utf-8")
    for m in MODULES:
        shutil.copyfile(PFLIB / f"{m}.py", VENDOR / f"{m}.py")
        print(f"synced {m}.py")

if __name__ == "__main__":
    main()
