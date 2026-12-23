"""Build a Blender armature from a Pursuit Force skeleton (pflib.rig output).

CRITICAL: bones are placed via edit_bone.matrix (the FULL bind matrix), NOT head/tail.
Setting only head/tail makes Blender reconstruct the bone orientation from the
head->tail direction (roll 0), discarding the real bind orientation — which then makes
pose.bone.matrix_local wrong and corrupts both skinning rest and .anp animation. Setting
.matrix preserves the exact bind rotation+translation, so rest_local_to_parent equals the
.anp reference frame and animation maps correctly.
"""
import bpy
from mathutils import Matrix, Vector
from _pf import rig as pf_rig


def _mat(file16):
    """PF row-major 4x4 (translation in elems 12,13,14) -> Blender Matrix.
    PF stores translation in the LAST ROW (row-vector convention); Blender uses the last
    COLUMN (column-vector). Build from rows then transpose."""
    rows = [file16[0:4], file16[4:8], file16[8:12], file16[12:16]]
    return Matrix(rows).transposed()


def build_armature(context, data, model_base, name, scale=1.0):
    bones = pf_rig.parse_skeleton(data, model_base)
    if not bones:
        return None
    arm_data = bpy.data.armatures.new(f"{name}_arm")
    arm_obj = bpy.data.objects.new(f"{name}_arm", arm_data)
    context.collection.objects.link(arm_obj)
    context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    # full bind matrices (armature space); scale only the translation to match the mesh verts
    mats = []
    for b in bones:
        m = _mat(b["matrix_world"])
        m.translation = m.translation * scale
        mats.append(m)

    children = {i: [] for i in range(len(bones))}
    for i, b in enumerate(bones):
        if b["parent_index"] >= 0:
            children[b["parent_index"]].append(i)

    # create bones with a temporary unit length so .matrix can be assigned, then parent
    eb = []
    for i in range(len(bones)):
        bone = arm_data.edit_bones.new(f"bone_{i}")
        bone.head = (0.0, 0.0, 0.0)
        bone.tail = (0.0, 1.0, 0.0)
        eb.append(bone)
    for i, b in enumerate(bones):
        if b["parent_index"] >= 0:
            eb[i].parent = eb[b["parent_index"]]

    # assign the real bind matrix (preserves orientation+roll), then set a small display length
    for i in range(len(bones)):
        eb[i].matrix = mats[i]
        if children[i]:
            d = (mats[children[i][0]].to_translation() - mats[i].to_translation()).length
            eb[i].length = max(0.01, min(d, 0.15)) if d > 1e-5 else 0.05
        else:
            eb[i].length = 0.05

    bpy.ops.object.mode_set(mode="OBJECT")
    arm_obj["pf_bone_ids"] = [b["id"] for b in bones]       # metadata only (not used for mapping)
    arm_obj["pf_bone_count"] = len(bones)
    return arm_obj
