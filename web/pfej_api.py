"""Game profile and PFEJ editors API (PF1 / Pursuit Force: Extreme Justice).

Mounted from web/server.py with install(app, STATE, PROGRESS). Routes:
  GET  /capabilities   {open, profile, game, title, capabilities, notes}; the client hides the PF1
                       hubs (tweaks, vehicles, weapons, ...) whose capability the profile lacks
  GET  /profile        the full GameProfile of the open project (+ disc_id from project.json)

  Text tables, both games (pflib.textgrid: PFEJ .datpsp UTF-16, PF1 Data/Text/*.dat):
  GET  /text/groups              {codec, langs, groups:[{key, name, dir, category, langs, count}]}
  GET  /text/grid?key=           id x language grid + characters the game fonts lack (PFEJ)
  POST /text/save {key, lang, strings}   one language file; the string count is locked

  Surfaces.inp (pflib.surfaces), written in the byte layout of the file and synced to every copy:
  GET  /surfaces                 {rel, node, surfaces:[{name, pairs}], keys, copies, edited}
  POST /surfaces/save {surfaces, sync}   write the data PAK copy; sync=true then writes every other
                       copy with the same content (mission STF are re-packed, background, PROGRESS)

  Movie subtitles .sub (pflib.sub, PFEJ data_psp/Movies/<movie>_<LANG>.sub):
  GET  /sub/list                 {movies:[{movie, langs, rels:{LANG: rel}}]}
  GET  /sub?rel=                 {rel, records:[{start, end, style, text}]}
  POST /sub/save {rel, records}  rewrite one file
  GET  /sub/srt?rel=             SubRip text;  POST /sub/srt {rel, srt}  import SubRip
"""
import math
import threading
import traceback

from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from pflib import copies as _copies, profile as _profile, sub as _sub, surfaces as _surfaces, \
    textgrid as _textgrid

STF_MOUNT = ".stf__unpacked/"


class TextSaveReq(BaseModel):
    key: str
    lang: str
    strings: list


class SurfacesSaveReq(BaseModel):
    surfaces: list
    sync: bool = True


class SubSaveReq(BaseModel):
    rel: str
    records: list


class SrtReq(BaseModel):
    rel: str
    srt: str


def _project_profile(p):
    prof = getattr(p, "profile", None)
    return prof if prof is not None else _profile.of(p)


def _finite(x):
    return x if isinstance(x, (int, float)) and math.isfinite(x) else 0.0


def _bad(msg, code=400):
    return JSONResponse(status_code=code, content={"error": str(msg)})


def _data_pak_files(p, suffix):
    mount = _project_profile(p).data_pak_mount
    return [rel for rel in p.list_files()
            if rel.lower().endswith(suffix) and mount in rel.lower() and STF_MOUNT not in rel.lower()]


def surfaces_rel(p):
    """The Surfaces.inp of the data PAK (the copy edited in the UI), or None."""
    for rel in _data_pak_files(p, "/" + _surfaces.FILE_NAME):
        return rel
    return None


def install(app, STATE, PROGRESS):
    def project_or_error():
        p = STATE.get("project")
        return p, (None if p is not None else _bad("no project open", 409))

    @app.get("/capabilities")
    def capabilities():
        p = STATE.get("project")
        if p is None:
            return {"open": False, "profile": None, "game": None, "title": None, "capabilities": [], "notes": []}
        prof = _project_profile(p)
        return {"open": True, "profile": prof.key, "game": prof.game, "title": prof.title,
                "capabilities": sorted(prof.capabilities), "notes": list(prof.notes)}

    @app.get("/profile")
    def profile_info():
        p = STATE.get("project")
        if p is None:
            return _bad("no project open", 409)
        prof = _project_profile(p)
        out = prof.to_dict()
        try:
            out["disc_id"] = p._meta_data().get("disc_id")
        except Exception:
            out["disc_id"] = None
        return out

    # ----------------------------- text -----------------------------
    @app.get("/text/groups")
    def text_groups():
        p, err = project_or_error()
        if err:
            return err
        return {"codec": _textgrid.codec(p), "langs": list(_project_profile(p).text_langs),
                "groups": _textgrid.list_groups(p)}

    @app.get("/text/grid")
    def text_grid(key: str):
        p, err = project_or_error()
        if err:
            return err
        try:
            g = _textgrid.load_grid(p, key)
        except KeyError:
            return _bad("no such text group", 404)
        except (OSError, ValueError) as e:
            return _bad(e)
        cs = _textgrid.font_charset(p)
        g["charset"] = cs["chars"] if cs else None
        g["missing"] = {l: _textgrid.missing_chars([r[j] for r in g["rows"]], cs)
                        for j, l in enumerate(g["langs"])} if cs else {}
        return g

    @app.post("/text/save")
    def text_save(r: TextSaveReq):
        p, err = project_or_error()
        if err:
            return err
        try:
            rel = _textgrid.save_lang(p, r.key, r.lang, r.strings)
        except (KeyError, ValueError) as e:
            return _bad(e)
        missing = _textgrid.missing_chars(r.strings, _textgrid.font_charset(p))
        return {"ok": True, "rel": rel, "missing": missing}

    # ----------------------------- surfaces -----------------------------
    @app.get("/surfaces")
    def surfaces_get():
        p, err = project_or_error()
        if err:
            return err
        rel = surfaces_rel(p)
        if not rel:
            return _bad("no Surfaces.inp in the data PAK", 404)
        try:
            out = _surfaces.read(p.wpath(rel).read_bytes())
        except ValueError as e:
            return _bad(e)
        out["rel"] = rel
        try:
            s = _copies.summary(p, _copies.logical(rel, _project_profile(p)))
            out["copies"], out["edited"] = len(s["copies"]), s["edited"]
        except Exception:
            out["copies"], out["edited"] = None, None
        return out

    @app.post("/surfaces/save")
    def surfaces_save(r: SurfacesSaveReq):
        p, err = project_or_error()
        if err:
            return err
        if PROGRESS.get("busy"):
            return _bad("busy", 409)
        rel = surfaces_rel(p)
        if not rel:
            return _bad("no Surfaces.inp in the data PAK", 404)
        before = p.wpath(rel).read_bytes()
        try:
            data = _surfaces.rebuild(before, r.surfaces)
        except (KeyError, TypeError, ValueError, IndexError) as e:
            return _bad(e)
        if data != before:
            p.replace_file(rel, data)
        if not r.sync:
            return {"ok": True, "rel": rel, "changed": data != before, "started": False}
        target = _copies.logical(rel, _project_profile(p))
        PROGRESS.update(pct=0, msg="Writing Surfaces.inp to its copies…", busy=True, error=None, result=None)

        def work():
            try:
                def cb(m, f):
                    PROGRESS.update(msg=m, pct=int(f * 100))
                # copies equal to the content before this save follow the edit; others are reported
                res = _copies.sync(p, target, data, source_original=before, progress=cb)
                PROGRESS.update(msg="Done", pct=100, busy=False,
                                result=[{"scope": x["scope"], "result": x["result"]} for x in res])
            except Exception as e:
                traceback.print_exc()
                PROGRESS.update(error=str(e), msg="Error", busy=False)
        threading.Thread(target=work, daemon=True).start()
        return {"ok": True, "rel": rel, "changed": data != before, "started": True}

    # ----------------------------- subtitles -----------------------------
    @app.get("/sub/list")
    def sub_list():
        p, err = project_or_error()
        if err:
            return err
        movies = {}
        for rel in _data_pak_files(p, ".sub"):
            base = rel.rsplit("/", 1)[-1][:-4]
            movie, _, lang = base.rpartition("_")
            if not movie:
                movie, lang = base, ""
            movies.setdefault(movie, {})[lang.upper()] = rel
        order = list(_project_profile(p).text_langs)
        out = []
        for movie in sorted(movies, key=str.lower):
            rels = movies[movie]
            langs = [l for l in order if l in rels] + sorted(l for l in rels if l not in order)
            out.append({"movie": movie, "langs": langs, "rels": {l: rels[l] for l in langs}})
        return {"movies": out}

    def _sub_path(p, rel):
        if not str(rel).lower().endswith(".sub"):
            raise ValueError("not a .sub file")
        return p.wfile(rel)

    @app.get("/sub")
    def sub_get(rel: str):
        p, err = project_or_error()
        if err:
            return err
        try:
            d = _sub.read(_sub_path(p, rel).read_bytes())
        except (OSError, ValueError) as e:
            return _bad(e)
        return {"rel": rel, "records": [{"start": _finite(x["start"]), "end": _finite(x["end"]),
                                         "style": x["style"], "text": x["text"]} for x in d["records"]]}

    def _sub_write(p, rel, records):
        orig = _sub_path(p, rel).read_bytes()
        recs = [{"start": float(x["start"]), "end": float(x["end"]), "style": int(x.get("style", 0)),
                 "text": str(x.get("text", ""))} for x in records]
        data = _sub.rebuild(orig, recs)
        if data != orig:
            p.replace_file(rel, data)
        return data != orig

    @app.post("/sub/save")
    def sub_save(r: SubSaveReq):
        p, err = project_or_error()
        if err:
            return err
        try:
            changed = _sub_write(p, r.rel, r.records)
        except (OSError, KeyError, TypeError, ValueError, AttributeError) as e:
            return _bad(e)
        return {"ok": True, "rel": r.rel, "changed": changed}

    @app.get("/sub/srt")
    def sub_srt(rel: str):
        p, err = project_or_error()
        if err:
            return err
        try:
            d = _sub.read(_sub_path(p, rel).read_bytes())
        except (OSError, ValueError) as e:
            return _bad(e)
        name = "".join(ch for ch in rel.replace("\\", "/").rsplit("/", 1)[-1][:-4] if ch.isalnum() or ch in "-_.") + ".srt"
        return Response(_sub.to_srt(d), media_type="text/plain; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="%s"' % name})

    @app.post("/sub/srt")
    def sub_srt_import(r: SrtReq):
        p, err = project_or_error()
        if err:
            return err
        recs = _sub.from_srt(r.srt)
        if not recs:
            return _bad("no SubRip records in the text")
        try:
            changed = _sub_write(p, r.rel, recs)
        except (OSError, ValueError) as e:
            return _bad(e)
        return {"ok": True, "rel": r.rel, "records": len(recs), "changed": changed}
