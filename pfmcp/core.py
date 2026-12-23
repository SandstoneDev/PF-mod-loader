import io
from pflib.project import Project
from pflib import texture, script, tweaks, model

STATE = {"project": None}

def _proj():
    p = STATE["project"]
    if p is None:
        raise RuntimeError("no project open — call pf_open first")
    return p

def _node_json(n):
    return {"name": n.name, "values": dict(n.values),
            "children": [_node_json(c) for c in n.children]}

def pf_open(image, projdir):
    """Open a game ISO/CSO into a project dir (auto-unpacks ALL.PAK)."""
    STATE["project"] = Project.open(image, projdir)
    return {"ok": True, "projdir": projdir, "file_count": len(STATE["project"].list_files())}

def pf_list():
    """List editable asset files in the open project."""
    return _proj().list_files()

def pf_read_text(rel):
    """Read a file: .inp -> parsed tree json; utf-8 text -> text; else hex preview (first 512 bytes)."""
    data = _proj().wpath(rel).read_bytes()
    low = rel.lower()
    if low.endswith((".inp", ".txt")):
        try:
            return {"type": "inp", "root": _node_json(script.parse(data))}
        except Exception:
            pass
    try:
        return {"type": "text", "text": data.decode("utf-8")}
    except Exception:
        return {"type": "hex", "text": data[:512].hex(" ")}

def pf_decode_model(rel):
    """Decode a .pspp3d/.psppve into meshes (verts/faces/uvs)."""
    return {"meshes": model.decode(_proj().wpath(rel).read_bytes())}

def pf_decode_texture(rel, out_png):
    """Decode a .pspptx (or first embedded texture in .psppve/.pspp3d) to a PNG file; returns the path."""
    from PIL import Image
    data = _proj().wpath(rel).read_bytes()
    if rel.lower().endswith(".pspptx"):
        texture.decode_pspptx(data).save(out_png)
    else:
        embs = texture.decode_embedded(data)
        if not embs:
            raise ValueError("no embedded textures in " + rel)
        _, w, h, rgba = embs[0]
        Image.frombytes("RGBA", (w, h), rgba).save(out_png)
    return out_png

def pf_replace(rel, src_path):
    """Replace a file in the project with the bytes of src_path."""
    with open(src_path, "rb") as f:
        _proj().replace_file(rel, f.read())
    return {"ok": True, "rel": rel}

def pf_tweak(key, value):
    """Set a GameData.inp value (e.g. Generate_Traffic=false)."""
    tweaks.set_value(_proj(), key, value)
    return {"ok": True, "key": key, "value": value}

def pf_apply_preset(name):
    """Apply a named tweak preset."""
    tweaks.apply_preset(_proj(), name)
    return {"ok": True, "preset": name}

def pf_list_presets():
    """List available tweak presets."""
    return tweaks.list_presets()

def pf_restore(rel):
    """Restore one file from the pristine backup."""
    _proj().restore(rel)
    return {"ok": True, "rel": rel}

def pf_restore_all():
    """Restore the whole project to pristine."""
    _proj().restore_all()
    return {"ok": True}

def pf_build(out):
    """Build a modded image (ISO or CSO by extension) from the current edits."""
    _proj().build(out)
    return {"ok": True, "out": out}


def pf_decode_anim(path: str) -> dict:
    """Parse a .anp file and return clip/channel/keyframe summary."""
    from pflib.anim import parse
    data = open(path, "rb").read()
    clips = parse(data)
    return {"clip_count": len(clips),
            "clips": [{"duration": c["duration"], "channel_count": c["channel_count"],
                       "keyframes_per_channel": [len(ch["keyframes"]) for ch in c["channels"]]}
                      for c in clips]}


def pf_decode_rig(path: str, model_index: int = 0) -> dict:
    """Parse a .chpsp/.pspp3d skeleton and return bones (id, parent, world translation)."""
    from pflib.rig import parse_skeleton
    from pflib import chpsp
    data = open(path, "rb").read()
    model_base = 0
    if chpsp.is_chpsp(data):
        header = chpsp.parse_header(data)
        if not header["model_offsets"]:
            return {"bone_count": 0, "bones": []}
        model_base = header["model_offsets"][model_index]
    bones = parse_skeleton(data, model_base)
    return {"bone_count": len(bones),
            "bones": [{"id": b["id"], "parent": b["parent_index"],
                       "pos": [round(b["matrix_world"][i], 4) for i in (12, 13, 14)]}
                      for b in bones]}
