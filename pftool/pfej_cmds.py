"""Game-profile and STF commands (PF1 and Pursuit Force: Extreme Justice).

  python -m pftool.pfej_cmds profile <image|projdir> [--json]
  python -m pftool.pfej_cmds stf-ls <stf> [--json]
  python -m pftool.pfej_cmds stf-unpack <stf> <dir>
  python -m pftool.pfej_cmds stf-pack <orig.stf> <dir> <out.stf> [--add-new] [--remove NAME ...] [--raw|--gzip]
  python -m pftool.pfej_cmds stf-convert <in.stf> <out.stf> --to head272|tail276 [--raw|--gzip]
  python -m pftool.pfej_cmds text-groups <projdir>
  python -m pftool.pfej_cmds text-export <projdir> <out.tsv> [--group KEY ...]
  python -m pftool.pfej_cmds text-import <projdir> <in.tsv>
  python -m pftool.pfej_cmds sub2srt <in.sub> <out.srt>
  python -m pftool.pfej_cmds srt2sub <orig.sub> <in.srt> <out.sub>
  python -m pftool.pfej_cmds inp-dump <in.inp> [<out.json>]
  python -m pftool.pfej_cmds inp-write <in.json> <out.inp> [--flavor pf1|pfej | --like <orig.inp>]
  python -m pftool.pfej_cmds surfaces-sync <projdir> [--all]

stf-pack replaces every catalog member that has a file under <dir> (same relative path, any
case), keeps the layout and wrapper of <orig.stf> unless --raw / --gzip is given; --add-new
appends files of <dir> that are not in the catalog.

text-export writes one row per string: key, id, lang, text (tab, CR, LF and backslash escaped as
\\t \\r \\n \\\\); text-import applies such rows (only files whose strings change are rewritten).
surfaces-sync writes the data PAK Surfaces.inp into every copy (mission STF) whose content equals
the original of the data PAK copy.
"""
import argparse
import json
import os
import sys

from pflib import inp_pfej as _inp_pfej, profile as _profile, script as _script, stf as _stf, sub as _sub, \
    textgrid as _textgrid


def _wrapper(a):
    return "raw" if a.raw else "gzip" if a.gzip else "auto"


def _dir_files(d):
    out = {}
    for dp, _dirs, fs in os.walk(d):
        for f in fs:
            full = os.path.join(dp, f)
            out[os.path.relpath(full, d).replace(os.sep, "/")] = full
    return out


def cmd_profile(a):
    path = a.target
    facts = {}
    if os.path.isdir(path):
        if os.path.exists(os.path.join(path, "project.json")):
            from pflib.project import Project
            p = Project.open_existing(path)
            prof = p.profile
            meta = p._meta_data()
            facts = {"kind": "project", "disc_id": meta.get("disc_id"), "schema": meta.get("schema", 1),
                     "source": "project.json" if meta.get("profile") else "detected"}
        else:
            w = os.path.join(path, "working")
            prof, facts = _profile.detect_dir(w if os.path.isdir(w) else path)
    else:
        prof, facts = _profile.detect(path)
    if a.json:
        print(json.dumps({"profile": prof.to_dict(), "facts": facts}, indent=1, default=str))
    else:
        print("%s  %s" % (prof.key, prof.title))
        print("disc id      %s" % (facts.get("disc_id") or "-"))
        print("detected by  %s" % (facts.get("source") or "-"))
        print("paks         %s" % ", ".join(prof.paks))
        print("stf          %s %s" % (prof.stf_layout, "/".join(prof.stf_wrappers)))
        print("capabilities %s" % ", ".join(sorted(prof.capabilities)))
        for w in list(facts.get("warnings") or []) + [n for n in prof.notes if n not in (facts.get("warnings") or [])]:
            print("note         %s" % w)
    return 0


def cmd_stf_ls(a):
    with open(a.stf, "rb") as f:
        data = f.read()
    m = _stf.parse(data)
    wrapper = "gzip" if m["gzip_header"] is not None else "raw"
    rows = [{"name": r["name"], "size": len(r["blob"])} for r in m["records"]]
    if a.json:
        print(json.dumps({"layout": m["layout"], "wrapper": wrapper, "gzip": m["gzip"], "count": len(rows),
                          "payload_len": m["payload_len"], "files": rows}, indent=1))
    else:
        print("%s %s, %d files, payload %d bytes" % (m["layout"], wrapper, len(rows), m["payload_len"]))
        for r in rows:
            print("%10d  %s" % (r["size"], r["name"]))
    return 0


def cmd_stf_unpack(a):
    with open(a.stf, "rb") as f:
        n = _stf.extract_all(f.read(), a.dir)
    print("unpacked %d files to %s" % (n, a.dir))
    return 0


def cmd_stf_pack(a):
    with open(a.orig, "rb") as f:
        orig = f.read()
    names = {_stf._key(f["name"]): f["name"] for f in _stf.list_files(orig)}
    removed = {_stf._key(r) for r in (a.remove or ())} & set(names)
    repl, add = {}, []
    for rel, full in sorted(_dir_files(a.dir).items()):
        with open(full, "rb") as fh:
            blob = fh.read()
        k = _stf._key(rel)
        if k in removed:
            continue
        if k in names:
            repl[names[k]] = blob
        elif a.add_new:
            add.append((rel.replace("/", "\\"), blob))
    out = _stf.repack(orig, repl, add=add, remove=sorted(removed), wrapper=_wrapper(a))
    with open(a.out, "wb") as f:
        f.write(out)
    print("packed %s (%d replaced, %d added, %d removed)" % (a.out, len(repl), len(add), len(removed)))
    return 0


def cmd_stf_convert(a):
    with open(a.src, "rb") as f:
        data = f.read()
    out = _stf.convert_layout(data, a.to, wrapper=_wrapper(a))
    with open(a.dst, "wb") as f:
        f.write(out)
    print("converted %s -> %s (%s)" % (a.src, a.dst, a.to))
    return 0


def _project(d):
    from pflib.project import Project
    return Project.open_existing(d)


def cmd_text_groups(a):
    p = _project(a.projdir)
    for g in _textgrid.list_groups(p):
        print("%-28s %5d  %-24s %s" % (g["category"], g["count"], g["name"], "/".join(g["langs"])))
        print("    key %s" % g["key"])
    return 0


def cmd_text_export(a):
    p = _project(a.projdir)
    rows = _textgrid.export_rows(p, set(a.group) if a.group else None)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write("key\tid\tlang\ttext\n")
        for key, i, lang, text in rows:
            f.write("%s\t%d\t%s\t%s\n" % (key, i, lang, _textgrid.escape_tsv(text)))
    print("exported %d strings to %s" % (len(rows), a.out))
    return 0


def cmd_text_import(a):
    p = _project(a.projdir)
    rows = []
    with open(a.tsv, encoding="utf-8-sig", newline="") as f:
        for n, line in enumerate(f):
            line = line.rstrip("\r\n")
            if not line or (n == 0 and line.startswith("key\t")):
                continue
            parts = line.split("\t", 3)
            if len(parts) != 4:
                print("line %d: expected key, id, lang, text" % (n + 1), file=sys.stderr)
                return 2
            rows.append((parts[0], int(parts[1]), parts[2], _textgrid.unescape_tsv(parts[3])))
    written = _textgrid.import_rows(p, rows)
    for rel in written:
        print("written %s" % rel)
    missing = _textgrid.missing_chars([r[3] for r in rows], _textgrid.font_charset(p))
    if missing:
        print("warning: not in the game fonts: %s" % "".join(missing), file=sys.stderr)
    print("%d rows, %d files rewritten" % (len(rows), len(written)))
    return 0


def cmd_sub2srt(a):
    with open(a.sub, "rb") as f:
        d = _sub.read(f.read())
    with open(a.srt, "w", encoding="utf-8", newline="\n") as f:
        f.write(_sub.to_srt(d))
    print("%d records -> %s" % (len(d["records"]), a.srt))
    return 0


def cmd_srt2sub(a):
    with open(a.orig, "rb") as f:
        orig = f.read()
    with open(a.srt, encoding="utf-8-sig") as f:
        recs = _sub.from_srt(f.read())
    if not recs:
        print("no SubRip records in %s" % a.srt, file=sys.stderr)
        return 2
    with open(a.out, "wb") as f:
        f.write(_sub.rebuild(orig, recs))
    print("%d records -> %s" % (len(recs), a.out))
    return 0


def _node_from(d):
    n = _script.Node(d.get("name"))
    n.pairs = [[k, v] for k, v in d.get("pairs", [])]
    n.children = [_node_from(c) for c in d.get("children", [])]
    return n


def cmd_inp_dump(a):
    with open(a.inp, "rb") as f:
        data = f.read()
    out = {"flavor": _inp_pfej.layout_flavor(data), "root": _script.parse(data).to_dict()}
    text = json.dumps(out, indent=1, ensure_ascii=False)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        print(text)
    return 0


def cmd_inp_write(a):
    with open(a.json, encoding="utf-8") as f:
        d = json.load(f)
    root = _node_from(d["root"] if "root" in d else d)
    if a.like:
        with open(a.like, "rb") as f:
            data = _inp_pfej.serialize_like(f.read(), root)
    else:
        flavor = a.flavor or d.get("flavor") or "pf1"
        data = _inp_pfej.write(root) if flavor == "pfej" else _script.serialize(root)
    with open(a.out, "wb") as f:
        f.write(data)
    print("wrote %s (%d bytes)" % (a.out, len(data)))
    return 0


def cmd_surfaces_sync(a):
    from pflib import copies as _copies, surfaces as _surfaces
    p = _project(a.projdir)
    mount = p.profile.data_pak_mount
    rels = [r for r in p.list_files() if mount in r.lower() and ".stf__unpacked/" not in r.lower()
            and _surfaces.is_surfaces(r)]
    if not rels:
        print("no Surfaces.inp in the data PAK", file=sys.stderr)
        return 1
    rel = rels[0]
    data = p.wpath(rel).read_bytes()
    try:
        original = p.read_bytes(rel, pristine=True)
    except OSError:
        original = None
    res = _copies.sync(p, _copies.logical(rel, p.profile), data, source_original=original,
                       include_variants=a.all, progress=lambda m, f: print(m, file=sys.stderr))
    counts = {}
    for c in res:
        k = c["result"].split(":")[0].split(" ")[0]
        counts[k] = counts.get(k, 0) + 1
        if c["result"].startswith("skipped"):
            print("skipped %s (%s)" % (c["scope"], c["result"]))
    print(", ".join("%s %d" % kv for kv in sorted(counts.items())))
    return 0


def _wrap_args(p):
    g = p.add_mutually_exclusive_group()
    g.add_argument("--raw", action="store_true", help="write the STF without gzip")
    g.add_argument("--gzip", action="store_true", help="write a gzip STF")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pftool.pfej_cmds")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("profile", help="which game / disc an image or project is")
    p.add_argument("target")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("stf-ls", help="list an STF (either layout)")
    p.add_argument("stf")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("stf-unpack")
    p.add_argument("stf")
    p.add_argument("dir")
    p = sub.add_parser("stf-pack", help="rebuild an STF from a folder, keeping layout and wrapper")
    p.add_argument("orig")
    p.add_argument("dir")
    p.add_argument("out")
    p.add_argument("--add-new", action="store_true", help="append files that are not in the catalog")
    p.add_argument("--remove", action="append", metavar="NAME", help="drop a member (repeatable)")
    _wrap_args(p)
    p = sub.add_parser("stf-convert", help="PF1 tail276 <-> PFEJ head272 container")
    p.add_argument("src")
    p.add_argument("dst")
    p.add_argument("--to", required=True, choices=list(_stf.LAYOUTS))
    _wrap_args(p)
    p = sub.add_parser("text-groups", help="string tables of a project (both games)")
    p.add_argument("projdir")
    p = sub.add_parser("text-export", help="every string as TSV rows key, id, lang, text")
    p.add_argument("projdir")
    p.add_argument("out")
    p.add_argument("--group", action="append", metavar="KEY", help="only this table (repeatable)")
    p = sub.add_parser("text-import", help="apply TSV rows key, id, lang, text")
    p.add_argument("projdir")
    p.add_argument("tsv")
    p = sub.add_parser("sub2srt", help="PFEJ movie subtitles -> SubRip")
    p.add_argument("sub")
    p.add_argument("srt")
    p = sub.add_parser("srt2sub", help="SubRip -> PFEJ .sub (pointer words kept from the original)")
    p.add_argument("orig")
    p.add_argument("srt")
    p.add_argument("out")
    p = sub.add_parser("inp-dump", help=".inp tree as JSON (+ byte layout flavor)")
    p.add_argument("inp")
    p.add_argument("out", nargs="?")
    p = sub.add_parser("inp-write", help="JSON tree -> .inp in the PF1 or PFEJ byte layout")
    p.add_argument("json")
    p.add_argument("out")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--flavor", choices=("pf1", "pfej"))
    g.add_argument("--like", metavar="ORIG", help="use the byte layout of this .inp")
    p = sub.add_parser("surfaces-sync", help="write the data PAK Surfaces.inp into its mission STF copies")
    p.add_argument("projdir")
    p.add_argument("--all", action="store_true", help="also copies with other content (e.g. an earlier edit)")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    return {"profile": cmd_profile, "stf-ls": cmd_stf_ls, "stf-unpack": cmd_stf_unpack,
            "stf-pack": cmd_stf_pack, "stf-convert": cmd_stf_convert, "text-groups": cmd_text_groups,
            "text-export": cmd_text_export, "text-import": cmd_text_import, "sub2srt": cmd_sub2srt,
            "srt2sub": cmd_srt2sub, "inp-dump": cmd_inp_dump, "inp-write": cmd_inp_write,
            "surfaces-sync": cmd_surfaces_sync}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
