"""Blender I/O add-on for PSP .pspp3d model files.

Install as a Blender add-on package (zip the io_scene_pspp3d/ directory and
install via Edit > Preferences > Add-ons > Install). Requires the _pf/
sub-package which is a vendored copy of the pure pflib modules (no venv access
needed inside Blender's bundled Python).

Use tools/blender/sync_vendor.py to refresh _pf/ after editing pflib.
"""

bl_info = {
    "name": "PSP .pspp3d Model Format",
    "author": "PF Mod Suite",
    "version": (0, 4, 10),
    "blender": (3, 0, 0),
    "location": "File > Import-Export",
    "description": "Import/Export Pursuit Force PSP .pspp3d model files",
    "category": "Import-Export",
}

import os
import sys
import math
import struct
import bpy
import bpy_extras
from bpy_extras.io_utils import ImportHelper, ExportHelper
from bpy.props import StringProperty, BoolProperty, FloatProperty
from bpy.types import Operator

sys.path.insert(0, os.path.dirname(__file__))     # make _pf importable inside Blender
from _pf import model as pf_model                 # geometry decode (vendored pflib.model)


# ============================================================
# Texture helpers (bpy-specific)
# ============================================================

def _unswizzle(data, w_bytes, h):
    """PSP swizzle: 16-byte x 8-row blocks."""
    if w_bytes < 16 or w_bytes % 16 or h < 8 or h % 8:
        return data
    out = bytearray(len(data))
    bx, by = w_bytes // 16, h // 8
    src = 0
    for j in range(by):
        for i in range(bx):
            for r in range(8):
                dst = (j * 8 + r) * w_bytes + i * 16
                out[dst:dst + 16] = data[src:src + 16]
                src += 16
    return bytes(out)


def _read_palette(d, off, n, palfmt):
    """Read N palette entries."""
    pal = []
    if palfmt == 3:
        for i in range(n):
            r, g, b, a = d[off + i * 4: off + i * 4 + 4]
            pal.append((r / 255, g / 255, b / 255, a / 255))
    else:
        for i in range(n):
            v = struct.unpack_from("<H", d, off + i * 2)[0]
            if palfmt == 0:  # 5650
                r = ((v & 0x1F) << 3) / 255
                g = (((v >> 5) & 0x3F) << 2) / 255
                b = (((v >> 11) & 0x1F) << 3) / 255
                pal.append((r, g, b, 1.0))
            elif palfmt == 1:  # 5551
                r = ((v & 0x1F) << 3) / 255
                g = (((v >> 5) & 0x1F) << 3) / 255
                b = (((v >> 10) & 0x1F) << 3) / 255
                a = 1.0 if (v >> 15) & 1 else 0.0
                pal.append((r, g, b, a))
            elif palfmt == 2:  # 4444
                r = ((v & 0xF) << 4) / 255
                g = (((v >> 4) & 0xF) << 4) / 255
                b = (((v >> 8) & 0xF) << 4) / 255
                a = (((v >> 12) & 0xF) << 4) / 255
                pal.append((r, g, b, a))
            else:
                pal.append((0, 0, 0, 1))
    return pal


def decode_textures(data):
    """Scan blob for embedded GE texture descriptors and decode each to an RGBA pixel list.

    Returns list of (name_suffix, width, height, pixels) where pixels is a flat
    list of floats [r,g,b,a, r,g,b,a, ...] suitable for Blender's Image.pixels.
    """
    results = []
    d = data
    n = len(d)
    u = lambda o: struct.unpack_from("<I", d, o)[0]

    descs = []
    for o in range(0, n - 0x18, 4):
        if u(o + 8) == 0x100 and u(o + 0x10) == 0x107:
            psm = d[o + 6]
            w = struct.unpack_from("<H", d, o)[0]
            h = struct.unpack_from("<H", d, o + 2)[0]
            if psm in (4, 5) and 0 < w <= 1024 and 0 < h <= 1024:
                descs.append(o)

    for i, desc in enumerate(descs):
        try:
            w = struct.unpack_from("<H", d, desc)[0]
            h = struct.unpack_from("<H", d, desc + 2)[0]
            bufw = struct.unpack_from("<H", d, desc + 4)[0] or w
            psm = d[desc + 6]
            ncol = 16 if psm == 4 else 256
            pal_off = desc + 0x14
            pal = _read_palette(d, pal_off, ncol, 3)
            px_off = pal_off + ncol * 4

            pixels = [0.0] * (w * h * 4)
            if psm == 5:  # idx8
                row = bufw
                raw = _unswizzle(d[px_off: px_off + row * h], row, h)
                for y in range(h):
                    for x in range(w):
                        idx = raw[y * row + x] if y * row + x < len(raw) else 0
                        col = pal[idx] if idx < ncol else (0, 0, 0, 0)
                        base = (y * w + x) * 4
                        pixels[base:base + 4] = list(col)
            else:  # idx4
                row = bufw // 2
                raw = _unswizzle(d[px_off: px_off + row * h], row, h)
                for y in range(h):
                    for x in range(w):
                        bi = y * row + x // 2
                        if bi >= len(raw):
                            continue
                        idx = (raw[bi] & 0x0F) if (x & 1) == 0 else (raw[bi] >> 4)
                        col = pal[idx] if idx < ncol else (0, 0, 0, 0)
                        base = (y * w + x) * 4
                        pixels[base:base + 4] = list(col)

            name_suffix = f"tex{i:02d}_{w}x{h}"
            results.append((name_suffix, w, h, pixels))
        except Exception:
            pass

    return results


def make_material(name, image):
    """Create a Blender Principled BSDF material with the given image texture."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 0)

    tex_node = nodes.new("ShaderNodeTexImage")
    tex_node.image = image
    tex_node.location = (-300, 0)

    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (300, 0)

    links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex_node.outputs["Alpha"], bsdf.inputs["Alpha"])
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    try:
        mat.blend_method = "BLEND"          # removed in Blender 4.2+/5.x EEVEE Next
    except (AttributeError, TypeError):
        pass
    return mat


# ============================================================
# Vehicle (.psppve) import: one object per placed part
# ============================================================

def _vehicle_image(d, matref, cache):
    """Blender image of an embedded vehicle texture (None for shared/absent ones)."""
    if matref in cache:
        return cache[matref]
    cache[matref] = None
    try:
        from _pf import chtex as pf_chtex
        t = pf_chtex.decode_submesh_texture(d, 0, matref)
        if t:
            w, h, px = t[0], t[1], bytes(t[2])
            img = bpy.data.images.new("tex_%06x_%dx%d" % (matref & 0xFFFFFF, w, h), width=w, height=h, alpha=True)
            img.pixels = [c / 255.0 for c in px]      # rows top-down; UV V is flipped below
            cache[matref] = img
    except Exception:
        pass
    return cache[matref]


def _color_material(name, rgba):
    mat = bpy.data.materials.new(name=name)
    mat.diffuse_color = tuple(c / 255.0 for c in rgba)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = tuple(c / 255.0 for c in rgba[:3]) + (1.0,)
        bsdf.inputs["Alpha"].default_value = rgba[3] / 255.0
    try:
        mat.blend_method = "BLEND"
    except (AttributeError, TypeError):
        pass
    return mat


def import_vehicle(context, d, filepath, basename, scale=1.0, import_textures=True):
    """Build a .psppve vehicle as the game places it: every drawn node part is an
    object with node-local vertices and the node WORLD matrix (group vertex scale
    included). Parts hang under an empty that mirrors X, because the game's model
    space is left-handed. Returns the number of parts (0 = not a vehicle file)."""
    from mathutils import Matrix
    parts = pf_model.decode_va(d, local=True)
    parts = [m for m in parts if "_world" in m]
    if not parts:
        return 0
    root = bpy.data.objects.new(basename, None)
    root.empty_display_type = "ARROWS"
    root.scale = (-scale, scale, scale)            # left-handed game space -> mirror X
    root["pf_source"] = filepath
    root["pf_vehicle"] = 1
    context.collection.objects.link(root)
    images, mats = {}, {}
    for idx, m in enumerate(parts):
        name = "%s_n%02d_%02d" % (basename, m["_node"], idx)
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in m["verts"]], [], [tuple(f) for f in m["faces"]])
        me.update()
        if m["uvs"]:
            uv = me.uv_layers.new(name="UVMap")
            for loop in me.loops:
                u, v = m["uvs"][loop.vertex_index]
                uv.data[loop.index].uv = (u, 1.0 - v)
        ob = bpy.data.objects.new(name, me)
        w = m["_world"]
        ob.matrix_basis = Matrix([w[0:4], w[4:8], w[8:12], w[12:16]]).transposed()   # row-vector -> Blender
        ob.parent = root
        ob["pf_source"] = filepath
        ob["pf_node"] = m["_node"]
        ob["pf_part"] = idx                         # index in decode_va(local=True): export target
        ob["pf_off"] = m["_off"]
        context.collection.objects.link(ob)
        if import_textures:
            mr = m.get("_matref")
            if mr not in mats:
                img = _vehicle_image(d, mr, images)
                if img is not None:
                    mats[mr] = make_material("%s_mat_%06x" % (basename, (mr or 0) & 0xFFFFFF), img)
                else:
                    rgba = pf_model.material_color(d, 0, mr)
                    mats[mr] = _color_material("%s_col_%06x" % (basename, (mr or 0) & 0xFFFFFF), rgba) if rgba else None
            if mats[mr] is not None:
                me.materials.append(mats[mr])
    return len(parts)


# ============================================================
# Import function
# ============================================================

def import_pspp3d(context, filepath, scale=1.0, import_textures=True, import_armature=True):
    """Read a .pspp3d or .chpsp file and create Blender mesh objects."""
    with open(filepath, "rb") as f:
        d = f.read()

    # Determine model_base for chpsp files
    from _pf import chpsp as pf_chpsp
    model_base = pf_chpsp.parse_header(d)["model_offsets"][0] if pf_chpsp.is_chpsp(d) else 0

    basename = os.path.splitext(os.path.basename(filepath))[0]
    if not pf_chpsp.is_chpsp(d):
        # .psppve vehicle: parts placed by the scene graph (node matrix x group scale)
        _before = set(bpy.context.collection.objects)
        if import_vehicle(context, d, filepath, basename, scale, import_textures):
            for ob in bpy.context.collection.objects:
                if ob not in _before and ob.parent is None:
                    ob.rotation_euler.x += math.radians(90)      # PSP Y-up -> Blender Z-up
            return {"FINISHED"}

    # Decode geometry via vendored pflib.model (returns list of dicts)
    meshes = pf_model.decode(d)

    # Optionally decode embedded textures
    tex_images = []
    if import_textures:
        for name_suffix, w, h, pixels in decode_textures(d):
            img = bpy.data.images.new(name_suffix, width=w, height=h, alpha=True)
            img.pixels = pixels
            tex_images.append(img)

    basename = os.path.splitext(os.path.basename(filepath))[0]
    collection = bpy.context.collection
    _created_before = set(collection.objects)

    # Build armature before mesh loop so meshes can be parented to it. Only .chpsp
    # characters have a skeleton; other files (.pob, .pspp3d) are not parsed as one.
    arm_obj = None
    if import_armature and pf_chpsp.is_chpsp(d):
        from . import armature as armature_mod
        result = armature_mod.build_armature(context, d, model_base, basename, scale)
        if result is not None:
            arm_obj = result

    # For .chpsp characters with a skeleton, attempt skinned-mesh build first.
    # Skinned meshes use vertex groups + Armature modifier from parse_skin data.
    # Texture assignment for skinned meshes is deferred to a future task.
    used_skin = False
    if arm_obj is not None:
        from . import skinning
        _before = set(collection.objects)
        n_skin = skinning.build_skinned_meshes(context, d, model_base, basename, arm_obj, scale)
        used_skin = n_skin > 0
        if used_skin:
            # per-submesh textures (chtex) are assigned inside build_skinned_meshes
            for _obj in collection.objects:
                if _obj not in _before:
                    _obj["pf_source"] = filepath

    if not used_skin:
        # Fallback: heuristic decode path (non-skinned files: weapons, vehicles,
        # or .chpsp with no skin slot). Also assigns textures as materials.
        for idx, m in enumerate(meshes):
            verts, uvs, faces = m["verts"], m["uvs"], m["faces"]

            # Apply scale
            if scale != 1.0:
                verts = [[v[0] * scale, v[1] * scale, v[2] * scale] for v in verts]

            mesh_data = bpy.data.meshes.new(f"{basename}_{idx:02d}")
            mesh_data.from_pydata(verts, [], faces)
            mesh_data.update()

            # UV layer
            if uvs:
                uv_layer = mesh_data.uv_layers.new(name="UVMap")
                for loop in mesh_data.loops:
                    # pf_model.decode returns raw [u, v]; flip V here (PSP -> Blender convention)
                    uv_layer.data[loop.index].uv = (
                        uvs[loop.vertex_index][0],
                        1.0 - uvs[loop.vertex_index][1],
                    )

            obj = bpy.data.objects.new(f"{basename}_{idx:02d}", mesh_data)
            obj["pf_source"] = filepath
            collection.objects.link(obj)

            # Parent mesh to armature if one was built
            if arm_obj is not None:
                obj.parent = arm_obj

            # Assign first texture as material if available
            if tex_images:
                tex_idx = idx if idx < len(tex_images) else 0
                mat = make_material(f"{basename}_{idx:02d}_mat", tex_images[tex_idx])
                obj.data.materials.append(mat)

    # Convert PSP Y-up to Blender Z-up: rotate top-level created objects +90deg about X.
    # (Skinned meshes are parented to the armature, so rotating the armature carries them.)
    for ob in collection.objects:
        if ob not in _created_before and ob.parent is None:
            ob.rotation_euler.x += math.radians(90)

    return {"FINISHED"}


# ============================================================
# Export function
# ============================================================

def export_pspp3d(context, filepath):
    """Re-encode the active mesh object back to .pspp3d using its pf_source.

    A vehicle (.psppve, imported part by part) goes to export_vehicle instead: the
    root empty or any part writes the whole vehicle.

    Note: Blender may reorder vertices after import, so same-count exports are
    most reliable for models imported by this addon without edits to vertex order.
    Changed vertex counts are only supported for single-submesh source models.

    IMPORTANT for .chpsp (skinned) round-trip: import applies two transforms that
    export MUST reverse before re-encoding to file space:
      1. Y-up -> Z-up: a +90deg rotation about X on the top-level object. Reverse =
         take object-local coords (v.co already local, so the rotation is on the object
         transform; bake/undo the -90deg X) i.e. file (x, y, z) = (x, z, -y) of world.
      2. Mesh Y scale (skinning._y_correction Sy): file Y = blender_localY / Sy.
    This handler currently targets the non-skinned in-place path; full .chpsp skinned
    re-encode (with the reversals above + slot[7] relayout) is a future task.
    """
    from _pf import encode as pf_encode
    obj = context.active_object
    if obj is not None and ("pf_part" in obj or "pf_vehicle" in obj):
        return export_vehicle(obj, filepath)
    if obj is None or obj.type != "MESH":
        raise RuntimeError("Select a mesh object to export.")
    src = obj.get("pf_source")
    if not src:
        raise RuntimeError("Object has no pf_source (was it imported by this addon?).")
    with open(src, "rb") as f:
        data = f.read()
    verts = [(v.co.x, v.co.y, v.co.z) for v in obj.data.vertices]
    vmap = pf_encode.build_vertex_map(data)
    # single-submesh contract for changed count; same-count splits per submesh
    submesh_ids = sorted({m["submesh"] for m in vmap})
    if len(verts) == len(vmap):
        groups = {sid: [] for sid in submesh_ids}
        for v, m in zip(verts, vmap):
            groups[m["submesh"]].append(v)
        submeshes = [groups[sid] for sid in submesh_ids]
    elif len(submesh_ids) <= 1:
        submeshes = [verts]
    else:
        raise RuntimeError(
            "Vertex count changed (%d -> %d), but this model has %d submeshes: only a "
            "single-submesh model can change its vertex count. Move vertices without adding "
            "or deleting them." % (len(vmap), len(verts), len(submesh_ids)))
    out = pf_encode.reencode(data, submeshes)
    with open(filepath, "wb") as f:
        f.write(out)


def export_vehicle(obj, filepath):
    """Write a vehicle imported by import_vehicle back to .psppve.

    `obj` is the vehicle root empty or any of its parts; all parts under that root
    are written, each into its own submesh vertices. A part's vertices go back to
    its node space through the part's current placement under the root and the
    inverse node matrix (group scale included), so moving, rotating or scaling a
    part object is kept too. Vertex counts must stay as imported."""
    from _pf import encode as pf_encode
    root = obj if "pf_vehicle" in obj else obj.parent
    if root is None or "pf_vehicle" not in root:
        raise RuntimeError("Part '%s' is no longer parented to its vehicle root empty; "
                           "parent it back (or re-import) before exporting." % obj.name)
    src = root.get("pf_source")
    if not src or not os.path.isfile(src):
        raise RuntimeError("Vehicle source file not found: %s" % src)
    with open(src, "rb") as f:
        data = f.read()
    parts = {}
    for ob in root.children:
        if ob.type != "MESH" or "pf_part" not in ob:
            continue
        idx = int(ob["pf_part"])
        if idx in parts:
            raise RuntimeError("Objects '%s' and '%s' are the same vehicle part (a duplicate?); "
                               "keep one of them." % (parts[idx]["name"], ob.name))
        m = ob.matrix_parent_inverse @ ob.matrix_basis          # placement in vehicle space
        parts[idx] = {"name": ob.name, "node": int(ob.get("pf_node", -1)), "off": int(ob.get("pf_off", -1)),
                      "verts": [tuple(v.co) for v in ob.data.vertices],
                      "matrix": [c for row in m.transposed() for c in row]}   # Blender -> row-vector
        if parts[idx]["node"] < 0:
            del parts[idx]["node"]
        if parts[idx]["off"] < 0:
            del parts[idx]["off"]
    if not parts:
        raise RuntimeError("No vehicle parts under '%s'." % root.name)
    try:
        out = pf_encode.reencode_vehicle(data, parts)
    except ValueError as e:
        raise RuntimeError(str(e))
    with open(filepath, "wb") as f:
        f.write(out)
    return len(parts)


# ============================================================
# Operators
# ============================================================

class ImportPSPP3D(Operator, ImportHelper):
    """Import a PSP .pspp3d model file."""
    bl_idname = "import_scene.pspp3d"
    bl_label = "Import PSPP3D"
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".pspp3d"
    filter_glob: StringProperty(default="*.pspp3d;*.chpsp;*.psppve", options={"HIDDEN"})

    scale: FloatProperty(
        name="Scale",
        description="Scale factor applied to all vertex positions",
        default=1.0,
        min=0.001,
        max=1000.0,
    )
    import_textures: BoolProperty(
        name="Import Textures",
        description="Decode and import embedded textures",
        default=True,
    )
    import_armature: BoolProperty(
        name="Import Armature",
        description="Build a skeleton (armature) for .chpsp characters",
        default=True,
    )

    def execute(self, context):
        return import_pspp3d(
            context,
            self.filepath,
            scale=self.scale,
            import_textures=self.import_textures,
            import_armature=self.import_armature,
        )


class ExportPSPP3D(Operator, ExportHelper):
    """Export selected objects as PSP .pspp3d model file."""
    bl_idname = "export_scene.pspp3d"
    bl_label = "Export PSPP3D"
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".pspp3d"
    filter_glob: StringProperty(default="*.pspp3d;*.psppve", options={"HIDDEN"})
    check_extension = None           # keep the source's extension (.psppve for vehicles)

    @staticmethod
    def _source_ext(context):
        ob = context.active_object
        src = ob.get("pf_source") if ob is not None else None
        ext = os.path.splitext(src)[1].lower() if src else ""
        return ext if ext in (".pspp3d", ".psppve") else ".pspp3d"

    def invoke(self, context, _event):
        if not self.filepath:
            ob = context.active_object
            src = ob.get("pf_source") if ob is not None else None
            base = os.path.splitext(os.path.basename(src))[0] + "_edit" if src else "Untitled"
            blend = context.blend_data.filepath
            self.filepath = os.path.join(os.path.dirname(blend), base) if blend else base
            self.filepath += self._source_ext(context)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        if not os.path.splitext(self.filepath)[1]:
            self.filepath += self._source_ext(context)
        try:
            export_pspp3d(context, self.filepath)
            self.report({"INFO"}, f"Exported {self.filepath}")
            return {"FINISHED"}
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}


class ImportPFAnim(Operator, ImportHelper):
    """Import a Pursuit Force .anp animation onto the active armature."""
    bl_idname = "import_scene.pf_anp"
    bl_label = "Import Pursuit Force animation (.anp)"
    bl_options = {"REGISTER", "UNDO"}
    filename_ext = ".anp"
    filter_glob: StringProperty(default="*.anp", options={"HIDDEN"})

    def execute(self, context):
        from . import anim_import
        arm = context.active_object
        if not arm or arm.type != "ARMATURE" or "pf_bone_ids" not in arm:
            self.report({"ERROR"}, "Select a Pursuit Force armature first.")
            return {"CANCELLED"}
        with open(self.filepath, "rb") as fp:
            d = fp.read()
        import os
        actions = anim_import.import_anp(context, arm, d,
                                         os.path.splitext(os.path.basename(self.filepath))[0])
        self.report({"INFO"}, f"Imported {len(actions)} clip(s) as actions.")
        return {"FINISHED"}


# ============================================================
# Menus
# ============================================================

def menu_func_import(self, context):
    self.layout.operator(ImportPSPP3D.bl_idname, text="PSP Model (.pspp3d)")


def menu_func_export(self, context):
    self.layout.operator(ExportPSPP3D.bl_idname, text="PSP Model (.pspp3d)")


def menu_func_import_anp(self, context):
    self.layout.operator(ImportPFAnim.bl_idname, text="Pursuit Force animation (.anp)")


# ============================================================
# Registration
# ============================================================

classes = [ImportPSPP3D, ExportPSPP3D, ImportPFAnim]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import_anp)


def unregister():
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import_anp)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
