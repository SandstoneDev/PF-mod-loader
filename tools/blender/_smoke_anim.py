import bpy, os, sys
# Smoke test inside Blender: blender -b -P tools/blender/_smoke_anim.py
# Needs PF_GAME_DIR = your own unpacked game data (a folder with Data/).
ADDON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "io_scene_pspp3d")
GAME = os.environ.get("PF_GAME_DIR")
if not GAME or not os.path.isdir(GAME):
    sys.exit("set PF_GAME_DIR to your own unpacked game data (a folder with Data/)")
CHARS = os.path.join(GAME, "Data", "Characters")
sys.path.insert(0, ADDON)
import armature, anim_import
from _pf import chpsp
chp = os.path.join(CHARS, "Convicts_Lieutenant.chpsp")
anp = os.path.join(CHARS, "Convicts_Lieutenant.anp")
d = open(chp, "rb").read()
mb = chpsp.parse_header(d)["model_offsets"][0]
arm = armature.build_armature(bpy.context, d, mb, "Convicts")
bpy.context.view_layer.objects.active = arm
actions = anim_import.import_anp(bpy.context, arm, open(anp, "rb").read(), "Convicts")
print("ACTIONS:", len(actions))
assert len(actions) >= 1
assert arm.animation_data and arm.animation_data.action
assert len(arm.animation_data.action.fcurves) > 0
print("SMOKE_OK")
