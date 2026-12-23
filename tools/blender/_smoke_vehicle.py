import bpy, os, sys, tempfile
# Smoke test inside Blender: blender -b -P tools/blender/_smoke_vehicle.py
# Needs PF_GAME_DIR = your own unpacked game data (a folder with Data/).
ADDON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "io_scene_pspp3d")
GAME = os.environ.get("PF_GAME_DIR")
if not GAME or not os.path.isdir(GAME):
    sys.exit("set PF_GAME_DIR to your own unpacked game data (a folder with Data/)")
sys.path.insert(0, os.path.dirname(ADDON))
import io_scene_pspp3d as addon
from mathutils import Vector
for name, length in (("CivBoat", 6.0), ("CivSaloon", 4.7), ("PoliceHeli", 13.0)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = os.path.join(GAME, "Data", "Vehicles", name + ".psppve")
    addon.import_pspp3d(bpy.context, path)
    bpy.context.view_layer.update()
    parts = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    pts = [o.matrix_world @ Vector(c) for o in parts for c in o.bound_box]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    size = [round(hi[i] - lo[i], 2) for i in range(3)]
    print(name, "parts", len(parts), "size xyz", size)
    assert len(parts) > 10
    assert size[1] > length * 0.95             # Y-up -> Z-up: the length is now along Blender Y
    assert hi[2] > 0.5 and lo[2] > -1.0        # stands on the ground (Z up)
    # unedited export of the whole vehicle (from any part) gives the source bytes back
    bpy.context.view_layer.objects.active = parts[0]
    out = os.path.join(tempfile.mkdtemp(), name + ".psppve")
    addon.export_pspp3d(bpy.context, out)
    assert open(out, "rb").read() == open(path, "rb").read(), "export changed an unedited vehicle"
print("SMOKE_OK")
