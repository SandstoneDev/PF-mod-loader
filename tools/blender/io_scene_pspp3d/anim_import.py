"""Import .anp clips as Blender Actions onto a Pursuit Force armature.

Channel index N -> bone at node index N (positional per RE; bones are named bone_<index>).
Each keyframe's quat+trans is the bone's LOCAL (parent-relative) transform (same space as
node+0x80 local-bind). Blender pose_bone.matrix_basis is relative to the bone's rest matrix,
so matrix_basis = rest_local_to_parent^-1 @ anp_local (this is identity at the bind pose).
The rest matrices are trustworthy only because build_armature sets edit_bone.matrix.

Blender 4.4+/5.x layered-Action API: do NOT read action.fcurves (removed). pose_bone.
keyframe_insert handles slot/layer creation. Each clip becomes its own fake-user Action so
all persist (selectable in the Action editor); the first is left active for preview.
"""
import bpy
from mathutils import Matrix, Quaternion, Vector
from _pf import anim as pf_anim


def _anp_local_matrix(quat_xyzw, trans):
    # stored quaternion is (x, y, z, w); Blender's Quaternion wants (w, x, y, z).
    # If animation looks mirrored/inverted, the engine convention may be the conjugate —
    # try Quaternion((w, -x, -y, -z)) as the alternate.
    q = Quaternion((quat_xyzw[3], quat_xyzw[0], quat_xyzw[1], quat_xyzw[2]))
    m = q.to_matrix().to_4x4()
    m.translation = Vector(trans)
    return m


def import_anp(context, arm_obj, data, name, scale=1.0):
    clips = pf_anim.parse(data)
    ad = arm_obj.animation_data_create()
    n_bones = arm_obj.get("pf_bone_count", 0)

    # precompute each bone's inverse rest local-to-parent matrix
    rest_inv = {}
    for idx in range(n_bones):
        pb = arm_obj.pose.bones.get(f"bone_{idx}")
        if pb is None:
            continue
        rl = pb.bone.matrix_local
        if pb.parent:
            rl = pb.parent.bone.matrix_local.inverted() @ rl
        rest_inv[idx] = rl.inverted()
        pb.rotation_mode = "QUATERNION"

    created = []
    for ci, clip in enumerate(clips):
        action = bpy.data.actions.new(f"{name}_clip{ci}")
        action.use_fake_user = True
        ad.action = action
        for chan_idx, ch in enumerate(clip["channels"]):
            inv = rest_inv.get(chan_idx)
            if inv is None:
                continue
            pbone = arm_obj.pose.bones[f"bone_{chan_idx}"]
            for kf in ch["keyframes"]:
                frame = int(round(kf["time"]))
                anp_local = _anp_local_matrix(kf["quat"], [t * scale for t in kf["trans"]])
                pbone.matrix_basis = inv @ anp_local
                pbone.keyframe_insert("location", frame=frame)
                pbone.keyframe_insert("rotation_quaternion", frame=frame)
        created.append(action)

    if created:
        ad.action = created[0]
    return created
