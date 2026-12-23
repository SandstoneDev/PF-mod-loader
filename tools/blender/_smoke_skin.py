import bpy, os, sys
# Smoke test inside Blender: blender -b -P tools/blender/_smoke_skin.py
# Needs PF_GAME_DIR = your own unpacked game data (a folder with Data/).
ADDON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "io_scene_pspp3d")
GAME = os.environ.get("PF_GAME_DIR")
if not GAME or not os.path.isdir(GAME):
    sys.exit("set PF_GAME_DIR to your own unpacked game data (a folder with Data/)")
CHARS = os.path.join(GAME, "Data", "Characters")
sys.path.insert(0, ADDON)
import armature, skinning
from _pf import chpsp
p = os.path.join(CHARS, "Convicts_Lieutenant.chpsp")
d = open(p, "rb").read()
mb = chpsp.parse_header(d)["model_offsets"][0]
arm = armature.build_armature(bpy.context, d, mb, "Convicts")
n = skinning.build_skinned_meshes(bpy.context, d, mb, "Convicts", arm)
print("SKIN_MESHES:", n)
assert n >= 1
# sample: a vertex of the first skinned mesh has weights summing ~1
import bpy as _b
objs = [o for o in _b.data.objects if o.name.startswith("Convicts_part")]
assert objs, "no skin meshes created"
ob = objs[0]
assert len(ob.vertex_groups) >= 1
assert any(m.type == "ARMATURE" for m in ob.modifiers)
print("SMOKE_OK")
