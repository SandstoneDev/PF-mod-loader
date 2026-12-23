import bpy, os, sys
# Smoke test inside Blender: blender -b -P tools/blender/_smoke_armature.py
# Needs PF_GAME_DIR = your own unpacked game data (a folder with Data/).
ADDON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "io_scene_pspp3d")
GAME = os.environ.get("PF_GAME_DIR")
if not GAME or not os.path.isdir(GAME):
    sys.exit("set PF_GAME_DIR to your own unpacked game data (a folder with Data/)")
CHARS = os.path.join(GAME, "Data", "Characters")
sys.path.insert(0, ADDON)
import armature
from _pf import chpsp
p = os.path.join(CHARS, "Convicts_Lieutenant.chpsp")
d = open(p, "rb").read()
mb = chpsp.parse_header(d)["model_offsets"][0]
obj = armature.build_armature(bpy.context, d, mb, "Convicts")
print("BONES:", len(obj.data.bones))
assert len(obj.data.bones) == 21
print("SMOKE_OK")
