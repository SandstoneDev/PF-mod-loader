"""Build skinned Blender meshes (vertex groups + Armature modifier + per-submesh texture).

pflib.skin applies the per-container bbox position scale (uniform), so vertices are already
in skeleton space (no stretch). UVs are unsigned u8/128. Each submesh carries a `matref`
that pflib.chtex resolves to its own texture (body atlas vs head/hair).

The game splits the body into many submeshes only to satisfy the PSP GPU's 8-bone-per-draw
limit (NOT semantic body parts). Blender has no such limit, so we MERGE all submeshes that
share a texture (matref) into ONE object -> a clean "body" + "head" instead of fragments.
Y-up -> Z-up axis fix is applied at import level.
"""
import bpy
from collections import defaultdict
from _pf import skin as pf_skin
from _pf import chtex as pf_chtex


def _make_tex_material(name, w, h, rgba):
    """Principled material from RGBA bytes (top-left origin); rows flipped for Blender's
    bottom-left image origin (skinning keeps UV v -> 1-v)."""
    img = bpy.data.images.new(name, w, h, alpha=True)
    px = [0.0] * (w * h * 4)
    for y in range(h):
        ro = y * w * 4
        wo = (h - 1 - y) * w * 4
        for i in range(w * 4):
            px[wo + i] = rgba[ro + i] / 255.0
    try:
        img.pixels.foreach_set(px)
    except Exception:
        img.pixels[:] = px
    img.pack()
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    if bsdf:
        nt.links.new(bsdf.inputs["Base Color"], tex.outputs["Color"])
        if "Alpha" in bsdf.inputs:
            nt.links.new(bsdf.inputs["Alpha"], tex.outputs["Alpha"])
    return mat


def build_skinned_meshes(context, data, model_base, name, arm_obj, scale=1.0):
    # group submeshes by texture (matref): merge GPU 8-bone partitions into one object
    by_mat = defaultdict(list)
    for sub in pf_skin.parse_skin(data, model_base):
        by_mat[sub.get("matref", 0)].append(sub)

    created = 0
    for gi, (matref, subs) in enumerate(by_mat.items()):
        verts, uvs, faces, vweights = [], [], [], []
        for sub in subs:
            base = len(verts)
            for v in sub["vertices"]:
                verts.append((v["pos"][0] * scale, v["pos"][1] * scale, v["pos"][2] * scale))
                uvs.append(v["uv"])
                vweights.append(v["weights"])
            for f in sub["faces"]:
                faces.append([f[0] + base, f[1] + base, f[2] + base])
        if not verts:
            continue
        me = bpy.data.meshes.new(f"{name}_part{gi}")
        me.from_pydata(verts, [], faces)
        me.update()
        if any(uvs) and me.loops:
            uvl = me.uv_layers.new(name="UVMap")
            for loop in me.loops:
                u, v = uvs[loop.vertex_index]
                uvl.data[loop.index].uv = (u, 1.0 - v)
        ob = bpy.data.objects.new(f"{name}_part{gi}", me)
        context.collection.objects.link(ob)
        vg = {}
        for vi, w in enumerate(vweights):
            for bone, wt in w:
                gname = f"bone_{bone}"
                g = vg.get(gname) or ob.vertex_groups.get(gname) or ob.vertex_groups.new(name=gname)
                vg[gname] = g
                g.add([vi], wt, "REPLACE")
        ob.parent = arm_obj
        mod = ob.modifiers.new("Armature", "ARMATURE")
        mod.object = arm_obj
        tex = pf_chtex.decode_submesh_texture(data, model_base, matref)
        if tex:
            ob.data.materials.append(_make_tex_material(f"{name}_tex_{matref:08x}", *tex))
        created += 1
    return created
