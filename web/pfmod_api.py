"""Mod package panel API: copies of edited files (ALL.PAK and mission STF) and PFMOD 1 export.

Mounted from web/server.py with install(app, STATE, PROGRESS). Routes:
  GET  /pfmod/edited                 edited game files of the project, with kind, runtime check and copies
  GET  /pfmod/copies?rel=...         every copy of the file's logical path and its byte variant
  POST /pfmod/sync {rel, include_variants}   write the file into the other copies (background, PROGRESS)
  POST /pfmod/export {id, name, version, author, description, priority, out, rels}
"""
import os
import threading
import traceback

from fastapi.responses import JSONResponse
from pydantic import BaseModel

from pflib import copies as _copies, pfmod as _pfmod


class SyncReq(BaseModel):
    rel: str
    include_variants: bool = False


class ExportReq(BaseModel):
    id: str
    name: str = ""
    version: str = "1.0.0"
    author: str = "me"
    description: str = ""
    priority: int = 10
    out: str = ""
    rels: list


def _edited(project):
    """Working files that differ from pristine, inside ALL.PAK or a mounted STF (size/mtime first)."""
    if project.lazy:            # compared with the image bytes; same filter as below
        return [r for r in project.edited_rels()
                if _copies.PAK_MOUNT in r.lower() and not r.lower().endswith(".stf")]
    out = []
    for dp, _dirs, files in os.walk(project.working):
        for f in files:
            full = os.path.join(dp, f)
            rel = os.path.relpath(full, project.working).replace("\\", "/")
            low = rel.lower()
            if _copies.PAK_MOUNT not in low or low.endswith(".stf"):
                continue
            orig = project.pristine / rel
            try:
                a, b = os.stat(full), os.stat(orig)
            except OSError:
                out.append(rel)          # new file
                continue
            if a.st_size != b.st_size or a.st_mtime_ns != b.st_mtime_ns:
                with open(full, "rb") as x, open(orig, "rb") as y:
                    if x.read() != y.read():
                        out.append(rel)
    return sorted(out)


def install(app, STATE, PROGRESS):
    def project_or_error():
        p = STATE["project"]
        return p, (None if p is not None else JSONResponse(status_code=409, content={"error": "no project open"}))

    @app.get("/pfmod/edited")
    def pfmod_edited():
        p, err = project_or_error()
        if err:
            return err
        rows = []
        for rel in _edited(p):
            data = p.wpath(rel).read_bytes()
            target = _copies.logical(rel)
            kind = _pfmod.kind(target, len(data)) if target else None
            ok, why = _pfmod.valid(target, data) if kind else (False, "not a PFMOD 1 resource kind")
            s = _copies.summary(p, target) if target else {"copies": [], "variants": {}, "edited": 0}
            rows.append({"rel": rel, "target": target, "bytes": len(data), "kind": kind, "valid": ok,
                         "why": None if ok else why, "copies": len(s["copies"]), "copies_edited": s["edited"],
                         "variants": len(s["variants"])})
        return {"files": rows, "default_out": str(p.root / "packages")}

    @app.get("/pfmod/copies")
    def pfmod_copies(rel: str):
        p, err = project_or_error()
        if err:
            return err
        target = _copies.logical(rel)
        if not target:
            return JSONResponse(status_code=400, content={"error": "not a game data path"})
        try:
            src = p.wpath(rel).read_bytes()
            s = _copies.summary(p, target)
        except Exception as e:
            return JSONResponse(status_code=400, content={"error": str(e)})
        sha = _copies._sha(src)
        for c in s["copies"]:
            c["same_as_this"] = c["sha"] == sha
        return s

    @app.post("/pfmod/sync")
    def pfmod_sync(r: SyncReq):
        p, err = project_or_error()
        if err:
            return err
        if PROGRESS["busy"]:
            return JSONResponse(status_code=409, content={"error": "busy"})
        target = _copies.logical(r.rel)
        if not target:
            return JSONResponse(status_code=400, content={"error": "not a game data path"})
        data = p.wpath(r.rel).read_bytes()
        try:
            original = p.read_bytes(r.rel, pristine=True)
        except OSError:
            original = None
        PROGRESS.update(pct=0, msg="Syncing copies…", busy=True, error=None, result=None)

        def work():
            try:
                def cb(m, f):
                    PROGRESS.update(msg=m, pct=int(f * 100))
                res = _copies.sync(p, target, data, source_original=original,
                                   include_variants=r.include_variants, progress=cb)
                PROGRESS.update(msg="Done", pct=100, busy=False,
                                result=[{"scope": x["scope"], "result": x["result"]} for x in res])
            except Exception as e:
                traceback.print_exc()
                PROGRESS.update(error=str(e), msg="Error", busy=False)
        threading.Thread(target=work, daemon=True).start()
        return {"started": True}

    @app.post("/pfmod/export")
    def pfmod_export(r: ExportReq):
        p, err = project_or_error()
        if err:
            return err
        out = r.out or str(p.root / "packages")
        res = []
        for rel in r.rels:
            target = _copies.logical(rel)
            try:
                res.append((target, p.wfile(rel).read_bytes()))
            except (OSError, ValueError) as e:
                return JSONResponse(status_code=400, content={"error": "%s: %s" % (rel, e)})
        try:
            done = _pfmod.export(out, r.id, res, name=r.name or None, version=r.version, author=r.author,
                                 description=r.description or None, priority=r.priority)
        except ValueError as e:
            return JSONResponse(status_code=400, content={"error": str(e)})
        return done
