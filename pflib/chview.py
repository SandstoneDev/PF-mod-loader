"""Assemble a .chpsp character into a JSON-friendly view payload for the web 3D viewer.

Uses the same pflib decode as the game logic: chpsp -> skin submeshes (positions already
bbox-scaled into skeleton space, unsigned-u8 UVs) + per-submesh texture decoded via chtex,
encoded as a PNG data URL. Coordinates are left PSP-native (Y-up), which matches three.js's
default Y-up (no axis rotation needed, unlike Blender). Skeleton/animation are a later phase.
"""
import base64
import io

from . import chpsp, skin, chtex


def _png_data_url(w, h, rgba):
    from PIL import Image
    img = Image.frombytes("RGBA", (w, h), bytes(rgba))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def build(data: bytes, model_index: int = 0) -> dict:
    """Return {"submeshes": [{verts, uvs, faces, tex}]} for a .chpsp character.

    verts: [[x,y,z]] (Y-up, scaled), uvs: [[u,v]], faces: [[a,b,c]],
    tex: PNG data URL string or null.
    """
    if not chpsp.is_chpsp(data):
        raise ValueError("not a CHPSP file")
    mb = chpsp.parse_header(data)["model_offsets"][model_index]
    out = []
    tex_cache = {}
    for s in skin.parse_skin(data, mb):
        mr = s.get("matref", 0)
        if mr not in tex_cache:
            t = chtex.decode_submesh_texture(data, mb, mr)
            tex_cache[mr] = _png_data_url(*t) if t else None
        out.append({
            "verts": [v["pos"] for v in s["vertices"]],
            "uvs": [v["uv"] for v in s["vertices"]],
            "faces": s["faces"],
            "tex": tex_cache[mr],
        })
    return {"submeshes": out}
