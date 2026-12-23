"""pflib.charhub — Character hub: anim<->skeleton linkage + three.js-ready
skinned mesh / animation builders.

Linkage rule (RE-confirmed): a .anp is playable on a .chpsp iff the .anp's
maximum clip channel count <= the character's bone count. Channel index i maps
positionally to skeleton bone list-index i. Bone census: 21 bones (62 chars),
22 (Agent), 26 (Yakuza_Boss). Anim time is in frames; engine runs ~30 fps.

Skinning conventions (mirror tools/blender/io_scene_pspp3d):
  * PF mat4 are row-major / row-vector -> caller transposes for three.js.
  * rig matrix_local = parent-relative bind (three.js Bone local);
    rig matrix_world = world bind (invert -> THREE.Skeleton boneInverse).
  * skin weights already carry GLOBAL bone list-indices, <=4, normalized.
  * anim sample = (quat xyzw, trans xyz), no scale; absolute local transform.
"""
import base64
import glob
import io
import os

from . import anim as _anim, chpsp as _chpsp, rig as _rig, skin as _skin, chtex as _chtex

FPS = 30.0
_META_CACHE = {}


def _anp_meta(path):
    """(clip_count, max_channel_count) for an .anp, cached."""
    if path in _META_CACHE:
        return _META_CACHE[path]
    cc = mx = 0
    try:
        clips = _anim.parse(open(path, "rb").read())
        cc = len(clips)
        mx = max((c.get("channel_count", 0) for c in clips), default=0)
    except Exception:
        pass
    _META_CACHE[path] = (cc, mx)
    return cc, mx


# --- AUTHORITATIVE char->anim binding (RE'd from EBOOT, base 0) ---
# AnimGroups (off_1DA920->off_1DA8D8): shared 21-bone humanoid pool (+ orphan Freeway05).
# Every character uses this pool. Vehicle-part anims live in Data\Vehicles\Animation
# (channel_count==1) and are NEVER offered on a character (not in the Characters dir).
ANIMGROUP_FILES = [
    "Male1_OnFoot", "Male1_Weapons", "Male1_Platform", "Male1_Extra", "Male1_Jump",
    "Male1_SportsCar", "Male1_SaloonCar", "Male1_Bike", "Male1_Truck", "Male1_SUV",
    "Male1_Jeep", "Male1_Helicopter", "Male1_Bus", "Male1_Limo", "Male1_ConvictsBossBus",
    "Male1_Freeway05",
]
# BossGroups (off_1DA9E0): boss-specific .anp, bound 1:1 to the boss .chpsp.
BOSSGROUP_FILES = {
    "Mafia_Boss": ["Mafia_Boss"], "Mafia_Lieutenant": ["Mafia_Lieutenant"],
    "Military_Boss": ["Military_Boss"], "Military_Lieutenant": ["Military_Lieutenant"],
    "Vixens_Boss": ["Vixens_Boss"], "Vixens_Lieutenant": ["Vixens_Lieutenant"],
    "Killer66_Boss": ["Killer66_Boss"], "Killer66_Lieutenant": ["Killer66_Lieutenant"],
    "Convicts_Boss": ["Convicts_Boss", "Convicts_Boss_Ball"],
    "Convicts_Lieutenant": ["Convicts_Lieutenant"],
}
# character .chpsp stem -> its BossGroup key (Killer66<->Yakuza alias).
CHAR_TO_BOSSGROUP = {
    "Mafia_Boss": "Mafia_Boss", "Mafia_Lieutenant": "Mafia_Lieutenant",
    "Military_Boss": "Military_Boss", "Military_Lieutenant": "Military_Lieutenant",
    "Vixen_Boss": "Vixens_Boss", "Vixen_Lieutenant": "Vixens_Lieutenant",
    "Yakuza_Boss": "Killer66_Boss", "Yakuza_Lieutenant": "Killer66_Lieutenant",
    "Convicts_Boss": "Convicts_Boss", "Convicts_Lieutenant": "Convicts_Lieutenant",
}


def compatible_anims(chars_dir, name, bone_count=None):
    """Authoritative .anp allow-list for a character, mirroring the engine's
    name-based binding (NOT a channel-count guess):

      * the shared humanoid Male1_* pool (every character uses it), plus
      * the character's own BossGroup files iff it is a boss/lieutenant.

    Boss-specific files are flagged exact and listed first. Vehicle-part anims
    (Data\\Vehicles\\Animation) are never included. Returns
    [{name, clip_count, max_channels, exact, category}].
    """
    chars_dir = str(chars_dir)
    allow = []
    grp = CHAR_TO_BOSSGROUP.get(name)
    if grp:
        for stem in BOSSGROUP_FILES[grp]:
            allow.append((stem, True, "boss"))
    for stem in ANIMGROUP_FILES:
        allow.append((stem, False, "humanoid_shared"))
    out = []
    for stem, exact, cat in allow:
        ap = os.path.join(chars_dir, stem + ".anp")
        if not os.path.exists(ap):
            continue
        cc, mx = _anp_meta(ap)
        out.append({"name": stem, "clip_count": cc, "max_channels": mx,
                    "exact": exact, "category": cat})
    return out


def anim_clips(anp_data, bone_count=None):
    """Clip metadata for an .anp: [{index, channel_count, duration_frames,
    duration_seconds, playable}]. playable = channel_count <= bone_count."""
    clips = _anim.parse(anp_data)
    out = []
    for i, c in enumerate(clips):
        chn = c.get("channel_count", 0)
        dur = c.get("duration", 0.0)
        out.append({"index": i, "channel_count": chn,
                    "duration_frames": dur, "duration_seconds": dur / FPS,
                    "playable": (bone_count is None or chn <= bone_count)})
    return out


def anim_tracks(anp_data, clip_index, fps=FPS):
    """Per-bone keyframe tracks for one clip, three.js-ready.

    {fps, duration_frames, duration_seconds, channel_count,
     tracks:[{bone_index, times[s], positions[xyz*], quaternions[xyzw*]}]}.
    Channel i -> bone list-index i (positional).
    """
    clips = _anim.parse(anp_data)
    if not (0 <= clip_index < len(clips)):
        raise IndexError("clip out of range")
    clip = clips[clip_index]
    tracks = []
    for i, ch in enumerate(clip["channels"]):
        times, pos, quat = [], [], []
        for kf in ch["keyframes"]:
            times.append(kf["time"] / fps)
            t = kf["trans"]; q = kf["quat"]
            pos += [t[0], t[1], t[2]]
            quat += [q[0], q[1], q[2], q[3]]   # xyzw == three.js order
        tracks.append({"bone_index": i, "times": times,
                       "positions": pos, "quaternions": quat})
    dur = clip.get("duration", 0.0)
    return {"fps": fps, "duration_frames": dur, "duration_seconds": dur / fps,
            "channel_count": clip.get("channel_count", 0), "tracks": tracks}


def _png_data_url(w, h, rgba):
    from PIL import Image
    img = Image.frombytes("RGBA", (w, h), bytes(rgba))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def bones_payload(data, model_base):
    """Skeleton as [{index, parent_index, matrix_local, matrix_world}] (row-major)."""
    out = []
    for i, b in enumerate(_rig.parse_skeleton(data, model_base)):
        out.append({"index": i, "parent_index": b["parent_index"],
                    "matrix_local": b["matrix_local"], "matrix_world": b["matrix_world"]})
    return out


def textures(data, model=0):
    """Distinct embedded textures of a .chpsp model: [{matref, width, height, png}]."""
    if not _chpsp.is_chpsp(data):
        raise ValueError("not a CHPSP file")
    mb = _chpsp.parse_header(data)["model_offsets"][model]
    seen, out = set(), []
    for s in _skin.parse_skin(data, mb):
        mr = s.get("matref", 0)
        if mr in seen:
            continue
        t = _chtex.decode_submesh_texture(data, mb, mr)
        if not t:
            continue
        seen.add(mr)
        out.append({"matref": mr, "width": t[0], "height": t[1], "png": _png_data_url(*t)})
    return out


def skinned(data, model=0):
    """three.js SkinnedMesh payload for a .chpsp model slot.

    {fps, bones, submeshes:[{matref, positions, uvs, indices,
                             skinIndex, skinWeight, tex}]}.
    positions: skeleton space; uvs: 0..1; skinIndex/Weight: 4/vertex
    (global bone list-index, normalized); tex: PNG data URL or null.
    """
    if not _chpsp.is_chpsp(data):
        raise ValueError("not a CHPSP file")
    mb = _chpsp.parse_header(data)["model_offsets"][model]
    tex_cache = {}
    subs = []
    for s in _skin.parse_skin(data, mb):
        mr = s.get("matref", 0)
        if mr not in tex_cache:
            t = _chtex.decode_submesh_texture(data, mb, mr)
            tex_cache[mr] = _png_data_url(*t) if t else None
        positions, uvs, si, sw = [], [], [], []
        for v in s["vertices"]:
            p = v["pos"]; uv = v["uv"]
            positions += [p[0], p[1], p[2]]
            uvs += [uv[0], uv[1]]
            w = sorted(v.get("weights") or [], key=lambda x: -x[1])[:4]
            tot = sum(x[1] for x in w) or 1.0
            for k in range(4):
                if k < len(w):
                    si.append(int(w[k][0])); sw.append(w[k][1] / tot)
                else:
                    si.append(0); sw.append(0.0)
        subs.append({"matref": mr, "positions": positions, "uvs": uvs,
                     "indices": [i for f in s["faces"] for i in f],
                     "skinIndex": si, "skinWeight": sw, "tex": tex_cache[mr]})
    return {"fps": FPS, "bones": bones_payload(data, mb), "submeshes": subs}
