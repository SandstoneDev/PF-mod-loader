import io, os, subprocess, sys, threading, mimetypes, math
# Windows registry often maps .js -> text/plain, which makes browsers refuse
# <script type="module">. Force a valid JS MIME so StaticFiles serves modules.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pflib.project import Project, MOUNT_SUFFIX
from pflib import texture, script
from pflib import tweaks as _tweaks, model as _model
from pflib import bank as _bank, audio as _audio, particle as _particle, datstats as _datstats, stf as _stf, fnt as _fnt
from pflib import vehicles as _vehicles, chunk as _chunk, pob as _pob, eva as _eva, msp as _msp, textdat as _textdat, uitext as _uitext
from pflib import pph as _pph, charhub as _charhub, chtex as _chtex, dialogue as _dialogue, weapons as _weapons
from pflib import charcollision as _charcoll, mission as _mission
import base64
from pftrainer.trainer import Trainer
from pftrainer.client import PPSSPPClient

app = FastAPI(title="PF Mod Tool")

@app.middleware("http")
async def _no_store(request, call_next):
    # Local dev tool: never let the browser cache UI assets. Prevents stale
    # app.js / wrong-MIME copies from sticking across reloads.
    resp = await call_next(request)
    resp.headers["Cache-Control"] = "no-store"
    return resp

STATE = {"project": None}
STATE.setdefault("trainer", None)
PROGRESS = {"pct": 0, "msg": "idle", "busy": False, "error": None, "cancellable": False}

# Remember the last-opened project so the UI survives a page reload AND a
# server restart (uvicorn --reload drops in-memory STATE on every code edit).
_LAST_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".pf_last_project")

def _remember(projdir: str) -> None:
    if not projdir or "pytest" in projdir.lower():
        return                         # don't let test projects clobber the real last-project
    try:
        with open(_LAST_FILE, "w", encoding="utf-8") as fh:
            fh.write(projdir or "")
    except Exception:
        pass

def _restore_last() -> None:
    if STATE["project"] is not None:
        return
    try:
        with open(_LAST_FILE, encoding="utf-8") as fh:
            projdir = fh.read().strip()
        if projdir and os.path.isdir(projdir):
            STATE["project"] = Project.open_existing(projdir)
            print(f"[startup] restored project {projdir}", flush=True)
    except Exception as e:
        print(f"[startup] no project restored ({e})", flush=True)

_NO_PROJECT = JSONResponse(status_code=409, content={"error": "no project open"})


def _clean(o):
    """Replace NaN/Inf floats with 0.0 so the result is JSON-serializable
    (some cooked meshes have degenerate UVs that decode to NaN)."""
    if isinstance(o, float):
        return o if math.isfinite(o) else 0.0
    if isinstance(o, list):
        return [_clean(x) for x in o]
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    return o

class OpenReq(BaseModel):
    image: str; projdir: str = ""
class RelReq(BaseModel):
    rel: str
class BuildReq(BaseModel):
    out: str


def _run_dialog(kind):
    # Run the native dialog in a subprocess (tkinter from a request thread is
    # unreliable). topmost + lift + focus_force pulls it in front of the browser.
    picker = {
        "file": "p=fd.askopenfilename(parent=r, title='Select game image (ISO / CSO)',"
                " filetypes=[('PSP image','*.iso *.cso'),('All files','*.*')])",
        "kit": "p=fd.askopenfilename(parent=r, title='Select the mod runtime kit (kit.json or .zip)',"
               " filetypes=[('Mod runtime kit','kit.json *.zip'),('All files','*.*')])",
    }.get(kind, "p=fd.askdirectory(parent=r, title='Select export / project folder', mustexist=False)")
    code = (
        "import tkinter as t, tkinter.filedialog as fd\n"
        "r=t.Tk()\n"
        "r.attributes('-topmost', True)\n"
        "r.withdraw(); r.update()\n"
        "r.lift(); r.focus_force()\n"
        + picker + "\n"
        "r.destroy()\n"
        "print(p or '')\n"
    )
    try:
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300)
        return out.stdout.strip()
    except Exception:
        return ""


@app.get("/pick-file")
def pick_file():
    return {"path": _run_dialog("file")}


@app.get("/pick-folder")
def pick_folder():
    return {"path": _run_dialog("folder")}


@app.get("/pick-kit")
def pick_kit():
    """File dialog for the downloaded mod runtime kit (kit.json or the .zip)."""
    return {"path": _run_dialog("kit")}


@app.post("/open")
def open_image(r: OpenReq):
    if PROGRESS["busy"]:
        return JSONResponse(status_code=409, content={"error": "busy"})
    image = r.image
    projdir = r.projdir.strip() or (os.path.splitext(image)[0] + "_pfwork")
    PROGRESS.update(pct=0, msg="Starting", busy=True, error=None, cancellable=False, cancelled=False)
    print(f"[open] image   = {image}\n[open] projdir = {projdir}", flush=True)
    def _cb(m, f):
        PROGRESS.update(msg=m, pct=int(f * 100))
        print(f"[open] {int(f * 100):3d}%  {m}", flush=True)
    def work():
        try:
            # index only: the tree shows at once, files are extracted when an editor opens them,
            # everything only on "Export data" (/export)
            STATE["project"] = Project.open(image, projdir, progress=_cb, lazy=True)
            _remember(projdir)
            PROGRESS.update(msg="Done", pct=100, busy=False, projdir=projdir)
            print("[open] done", flush=True)
        except Exception as e:
            PROGRESS.update(error=str(e), msg="Error", busy=False)
            import traceback; traceback.print_exc()
    threading.Thread(target=work, daemon=True).start()
    return {"started": True}


class FolderReq(BaseModel):
    projdir: str

@app.post("/open-folder")
def open_folder(r: FolderReq):
    """Attach to an already-unpacked project folder without re-extracting."""
    projdir = r.projdir.strip()
    try:
        proj = Project.open_existing(projdir)
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    STATE["project"] = proj
    _remember(projdir)
    try:
        image = proj._meta_data().get("iso_path", "")
    except Exception:
        image = ""
    return {"ok": True, "projdir": projdir, "image": image}

@app.get("/progress")
def progress_get():
    return PROGRESS


@app.get("/state")
def state_get():
    """Current open-project state so the UI can restore itself after a page reload."""
    _restore_last()
    p = STATE["project"]
    if p is None:
        return {"open": False}
    try:
        return _image_info(p)
    except Exception:
        return {"open": True, "image": "", "projdir": str(p.root)}

@app.get("/tree")
def tree():
    p = STATE["project"]
    if p is None:
        return {"files": []}
    return {"files": p.list_files()}

@app.get("/file")
def file(rel: str):
    p = STATE["project"]
    if p is None:
        return _NO_PROJECT
    try:
        path = p.wfile(rel)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "bad path"})
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    data = path.read_bytes()
    low = rel.lower()
    if low.endswith(".pspptx"):
        img = texture.decode_pspptx(data); buf = io.BytesIO(); img.save(buf, "PNG")
        return Response(buf.getvalue(), media_type="image/png")
    if low.endswith(".png"):
        return Response(data, media_type="image/png")
    if low.endswith((".jpg", ".jpeg")):
        return Response(data, media_type="image/jpeg")
    if low.endswith((".txt", ".inp")):
        try:
            tree = script.parse(data)
            return JSONResponse({"type": "inp", "root": _node_json(tree)})
        except Exception:
            return Response(data, media_type="application/octet-stream")
    return Response(data, media_type="application/octet-stream")


@app.get("/textfile")
def textfile_get(rel: str):
    """Raw text of a .txt (or any) file for the plain-text editor."""
    p = STATE["project"]
    if p is None:
        return _NO_PROJECT
    try:
        path = p.wfile(rel)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "bad path"})
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    data = path.read_bytes()
    return {"text": data.decode("utf-8", "replace"), "size": len(data)}


class TextFileSaveReq(BaseModel):
    rel: str
    text: str


@app.post("/textfile/save")
def textfile_save(r: TextFileSaveReq):
    p = STATE["project"]
    if p is None:
        return _NO_PROJECT
    path = p.wpath(r.rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    path.write_bytes(r.text.encode("utf-8"))     # in-place; pristine backup untouched -> Restore reverts
    return {"ok": True}


def _node_json(n):
    return {"name": n.name, "values": dict(n.values), "pairs": [list(p) for p in n.pairs],
            "children": [_node_json(c) for c in n.children]}

@app.post("/restore")
def restore(r: RelReq):
    if STATE["project"] is None:
        return _NO_PROJECT
    STATE["project"].restore(r.rel); return {"ok": True}

@app.post("/restore-all")
def restore_all():
    if STATE["project"] is None:
        return _NO_PROJECT
    if PROGRESS["busy"]:
        return JSONResponse(status_code=409, content={"error": "busy"})
    STATE["project"].restore_all(); return {"ok": True}


def _image_info(p):
    """Project facts the UI needs without extracting anything: image path, the ISO the tools read
    (a CSO is inflated to <project>/_source.iso), profile, disc id, and how much is exported."""
    try:
        meta = p._meta_data()
    except (OSError, ValueError):
        meta = {}
    prof = p.profile
    out = {"open": True, "projdir": str(p.root), "image": meta.get("image") or meta.get("iso_path", ""),
           "iso": meta.get("iso_path", ""), "kind": meta.get("kind"), "profile": prof.key, "game": prof.game,
           "disc_id": meta.get("disc_id"), "lazy": p.lazy}
    if p.lazy:
        out["export"] = p.export_status()
    return out


@app.get("/project/info")
def project_info():
    p = STATE["project"]
    if p is None:
        return {"open": False}
    return _image_info(p)


@app.post("/export")
def export_start():
    """Export data: extract every image file into the project folder (working/), with progress and
    cancel (/export/cancel). Files already extracted or edited are kept; a cancelled export resumes."""
    p = STATE["project"]
    if p is None:
        return _NO_PROJECT
    if not p.lazy:
        return {"started": False, "done": True, "note": "this project is already fully extracted"}
    if PROGRESS["busy"]:
        return JSONResponse(status_code=409, content={"error": "busy"})
    cancel = threading.Event()
    STATE["export_cancel"] = cancel
    PROGRESS.update(pct=0, msg="Exporting data", busy=True, error=None, cancellable=True, cancelled=False)

    def work():
        from pflib.imgindex import Cancelled
        try:
            res = p.export_all(progress=lambda m, f: PROGRESS.update(msg=m, pct=int(f * 100)), cancel=cancel)
            PROGRESS.update(msg="Exported %d files" % res["files"], pct=100, busy=False, cancellable=False)
        except Cancelled:
            PROGRESS.update(msg="Export cancelled", busy=False, cancellable=False, cancelled=True)
        except Exception as e:
            PROGRESS.update(error=str(e), msg="Error", busy=False, cancellable=False)
            import traceback; traceback.print_exc()
        finally:
            STATE["export_cancel"] = None
    threading.Thread(target=work, daemon=True).start()
    return {"started": True}


@app.post("/export/cancel")
def export_cancel():
    ev = STATE.get("export_cancel")
    if ev is None:
        return {"ok": False, "error": "no export running"}
    ev.set()
    PROGRESS.update(msg="Cancelling…")
    return {"ok": True}

@app.post("/build")
def build(r: BuildReq):
    if STATE["project"] is None:
        return _NO_PROJECT
    if PROGRESS["busy"]:
        return JSONResponse(status_code=409, content={"error": "busy"})
    out_path = r.out
    project = STATE["project"]
    PROGRESS.update(pct=0, msg="Starting build…", busy=True, error=None, cancellable=False, cancelled=False)
    print(f"[build] out = {out_path}", flush=True)
    def work():
        try:
            def _cb(m, f):
                PROGRESS.update(msg=m, pct=int(f * 100))
                print(f"[build] {int(f * 100):3d}%  {m}", flush=True)
            project.build(out_path, progress=_cb)
            PROGRESS.update(msg="Done", pct=100, busy=False)
            print("[build] done", flush=True)
        except Exception as e:
            PROGRESS.update(error=str(e), msg="Error", busy=False)
            import traceback; traceback.print_exc()
    threading.Thread(target=work, daemon=True).start()
    return {"started": True}

def _node_from_json(j):
    n = script.Node(j.get("name"))
    if "pairs" in j:
        n.pairs = [list(p) for p in j["pairs"]]
    else:
        n.values = dict(j.get("values", {}))
    n.children = [_node_from_json(c) for c in j.get("children", [])]
    return n

class InpSaveReq(BaseModel):
    rel: str
    root: dict

class TweakReq(BaseModel):
    key: str
    value: str

class PresetReq(BaseModel):
    name: str

GAMEDATA_REL = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/GameData.inp"

@app.post("/inp/save")
def inp_save(r: InpSaveReq):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    p.replace_file(r.rel, script.write(_node_from_json(r.root)))
    return {"ok": True}

@app.get("/tweaks")
def tweaks_get():
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    gamedata = {}
    gpath = p.wpath(GAMEDATA_REL)
    if gpath.exists():
        root = script.parse(gpath.read_bytes())
        gd = script.find(root, "GameData")
        if gd:
            gamedata = dict(gd.values)
    return {"presets": _tweaks.list_presets(), "gamedata": gamedata}


# ── Runtime settings and bundled mods on the memory stick (pflib.memstick) ──
# No project needed: the files go to the user's card / PPSSPP memstick folder.
from pflib import memstick as _memstick


class StickReq(BaseModel):
    root: str
    fps: str | None = None
    mods: dict = {}
    loader: dict | None = None
    force: bool = False


@app.get("/memstick/catalog")
def memstick_catalog():
    return {"fps_modes": list(_memstick.FPS_MODES), "mods": _memstick.BUILTIN,
            "mods_dir": _memstick.MODS_DIR, "probe_dir": _memstick.PROBE_DIR}


@app.get("/memstick/state")
def memstick_state(root: str):
    try:
        return _memstick.read_state(root)
    except _memstick.StickError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.post("/memstick/apply")
def memstick_apply(r: StickReq):
    try:
        return _memstick.apply(r.root, {"fps": r.fps, "mods": r.mods, "loader": r.loader}, force=r.force)
    except (_memstick.StickError, OSError) as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


# Curated GLOBAL config files (game-wide; per-entity tweaks live in their hubs).
# Each opens in its proper editor via the tree (.inp tree / .dat table / ASCII text).
TWEAK_CATALOG = [
    ("Game",     "Data/GameData.inp",        "Game mode, traffic, start vehicle, cheats"),
    ("Missions", "Data/Missions.inp",        "Mission registry (31) + defaults"),
    ("Missions", "Data/Race.inp",            "Race routes"),
    ("Missions", "Data/TimeTrial.inp",       "Time-trial routes"),
    ("AI",       "Data/AttackPattern.inp",   "AI attack patterns"),
    ("Physics",  "Data/Surfaces.inp",        "Per-surface friction/grip (global)"),
    ("Camera",   "Data/Tools/CameraEditor.inp", "Chase camera per vehicle class"),
    ("Unlocks",  "Data/MissionUnlocks.inp",  "Mission unlock conditions"),
    ("Unlocks",  "Data/RaceUnlocks.inp",     "Race unlock conditions"),
    ("Unlocks",  "Data/RankUnlocks.inp",     "Rank unlock conditions"),
    ("Scoring",  "Data/Results.dat",         "Medal thresholds (gold/silver int32[31])"),
    ("Vehicles", "Data/Frontend/VehicleSelect/VehicleStats.dat", "Select-screen stats (also Vehicle hub)"),
    ("Preload",  "Data/CommonStaticDataList.dat", "Boot static-data file list"),
    ("Preload",  "Data/CommonMissionStuff.dat",   "Common per-mission preload list"),
]

@app.get("/tweaks/catalog")
def tweaks_catalog():
    """Global config files present in the project, grouped — each opens in its editor."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    items = []
    for grp, rel, desc in TWEAK_CATALOG:
        a = _find_asset(p, rel)
        if a:
            items.append({"group": grp, "rel": a, "label": rel.split("/")[-1], "desc": desc})
    return {"items": items}

@app.post("/tweak")
def tweak(r: TweakReq):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    _tweaks.set_value(p, r.key, r.value)
    return {"ok": True}

@app.post("/tweak-preset")
def tweak_preset(r: PresetReq):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    _tweaks.apply_preset(p, r.name)
    return {"ok": True}

@app.get("/model")
def model_get(rel: str, variants: int = 0, damage: float = 0.0):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    data = path.read_bytes()
    mb = 0
    if rel.lower().endswith(".pob"):     # .pob wraps a .pspp3d at u32@+0x54
        try:
            import struct as _st
            mb = _st.unpack_from("<I", data, 0x54)[0]
        except Exception:
            mb = 0
    shared = None                                # external (0xFF-tagged) submesh textures live here
    shrel = _find_asset(p, "Data/Vehicles/shared.pspptb")
    if shrel and p.wpath(shrel).exists():
        try:
            shared = p.wpath(shrel).read_bytes()
        except Exception:
            shared = None
    try:
        # variants=1 (vehicle hub): also the damage-state groups and the crushed morph,
        # so the viewer can switch them without another request
        meshes = _model.textured(data, mb, 0, shared, damage=damage, variants=bool(variants))
    except Exception:
        meshes = []
    if not meshes:                               # minimal/atypical blobs -> legacy prelist decode
        try:
            meshes = _model.decode(data)
        except Exception:
            meshes = []
    return _clean({"meshes": meshes})

@app.get("/chpsp")
def chpsp_get(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    from pflib import chview
    return _clean(chview.build(path.read_bytes()))


def _characters_dir(p):
    """Locate the project-relative Data/Characters directory (case-insensitive)."""
    for cand in ("Data/Characters", "data/characters"):
        if p.isdir(cand):
            return cand
    if p.lazy:
        # the image index: first folder named Characters holding a .chpsp (rglob order is not kept)
        for f in p.list_files():
            parts = f.split("/")
            if len(parts) >= 2 and parts[-2].lower() == "characters" and f.lower().endswith(".chpsp"):
                return "/".join(parts[:-1])
        return None
    for sub in p.working.rglob("Characters"):
        if sub.is_dir() and any(sub.glob("*.chpsp")):
            return str(sub.relative_to(p.working)).replace("\\", "/")
    return None


@app.get("/characters")
def characters_list():
    """List all .chpsp characters in the project (for the Character hub)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    cdir = _characters_dir(p)
    if not cdir:
        return {"characters": [], "anims": []}
    if p.lazy:      # names from the index: nothing is extracted to list them
        names = [f.rsplit("/", 1)[-1] for f in p.list_files() if f.rsplit("/", 1)[0].lower() == cdir.lower()]
        chars = sorted(os.path.splitext(n)[0] for n in names if n.lower().endswith(".chpsp"))
        anims = sorted(os.path.splitext(n)[0] for n in names if n.lower().endswith(".anp"))
    else:
        base_dir = p.working / cdir
        chars = sorted(f.stem for f in base_dir.glob("*.chpsp"))
        anims = sorted(f.stem for f in base_dir.glob("*.anp"))
    return {"dir": cdir,
            "characters": [{"name": n, "rel": f"{cdir}/{n}.chpsp"} for n in chars],
            "anims": [{"name": n, "rel": f"{cdir}/{n}.anp"} for n in anims]}


@app.get("/character")
def character_get(name: str):
    """Resolve one character: model + compatible animations + texture/bone summary."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    cdir = _characters_dir(p)
    if not cdir:
        return JSONResponse(status_code=404, content={"error": "no Characters dir"})
    rel = f"{cdir}/{name}.chpsp"
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "character not found"})
    from pflib import chpsp as _chpsp, rig as _rig
    data = path.read_bytes()
    info = {"name": name, "rel": rel, "model_count": 1, "bone_count": 0}
    try:
        hdr = _chpsp.parse_header(data)
        info["model_count"] = hdr["count"]
        bones = _rig.parse_skeleton(data, hdr["model_offsets"][0])
        info["bone_count"] = len(bones)
    except Exception:
        pass
    info["anims"] = _charhub.compatible_anims(p.wpath(cdir), name, info["bone_count"])
    info["settings"] = {"stats": [], "editable": ["textures", "model_variant"],
                        "note": "Characters have no per-character stat table (RE-confirmed); "
                                "edit skin textures / select LOD variant."}
    return _clean(info)


@app.get("/charcollision")
def charcollision_get():
    """Shared character collision rig (FullCharacter.pph): 10 per-bone box hit-volumes."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    cdir = _characters_dir(p)
    path = (p.wpath(f"{cdir}/FullCharacter.pph")) if cdir else None
    if not path or not path.exists():
        return JSONResponse(status_code=404, content={"error": "FullCharacter.pph not found"})
    try:
        data = path.read_bytes()
        if not _charcoll.is_fullcharacter(data):
            return JSONResponse(status_code=400, content={"error": "not a FullCharacter.pph"})
        return _clean(_charcoll.parse(data))
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/character/skin")
def character_skin(name: str, model: int = 0):
    """three.js SkinnedMesh payload (bones + submeshes w/ skin weights + textures)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    cdir = _characters_dir(p)
    path = (p.wpath(f"{cdir}/{name}.chpsp")) if cdir else None
    if not path or not path.exists():
        return JSONResponse(status_code=404, content={"error": "character not found"})
    try:
        return _clean(_charhub.skinned(path.read_bytes(), model))
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


def _anp_path(p, cdir, file):
    """Resolve an .anp by stem within the Characters dir (case-insensitive)."""
    for cand in (f"{cdir}/{file}.anp", f"{cdir}/{file}.ANP"):
        ap = p.wpath(cand)
        if ap.exists():
            return ap
    return None


@app.get("/character/textures")
def character_textures(name: str, model: int = 0):
    """Distinct embedded textures of a character (matref + dims + PNG) for the hub gallery."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    cdir = _characters_dir(p)
    path = (p.wpath(f"{cdir}/{name}.chpsp")) if cdir else None
    if not path or not path.exists():
        return JSONResponse(status_code=404, content={"error": "character not found"})
    try:
        return _clean({"textures": _charhub.textures(path.read_bytes(), model)})
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.post("/character/texture/replace")
def character_texture_replace(name: str, matref: int, model: int = 0, file: UploadFile = File(...)):
    """Replace an embedded character texture in-place (nearest-color onto existing palette)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    cdir = _characters_dir(p)
    rel = f"{cdir}/{name}.chpsp" if cdir else None
    path = (p.wpath(rel)) if rel else None
    if not path or not path.exists():
        return JSONResponse(status_code=404, content={"error": "character not found"})
    try:
        from PIL import Image
        from pflib import chpsp as _chpsp
        img = Image.open(io.BytesIO(file.file.read())).convert("RGBA")
        data = path.read_bytes()
        mb = _chpsp.parse_header(data)["model_offsets"][model]
        out = _chtex.replace_submesh_texture(data, mb, matref, img, img.width, img.height)
        p.replace_file(rel, out)
        return {"ok": True}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.post("/vehicle/texture/replace")
def vehicle_texture_replace(rel: str, index: int, file: UploadFile = File(...)):
    """Replace an embedded vehicle/model texture (.psppve/.pspp3d) in-place."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(file.file.read())).convert("RGBA")
        data = path.read_bytes()
        descs = texture._find_descriptors(data)
        if not (0 <= index < len(descs)):
            return JSONResponse(status_code=400, content={"error": "texture index out of range"})
        # pointer-based (texref = descriptor-0x0C) — same correct path as the gallery
        out = _chtex.replace_texref(data, 0, descs[index] - 0x0C, img, img.width, img.height)
        p.replace_file(rel, out)
        return {"ok": True}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/character/clips")
def character_clips(name: str, file: str):
    """Clip list of one .anp, flagged playable against this character's bones."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    cdir = _characters_dir(p)
    ap = _anp_path(p, cdir, file) if cdir else None
    if not ap:
        return JSONResponse(status_code=404, content={"error": "anim not found"})
    bc = 0
    try:
        from pflib import chpsp as _chpsp, rig as _rig
        cd = p.wpath(f"{cdir}/{name}.chpsp").read_bytes()
        bc = len(_rig.parse_skeleton(cd, _chpsp.parse_header(cd)["model_offsets"][0]))
    except Exception:
        pass
    return _clean({"file": file, "bone_count": bc,
                   "clips": _charhub.anim_clips(ap.read_bytes(), bc)})


@app.get("/character/anim")
def character_anim(name: str, file: str, clip: int = 0):
    """Per-bone keyframe tracks for one clip (three.js AnimationClip source)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    cdir = _characters_dir(p)
    ap = _anp_path(p, cdir, file) if cdir else None
    if not ap:
        return JSONResponse(status_code=404, content={"error": "anim not found"})
    try:
        return _clean(_charhub.anim_tracks(ap.read_bytes(), clip))
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})

def _ffmpeg_exe():
    import shutil
    env = os.environ.get("PF_FFMPEG")
    if env and os.path.exists(env):
        return env
    found = shutil.which("ffmpeg")
    if found:
        return found
    parent = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for c in (os.path.join(parent, "ffmpeg", "ffmpeg.exe"),
              os.path.join(parent, "ffmpeg", "bin", "ffmpeg.exe"),
              os.path.join(parent, "ffmpeg", "ffmpeg")):
        if os.path.exists(c):
            return c
    return None


def _sibling(path, ext):
    for e in (ext.lower(), ext.upper()):
        c = path.with_suffix(e)
        if c.exists():
            return c
    return None


@app.get("/audio")
def audio_get(rel: str, index: int = -1):
    """Decode a game audio asset to WAV on the fly for browser playback.
    .vag -> PS-ADPCM; .at3 -> ffmpeg; .vib -> sample list (index<0) or one sample."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    try:
        path = p.wfile(rel)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "bad path"})
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    low = rel.lower()
    try:
        if low.endswith(".vag"):
            return Response(_bank.decode_vag(path.read_bytes()), media_type="audio/wav")
        if low.endswith(".at3"):
            exe = _ffmpeg_exe()
            if not exe:
                return JSONResponse(status_code=503, content={"error": "ffmpeg not found; set PF_FFMPEG env var"})
            import tempfile
            with tempfile.TemporaryDirectory() as td:
                dst = os.path.join(td, "o.wav")
                _audio.at3_to_wav(str(path), dst, ffmpeg=exe)
                with open(dst, "rb") as fh:
                    return Response(fh.read(), media_type="audio/wav")
        if low.endswith(".vib"):
            parsed = _bank.parse_vib(path.read_bytes())
            if index < 0:
                return {"samples": [{"index": i, "name": s["name"], "rate": s["rate"], "size": s["size"]}
                                    for i, s in enumerate(parsed["samples"])]}
            vdb = _sibling(path, ".vdb")
            if vdb is None:
                return JSONResponse(status_code=404, content={"error": "matching .VDB not found next to the .VIB"})
            if not (0 <= index < len(parsed["samples"])):
                return JSONResponse(status_code=404, content={"error": "sample index out of range"})
            s = parsed["samples"][index]
            blob = vdb.read_bytes()[s["offset"]: s["offset"] + s["size"]]
            return Response(_bank.decode_adpcm(blob, s["rate"]), media_type="audio/wav")
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})
    return JSONResponse(status_code=415, content={"error": "unsupported audio type (.vag/.at3/.vib)"})


@app.get("/pspprt")
def pspprt_get(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        info = _particle.parse(path.read_bytes())
        # resolve each emitter's sprite from Data/Vehicles/shared.pspptb (texKey 0xFF0000NN -> bundle[N])
        shrel = _find_asset(p, "Data/Vehicles/shared.pspptb")
        shp = (p.wpath(shrel)) if shrel else None
        if shp and shp.exists():
            shb = shp.read_bytes()
            nent = len(texture.bundle_entries(shb))
            cache = {}
            for em in info.get("emitters", []):
                if em.get("tex_kind") == "shared" and em.get("tex_index") is not None:
                    idx = em["tex_index"]
                    if idx not in cache:
                        cache[idx] = None
                        if 0 <= idx < nent:
                            try:
                                img = texture.bundle_decode(shb, idx)
                                buf = io.BytesIO(); img.save(buf, "PNG")
                                cache[idx] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
                            except Exception:
                                pass
                    em["sprite"] = cache[idx]
        return _clean(info)
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


class PspprtSaveReq(BaseModel):
    rel: str
    position: list | None = None
    emitters: list | None = None


@app.post("/pspprt/save")
def pspprt_save(r: PspprtSaveReq):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(r.rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        out = _particle.pack(path.read_bytes(), position=r.position, emitters=r.emitters)
        p.replace_file(r.rel, out)
        return {"ok": True}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/dat")
def dat_get(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        return _datstats.parse(path.read_bytes(), rel)
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/textdat")
def textdat_get(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        return _textdat.read(path.read_bytes())
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


class TextDatSaveReq(BaseModel):
    rel: str
    strings: list


@app.post("/textdat/save")
def textdat_save(r: TextDatSaveReq):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(r.rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        p.replace_file(r.rel, _textdat.build(r.strings))
        return {"ok": True}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


class DatSaveReq(BaseModel):
    rel: str
    rows: list | None = None
    cols: list | None = None


@app.post("/dat/save")
def dat_save(r: DatSaveReq):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(r.rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        out = _datstats.pack(path.read_bytes(), r.rel, rows=r.rows, cols=r.cols)
        p.replace_file(r.rel, out)
        return {"ok": True}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/stf/list")
def stf_list(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        return {"files": _stf.list_files(path.read_bytes())}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.post("/stf/mount")
def stf_mount(r: RelReq):
    """Extract a .stf to <rel>__unpacked/ so its files appear in the tree and
    open in the normal editors (mirrors the ALL.PAK mount)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    try:
        path = p.wfile(r.rel)
        mount_dir = p.fullpath(r.rel + MOUNT_SUFFIX)   # containment-check the write base
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "bad path"})
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        mount = r.rel + MOUNT_SUFFIX
        n = _stf.extract_all(path.read_bytes(), str(mount_dir))
        return {"ok": True, "count": n, "mount": mount}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/fnt")
def fnt_get(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        data = path.read_bytes()
        meta = _fnt.info(data)
        img = _fnt.decode_atlas(data)
        buf = io.BytesIO(); img.save(buf, "PNG")
        meta["atlas"] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        return meta
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.post("/fnt/replace")
def fnt_replace(rel: str, file: UploadFile = File(...)):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        out = _fnt.replace_with_ttf(path.read_bytes(), file.file.read())
        p.replace_file(rel, out)
        return {"ok": True}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/msp")
def msp_get(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        return _clean({"entities": _msp.list_entities(path.read_bytes())})
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


class MspSaveReq(BaseModel):
    rel: str
    edits: list


@app.post("/msp/save")
def msp_save(r: MspSaveReq):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(r.rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        out = _msp.write_positions(path.read_bytes(), r.edits)
        p.replace_file(r.rel, out)
        return {"ok": True}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/eva")
def eva_get(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        return _eva.parse(path.read_bytes())
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/eva/wav")
def eva_wav(rel: str, index: int = 0):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    eva_p = p.wpath(rel)
    if not eva_p.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    vbf = _sibling(eva_p, ".vbf")
    if vbf is None:
        return JSONResponse(status_code=404, content={"error": "matching .vbf not found"})
    try:
        return Response(_eva.extract(eva_p.read_bytes(), vbf.read_bytes(), index), media_type="audio/wav")
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/pob")
def pob_get(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        return _pob.parse(path.read_bytes())
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


class PobSaveReq(BaseModel):
    rel: str
    fields: dict


@app.post("/pob/save")
def pob_save(r: PobSaveReq):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(r.rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        out = _pob.pack(path.read_bytes(), r.fields)
        p.replace_file(r.rel, out)
        return {"ok": True}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


def _chunk_spawns(p, rel):
    """Spawn/character entities from the level's sibling Mission.stf (data\\missions\\<L>\\*.MSP),
    in the same world space as the .pspchunk terrain — for placement gizmos. [] if absent."""
    try:
        d = rel.rsplit("/", 1)[0]
        for stfname in ("Mission.stf", "Race.stf", "TimeTrial.stf"):
            sib = p.wpath(d + "/" + stfname)
            if not sib.exists():
                continue
            sdata = sib.read_bytes()
            for f in _stf.list_files(sdata):
                if f["name"].lower().endswith(".msp"):
                    return _msp.list_entities(_stf.extract(sdata, f["name"]))
    except Exception:
        pass
    return []


@app.get("/chunk")
def chunk_get(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        data = path.read_bytes()
        hdr = _chunk.parse_header(data)
        meshes = _chunk.decode(data)
        spawns = _chunk_spawns(p, rel)
        return _clean({"meshes": meshes, "descriptors": hdr["descriptors"],
                       "chunk_count": hdr["chunk_count"], "spawns": spawns})
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/pph")
def pph_get(rel: str):
    """Decode a .pph collision hull -> wireframe line segments (boxes + invisible
    walls) + approximate terrain meshes, in world space (overlays land.pspchunk)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        data = path.read_bytes()
        if not _pph.is_pph(data):
            return JSONResponse(status_code=400, content={"error": "not a collision .pph (FullCharacter.pph is a different format)"})
        return _clean({"info": _pph.info(data),
                       "segments": _pph.lines(data),
                       "meshes": _pph.meshes(data)})
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/psppve-tex")
def psppve_tex(rel: str):
    """Decode textures embedded in a .psppve/.pspp3d model to PNG thumbnails."""
    from PIL import Image
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        data = path.read_bytes()
        out = []
        # Decode each embedded GE texture via its texref POINTER (pixptr@+0/palptr@+4,
        # texref = descriptor-0x0C) — the way the game reads them. The old inline
        # (descriptor+0x14) decode showed coincidentally-plausible but WRONG/garbled
        # textures for the combi atlas. `index` is the descriptor index used by replace.
        for i, desc in enumerate(texture._find_descriptors(data)):
            r = _chtex.decode_texref(data, 0, desc - 0x0C)
            if not r:
                continue
            w, h, rgba = r
            img = Image.frombytes("RGBA", (w, h), bytes(rgba))
            buf = io.BytesIO(); img.save(buf, "PNG")
            out.append({"index": i, "name": "tex%02d_%dx%d" % (i, w, h), "width": w, "height": h,
                        "png": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()})
        return {"textures": out}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.post("/embedded-tex/replace")
def embedded_tex_replace(rel: str, index: int, file: UploadFile = File(...)):
    """Replace the `index`-th embedded GE texture inside any .pspp3d/.psppve model
    (e.g. the frontend combi atlas) with a PNG, in place. The image is resized to the
    texture's real dimensions and mapped onto its existing palette."""
    from PIL import Image
    p = STATE["project"]
    if p is None:
        return _NO_PROJECT
    try:
        path = p.wfile(rel)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "bad path"})
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        data = path.read_bytes()
        descs = texture._find_descriptors(data)
        if not (0 <= index < len(descs)):
            return JSONResponse(status_code=400, content={"error": "texture index out of range"})
        img = Image.open(io.BytesIO(file.file.read()))
        # pointer-based replace via the texref (texref = descriptor-0x0C) — matches the
        # decode the game/gallery use; writes pixels at pixptr, palette preserved.
        out = _chtex.replace_texref(data, 0, descs[index] - 0x0C, img, img.width, img.height)
        p.replace_file(rel, out)
        return {"ok": True}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/pspptb")
def pspptb_get(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        data = path.read_bytes()
        out = []
        for e in texture.bundle_entries(data):
            img = texture.bundle_decode(data, e["index"])
            buf = io.BytesIO(); img.save(buf, "PNG")
            out.append({"index": e["index"], "width": e["width"], "height": e["height"],
                        "format": e["format_name"],
                        "png": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()})
        return {"textures": out}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


def _find_asset(p, gamerel):
    """Map a game-relative path (Data/...) to the actual project rel (handles the
    ALL.PAK__unpacked / STF mount prefixes) by suffix match."""
    if not gamerel:
        return None
    gl = gamerel.replace("\\", "/").lower()
    for f in p.list_files():
        if f.lower().endswith(gl):
            return f
    return None


def _subdir(p, *cands):
    # fast path: literal candidate dirs at the project working root
    for c in cands:
        if p.isdir(c):
            return c
    # robust path: the dir usually lives under the ALL.PAK mount
    # (PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Text). Find it by scanning the
    # project's file list for any file inside a "<cand>/" segment and return
    # the original-case rel dir up to that segment.
    needles = [c.replace("\\", "/").lower().rstrip("/") + "/" for c in cands]
    for f in p.list_files():
        fl = f.replace("\\", "/").lower()
        for needle in needles:
            i = fl.find(needle)
            if i >= 0:
                rel = f.replace("\\", "/")[: i + len(needle) - 1]   # keep dir, drop trailing slash
                if p.isdir(rel):
                    return rel
    return None


@app.get("/dialogue/missions")
def dialogue_missions():
    """List missions (M1..M38) that have a localized text table."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    td = _subdir(p, "Data/Text", "data/text")
    if not td:
        return {"text_dir": None, "missions": []}
    return {"text_dir": td, "missions": _dialogue.list_missions(p.wpath(td))}


@app.get("/dialogue")
def dialogue_get(n: int):
    """One mission: per-index localized text rows (5 langs) + speech-bank samples (reference)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    td = _subdir(p, "Data/Text", "data/text")
    if not td:
        return JSONResponse(status_code=404, content={"error": "no Data/Text"})
    out = _dialogue.load_mission(p.wpath(td), n)
    sd = _subdir(p, "Data/Sounds/Speech", "data/sounds/speech")
    audio = {}
    if sd:
        for lg in out["langs"]:
            try:
                audio[lg] = _dialogue.speech_samples(p.wpath(sd), n, lg)
            except Exception:
                audio[lg] = []
    out["audio"] = audio
    out["has_speech"] = bool(sd)
    return _clean(out)


class DlgSave(BaseModel):
    n: int
    lang: str
    strings: list


@app.post("/dialogue/save")
def dialogue_save(r: DlgSave):
    """Write one language's M{n}_{LANG}.dat from edited strings (byte-safe, offsets rebuilt)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    td = _subdir(p, "Data/Text", "data/text")
    if not td:
        return JSONResponse(status_code=404, content={"error": "no Data/Text"})
    try:
        name, out = _dialogue.build_lang(p.wpath(td), r.n, r.lang, r.strings)
        rel = f"{td}/{name}"
        p.replace_file(rel, out)
        return {"ok": True, "rel": rel}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/uitext/groups")
def uitext_groups():
    """List menu/HUD string tables grouped by prefix (FEC/FE/CS/G*/M*)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    td = _subdir(p, "Data/Text", "data/text")
    if not td:
        return {"text_dir": None, "groups": []}
    return {"text_dir": td, "groups": _uitext.list_groups(p.wpath(td))}


@app.get("/uitext/grid")
def uitext_grid(prefix: str):
    """One group: id x language grid (rows parallel by string index)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    td = _subdir(p, "Data/Text", "data/text")
    if not td:
        return JSONResponse(status_code=404, content={"error": "no Data/Text"})
    try:
        return _clean(_uitext.load_grid(p.wpath(td), prefix))
    except KeyError:
        return JSONResponse(status_code=404, content={"error": "no such group"})


class UiTextSave(BaseModel):
    prefix: str
    lang: str
    strings: list


@app.post("/uitext/save")
def uitext_save(r: UiTextSave):
    """Write one language's <PREFIX>_<LANG>.dat (byte-safe; count must not change)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    td = _subdir(p, "Data/Text", "data/text")
    if not td:
        return JSONResponse(status_code=404, content={"error": "no Data/Text"})
    try:
        name, out = _uitext.build_lang(p.wpath(td), r.prefix, r.lang, r.strings)
        rel = f"{td}/{name}"
        p.replace_file(rel, out)
        return {"ok": True, "rel": rel}
    except (KeyError, ValueError) as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/dialogue/audio")
def dialogue_audio(n: int, lang: str, sample: int):
    """Decode one voice sample to WAV for reference playback while translating."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    sd = _subdir(p, "Data/Sounds/Speech", "data/sounds/speech")
    if not sd:
        return JSONResponse(status_code=404, content={"error": "no speech dir"})
    try:
        wav = _dialogue.decode_sample(p.wpath(sd), n, lang, sample)
        return Response(wav, media_type="audio/wav")
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/vehicles")
def vehicles_list():
    if STATE["project"] is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    p = STATE["project"]
    return {"vehicles": _vehicles.list_vehicles(project=p),
            "source": _vehicles.registry_source(project=p)}


@app.get("/vehicle")
def vehicle_get(id: int):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    try:
        info = _vehicles.resolve(id, project=p)
    except KeyError:
        return JSONResponse(status_code=404, content={"error": "unknown vehicle id"})
    res = {
        "model": _find_asset(p, info["model"]),
        "shared_textures": _find_asset(p, info["shared_textures"]),
        "audio_eva": _find_asset(p, info["audio"]["eva"]),
        "audio_vbf": _find_asset(p, info["audio"]["vbf"]),
        "anim": _find_asset(p, info["anim"]),
        "driver_anp": _find_asset(p, info.get("driver_anp", "")),
        "surfaces": _find_asset(p, info["handling"]["surfaces_file"]),
        "camera_inp": _find_asset(p, info.get("camera_inp", "")),
    }
    stats_rel = _find_asset(p, info["stats_source"])
    stats = None
    if stats_rel:
        try:
            stats = _vehicles.read_stats(p.wpath(stats_rel).read_bytes(), id)
        except Exception:
            stats = None
    info["resolved"] = res
    info["stats"] = stats
    info["stats_rel"] = stats_rel
    return info


class VehStatsReq(BaseModel):
    id: int
    stats: dict


@app.post("/vehicle/stats")
def vehicle_stats(r: VehStatsReq):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    try:
        info = _vehicles.resolve(r.id, project=p)
    except KeyError:
        return JSONResponse(status_code=404, content={"error": "unknown vehicle id"})
    stats_rel = _find_asset(p, info["stats_source"])
    if not stats_rel:
        return JSONResponse(status_code=404, content={"error": "VehicleStats.dat not found"})
    out = _vehicles.write_stats(p.wpath(stats_rel).read_bytes(), r.id, r.stats)
    p.replace_file(stats_rel, out)
    return {"ok": True}


@app.get("/vehicle/surfaces")
def vehicle_surfaces():
    """Surfaces.inp per-surface friction (global; affects driving physics)."""
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    rel = _find_asset(p, _vehicles.SURFACES_INP) or "Data/Surfaces.inp"
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "Surfaces.inp not found"})
    return _clean({"rel": rel, "rows": _vehicles.read_surfaces(path.read_bytes())})


class SurfReq(BaseModel):
    rows: list


@app.post("/vehicle/surfaces")
def vehicle_surfaces_save(r: SurfReq):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    rel = _find_asset(p, _vehicles.SURFACES_INP) or "Data/Surfaces.inp"
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "Surfaces.inp not found"})
    try:
        out = _vehicles.write_surfaces(path.read_bytes(), r.rows)
        p.replace_file(rel, out)
        return {"ok": True}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.post("/pspptb/replace")
def pspptb_replace(rel: str, index: int, file: UploadFile = File(...)):
    from PIL import Image
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        img = Image.open(io.BytesIO(file.file.read()))
        out = texture.bundle_replace(path.read_bytes(), index, img)
        p.replace_file(rel, out)
        return {"ok": True}
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.post("/upload")
def upload(rel: str, file: UploadFile = File(...)):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    p.replace_file(rel, file.file.read())
    return {"ok": True}

@app.get("/tex-info")
def tex_info(rel: str):
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    path = p.wpath(rel)
    if not path.exists():
        return JSONResponse(status_code=404, content={"error": "not found"})
    try:
        return texture.pspptx_info(path.read_bytes())
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/tex-replace")
def tex_replace(rel: str, file: UploadFile = File(...)):
    from PIL import Image
    p = STATE["project"]
    if p is None:
        return JSONResponse(status_code=409, content={"error": "no project"})
    orig = p.wpath(rel).read_bytes()
    p.replace_file(rel, texture.encode_pspptx(Image.open(io.BytesIO(file.file.read())), orig))
    return {"ok": True}

@app.post("/trainer/connect")
def trainer_connect(body: dict = None):
    body = body or {}
    old = STATE.get("trainer")
    if old is not None:
        try: old.disconnect_cleanup()
        except Exception: pass
    try:
        client = PPSSPPClient(host=body.get("host", "127.0.0.1"), port=body.get("port") or None)
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    t = Trainer(client)
    base = t.calibrate()
    if base is not None:
        t.start()
    STATE["trainer"] = t
    return {"connected": True, "base": base, "calibrated": base is not None}

@app.post("/trainer/disconnect")
def trainer_disconnect():
    t = STATE.get("trainer")
    if t is not None:
        t.disconnect_cleanup()
        STATE["trainer"] = None
    return {"ok": True}

@app.on_event("shutdown")
def _trainer_shutdown():
    t = STATE.get("trainer")
    if t is not None:
        try: t.disconnect_cleanup()
        except Exception: pass

def _trainer():
    t = STATE.get("trainer")
    if t is None:
        from fastapi import HTTPException
        raise HTTPException(400, "trainer not connected")
    return t

@app.get("/trainer/state")
def trainer_state():
    return _trainer().state()

@app.post("/trainer/set")
def trainer_set(body: dict):
    from fastapi import HTTPException
    t = _trainer(); f = body.get("feature"); v = body.get("value")
    try:
        if f == "health": t.set_health(float(v))
        elif f == "god": t.god(bool(v))
        elif f == "timescale": t.set_timescale(float(v))
        elif f == "freecam": t.freecam(bool(v))
        elif f == "skin": t.set_skin(int(v))
        else: raise HTTPException(400, f"unknown feature {f}")
    except (TypeError, ValueError):
        raise HTTPException(422, f"bad value for {f}: {v!r}")
    return {"ok": True}

@app.post("/trainer/teleport")
def trainer_teleport(body: dict):
    from fastapi import HTTPException
    try:
        x, y, z = float(body["x"]), float(body["y"]), float(body["z"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(422, "teleport needs numeric x,y,z")
    _trainer().teleport(x, y, z)
    return {"ok": True}

@app.get("/trainer/cheats.ini")
def trainer_cheats(names: str = "unlock_all,no_traffic"):
    from fastapi.responses import PlainTextResponse
    from pftrainer import cheats
    t = _trainer()
    ini = cheats.build_ini(cheats.GAME_ID, cheats.TITLE, t.base, names.split(","))
    return PlainTextResponse(ini)

def _weapons_inp(p):
    return _find_asset(p, "Data/Weapons/weapons.inp")

def _gunflash_files(p):
    return sorted(f for f in p.list_files()
                  if "/data/effects/gunflash" in f.replace("\\", "/").lower() and f.lower().endswith(".pspp3d"))

def _weapon_annotate(p, w):
    d = dict(w["pairs"])
    mrel = _weapons.model_rel(d.get("Model"))
    w["model"] = _find_asset(p, mrel) if mrel else None
    gf = _weapons.gunflash_name(d.get("MuzzleFlash"))
    w["gunflash"] = _find_asset(p, "Data/Effects/GunFlash" + gf + ".pspp3d") if gf else None
    return w

@app.get("/weapons")
def weapons_list():
    p = STATE["project"]
    if p is None:
        return _NO_PROJECT
    rel = _weapons_inp(p)
    if not rel:
        return {"weapons": [], "gunflash": []}
    ws = _weapons.list_weapons(p.wpath(rel).read_bytes())
    for w in ws:
        _weapon_annotate(p, w)
    return _clean({"weapons": ws, "gunflash": _gunflash_files(p), "inp": rel})

@app.get("/weapon")
def weapon_get(name: str):
    p = STATE["project"]
    if p is None:
        return _NO_PROJECT
    rel = _weapons_inp(p)
    if not rel:
        return JSONResponse(status_code=404, content={"error": "no weapons.inp"})
    for w in _weapons.list_weapons(p.wpath(rel).read_bytes()):
        if w["name"] == name:
            _weapon_annotate(p, w)
            w["help"] = _weapons.PARAM_HELP
            w["gunflash_files"] = _gunflash_files(p)
            return _clean(w)
    return JSONResponse(status_code=404, content={"error": "weapon not found"})

class WeaponSaveReq(BaseModel):
    name: str
    pairs: list

@app.post("/weapon/save")
def weapon_save(r: WeaponSaveReq):
    p = STATE["project"]
    if p is None:
        return _NO_PROJECT
    rel = _weapons_inp(p)
    if not rel:
        return JSONResponse(status_code=404, content={"error": "no weapons.inp"})
    try:
        out = _weapons.save_weapon(p.wpath(rel).read_bytes(), r.name, r.pairs)
    except KeyError as e:
        return JSONResponse(status_code=404, content={"error": str(e)})
    p.replace_file(rel, out)
    return {"ok": True}

def _veh_names():
    try:
        vs = _vehicles.list_vehicles(project=STATE["project"])
        m = {v["id"]: v["name"] for v in vs if "id" in v}
        return [m.get(i, "") for i in range(max(m) + 1)] if m else []
    except Exception:
        return []

@app.get("/mission/list")
def mission_list():
    p = STATE["project"]
    if p is None:
        return _NO_PROJECT
    rel = _find_asset(p, "Data/Missions.inp")
    cities = []
    if rel:
        try:
            cities = _mission.list_missions(p.wpath(rel).read_bytes())
        except Exception:
            pass
    return {"cities": cities, "modes": _mission.MODES}

@app.get("/mission")
def mission_get(city: str, mode: str = "Mission"):
    p = STATE["project"]
    if p is None:
        return _NO_PROJECT
    strel = _find_asset(p, "missionspp/%s/%s.stf" % (city, mode))
    if not strel:
        return JSONResponse(status_code=404, content={"error": "no %s.stf for %s" % (mode, city)})
    data = p.wpath(strel).read_bytes()
    names = [e["name"] for e in _stf.list_files(data)]
    mn = next((n for n in names if n.lower().endswith(mode.lower() + ".msp")), None)
    if not mn:
        return JSONResponse(status_code=404, content={"error": "no .MSP in stf"})
    scene = _mission.build_scene(_stf.extract(data, mn), _veh_names())
    # resolve a real model rel per vehicle (Data/Vehicles/<name>.psppve) so the 3D
    # scene can render the actual cars at their spawns instead of cone gizmos
    _mc = {}
    for v in scene.get("vehicles", []):
        nm = v.get("name")
        if not nm:
            continue
        if nm not in _mc:
            _mc[nm] = _find_asset(p, "Data/Vehicles/%s.psppve" % nm)
        if _mc[nm]:
            v["model"] = _mc[nm]
    # asset manifest: Resource.INP inside the stf + the global common-mission preload
    manifest = []
    rn = next((n for n in names if n.lower().endswith(".inp") and ("resource" in n.lower() or mode.lower() in n.lower())), None)
    if rn:
        manifest = _mission._ascii_paths(_stf.extract(data, rn))[:400]
    common = _find_asset(p, "Data/CommonMissionStuff.dat")
    common_assets = _mission._ascii_paths(p.wpath(common).read_bytes())[:400] if common else []
    land = _find_asset(p, "missionspp/%s/land.pspchunk" % city) or _find_asset(p, "missionspp/%s/Land.pspchunk" % city)
    return _clean({"city": city, "mode": mode, "stf": strel, "msp": mn, "scene": scene, "land": land,
                   "manifest": manifest, "common": common_assets, "stf_file_count": len(names)})

from pflib import reachability as _reach
_REACH = None
def _reach_analyzer():
    global _REACH
    if _REACH is None:
        _REACH = _reach.Analyzer()   # the EBOOT path list in the user data dir, if any
    return _REACH


def _edited_rels(p):
    """Files in working/ that differ from the pristine snapshot (size or newer mtime).
    Excludes the top-level archives + any .stf that is just a repacked container
    (those are build artifacts, not user edits — the user's edits live inside their
    __unpacked mounts)."""
    if p.lazy:
        return p.edited_rels()      # compared with the image bytes (no pristine copy)
    try:
        paks = set(p._meta_data().get("paks", []))
    except Exception:
        paks = set()
    out = []
    for dp, _dirs, fs in os.walk(p.working):
        for f in fs:
            wf = os.path.join(dp, f)
            rel = os.path.relpath(wf, p.working).replace("\\", "/")
            if rel in paks:
                continue                                   # the repacked ALL.PAK/MusicPSP.pak
            if rel.lower().endswith(".stf") and os.path.isdir(wf + MOUNT_SUFFIX):
                continue                                   # a mounted+repacked level bundle
            pf = p.pristine / rel
            try:
                if not pf.exists():
                    out.append(rel); continue
                ws = os.stat(wf); ps = pf.stat()
                if ws.st_size != ps.st_size or ws.st_mtime > ps.st_mtime + 1:
                    out.append(rel)
            except OSError:
                pass
    return out


def _resolve_redirect(p, v):
    """Map a verdict's logical redirect (game-relative path) to the real project rel
    (mount-prefixed, real case) so the UI can open it. Falls back to the logical path."""
    if p is not None and v.get("redirect"):
        real = _find_asset(p, v["redirect"])
        if real:
            v["redirect"] = real
    return v


@app.get("/reachability")
def reachability_get(rel: str):
    """Will an edit to this file actually reach the game? (LOADED / SHADOWED / ...)"""
    return _resolve_redirect(STATE["project"], _reach_analyzer().classify(rel))


@app.get("/reachability/report")
def reachability_report():
    """Classify every edited file vs the game's load logic — surfaces edits that
    will NOT take effect in-game (shadowed by an atlas / unreferenced)."""
    p = STATE["project"]
    if p is None:
        return _NO_PROJECT
    a = _reach_analyzer()
    edits = []
    for rel in _edited_rels(p):
        v = _resolve_redirect(p, a.classify(rel))
        edits.append({"rel": rel, **v})
    problems = [e for e in edits if e["status"] in ("SHADOWED_BY", "UNREFERENCED")]
    from collections import Counter
    return _clean({"edited": len(edits), "items": edits,
                   "by_status": dict(Counter(e["status"] for e in edits)),
                   "problems": problems,
                   "eboot_source": a.source})


GUIDES_DIR = os.path.join(os.path.dirname(__file__), "guides")


@app.get("/guides")
def guides_list():
    """Table of contents for the in-editor modding guides (bundled markdown)."""
    import json
    try:
        with open(os.path.join(GUIDES_DIR, "index.json"), encoding="utf-8") as f:
            return {"topics": json.load(f)}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/guide")
def guide_get(id: str, lang: str = "en"):
    """One guide's markdown, by id + language (en/ru). Falls back to en."""
    if lang not in ("en", "ru") or not id.replace("-", "").isalnum():
        return JSONResponse(status_code=400, content={"error": "bad guide id/lang"})
    path = os.path.join(GUIDES_DIR, lang, id + ".md")
    if not os.path.isfile(path):
        path = os.path.join(GUIDES_DIR, "en", id + ".md")   # missing translation -> en
    if not os.path.isfile(path):
        return JSONResponse(status_code=404, content={"error": "guide not found"})
    with open(path, encoding="utf-8") as f:
        return {"id": id, "lang": lang, "markdown": f.read()}


# ── Mod patch dialog: install the mod runtime as a plugin and the bundled mods (pflib.kit,
# pflib.loader_install through pflib.memstick.apply). No EBOOT, the game image is not changed. ──
from pflib import kit as _kit

STATE.setdefault("identify", None)
STATE.setdefault("patch", None)


def _start_job(title, fn, slot):
    if PROGRESS["busy"]:
        return JSONResponse(status_code=409, content={"error": "busy"})
    PROGRESS.update(pct=0, msg=title, busy=True, error=None, cancellable=False, cancelled=False)
    STATE[slot] = None

    def cb(m, f):
        PROGRESS.update(msg=m, pct=int(f * 100))

    def work():
        try:
            STATE[slot] = {"ok": True, "result": fn(cb)}
            PROGRESS.update(msg="Done", pct=100, busy=False)
        except _kit.KitError as e:
            STATE[slot] = {"ok": False, "error": str(e)}
            PROGRESS.update(error=str(e), msg="Refused", busy=False)
        except Exception as e:
            STATE[slot] = {"ok": False, "error": str(e)}
            PROGRESS.update(error=str(e), msg="Error", busy=False)
            import traceback; traceback.print_exc()
    threading.Thread(target=work, daemon=True).start()
    return {"started": True}


def _default_kit():
    return _kit.default_kit() or ""


@app.get("/patch/options")
def patch_options(kit: str = "", image: str = ""):
    """Patch dialog defaults: the kit (the one the user chose: a folder, kit.json or the downloaded .zip;
    else $PF_PATCH_KIT or a kit next to the tool), what the kit can install as a plugin and where (found
    automatically)."""
    given = kit.strip()
    info, err, k = None, None, None
    kit = ""
    try:
        kit = _kit.resolve(given) if given else _default_kit()
    except _kit.KitError as e:
        err = str(e)
    if kit:
        try:
            k = _kit.load_kit(kit)
            info = {"path": str(k.path), "build": k.build, "title": k.title, "files": k.hashes()}
        except _kit.KitError as e:
            err = str(e)
    elif not err:
        err = _kit.NO_KIT
    out = {"kit": info, "kit_error": err, "kit_path": kit, "kit_given": bool(given),
           "plugin": _plugin_status(kit if k is not None else ""), "private": _private_tools()}
    return out


def _private_tools():
    """The public dialog offers only Install mods."""
    return False


# Install mods: the runtime as a plugin on the memory stick. Whether it is offered comes from the kit
# (plugin loader in PFMODS.PRX; PFK.PRX for a PSP), where to install from pflib.stickfind.
NO_PLUGIN = "This kit cannot install the mod runtime as a plugin"
_TARGET = {"ppsspp": "ppsspp", "psp": "cfw"}


def _plugin_status(kit):
    from pflib import stickfind as _stickfind
    sup = _kit.plugin_support(kit)
    try:
        places = _stickfind.find_places()
    except Exception as e:                       # discovery never breaks the dialog
        print(f"[patch] place search failed: {e}", flush=True)
        places = []
    for p in places:
        p["ready"] = sup[_TARGET[p["kind"]]]
    ready = sup["ppsspp"] or sup["cfw"]
    note = "" if ready else (_kit.NO_KIT if not kit else NO_PLUGIN + ": " + sup["reason"])
    return {"ready": ready, "ppsspp": sup["ppsspp"], "cfw": sup["cfw"],
            "note": note, "detail": sup["reason"], "places": places}


class PluginReq(BaseModel):
    root: str
    kind: str = "ppsspp"            # place kind from /patch/options: ppsspp | psp
    device: str = "ms0"
    kit: str = ""
    enabled: bool = True
    mods: dict = {}                 # bundled mods to install: {id: {"enabled": true, "values": {...}}}
    remove: list = []               # bundled mods to take off (our package files only)
    force: bool = False


@app.post("/patch/install")
def patch_install(r: PluginReq):
    """Install mods at a place found by /patch/options (or chosen with Browse)."""
    if r.kind not in _TARGET:
        return JSONResponse(status_code=400, content={"error": "unknown place kind %r" % r.kind})
    try:
        kit = _kit.resolve(r.kit) if r.kit.strip() else _default_kit()
    except _kit.KitError as e:
        return JSONResponse(status_code=409, content={"error": "kit: %s" % e})
    sup = _kit.plugin_support(kit)
    target = _TARGET[r.kind]
    if r.enabled and not sup[target]:
        return JSONResponse(status_code=409, content={"error": sup["reason"] or NO_PLUGIN})
    loader = {"target": target, "device": r.device, "enabled": r.enabled, "kit": kit}
    try:
        return _memstick.apply(r.root, {"fps": None, "mods": r.mods, "remove": r.remove, "loader": loader},
                               force=r.force)
    except (_memstick.StickError, OSError) as e:
        return JSONResponse(status_code=400, content={"error": str(e)})




# Mod package panel: copies in ALL.PAK and mission STF, PFMOD 1 export (web/pfmod_api.py).
# Installed before the static mount at '/', which would otherwise answer these paths.
from web import pfmod_api as _pfmod_api
_pfmod_api.install(app, STATE, PROGRESS)
# Game profile (PF1 / PFEJ): /capabilities, /profile (web/pfej_api.py).
from web import pfej_api as _pfej_api
_pfej_api.install(app, STATE, PROGRESS)

_here = os.path.dirname(__file__)
app.mount("/", StaticFiles(directory=os.path.join(_here, "static"), html=True), name="static")
