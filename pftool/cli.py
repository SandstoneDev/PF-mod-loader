import argparse, json, os, sys
from pflib.project import Project
from pflib import pak as _pak


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    ap = argparse.ArgumentParser(prog="pftool")
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("open"); o.add_argument("image"); o.add_argument("projdir")
    o.add_argument("--lazy", action="store_true", help="read only the image index; extract files when used or with 'export'")
    ex = sub.add_parser("export", help="lazy project: extract every image file into working/ (resumable)")
    ex.add_argument("projdir")
    l = sub.add_parser("ls"); l.add_argument("projdir")
    r = sub.add_parser("restore"); r.add_argument("projdir"); r.add_argument("rel")
    ra = sub.add_parser("restore-all"); ra.add_argument("projdir")
    b = sub.add_parser("build"); b.add_argument("projdir"); b.add_argument("out")
    pu = sub.add_parser("pak-unpack"); pu.add_argument("pak"); pu.add_argument("dir")
    pr = sub.add_parser("pak-repack"); pr.add_argument("dir"); pr.add_argument("orig"); pr.add_argument("out")
    rp = sub.add_parser("replace"); rp.add_argument("projdir"); rp.add_argument("rel"); rp.add_argument("newfile")
    tw = sub.add_parser("tweak"); tw.add_argument("projdir"); tw.add_argument("key"); tw.add_argument("value")
    tp = sub.add_parser("tweak-preset"); tp.add_argument("projdir"); tp.add_argument("name")
    te = sub.add_parser("tex-encode"); te.add_argument("png"); te.add_argument("orig"); te.add_argument("out")
    me = sub.add_parser("model-encode"); me.add_argument("orig"); me.add_argument("obj"); me.add_argument("out")
    ai = sub.add_parser("anim-info"); ai.add_argument("path")
    ri = sub.add_parser("rig-info"); ri.add_argument("path")
    tc = sub.add_parser("trainer-cheats"); tc.add_argument("--base", required=True); tc.add_argument("--out", required=True); tc.add_argument("--names", default="unlock_all,no_traffic")
    tp2 = sub.add_parser("trainer-probe"); tp2.add_argument("--host", default="127.0.0.1"); tp2.add_argument("--port", type=int, default=None)
    aw = sub.add_parser("at3-wav"); aw.add_argument("src"); aw.add_argument("dst"); aw.add_argument("--ffmpeg", default=None)
    be = sub.add_parser("bank-extract"); be.add_argument("vib"); be.add_argument("vdb"); be.add_argument("outdir")
    vr = sub.add_parser("vehicle-registry", help="list vehicles from the game's model files (no EBOOT needed)")
    vr.add_argument("path", help="project dir or unpacked game dir"); vr.add_argument("--json", action="store_true")
    vr.add_argument("--table-names", action="store_true", help="also read the level bundles for the game's vehicle identifiers")
    a = ap.parse_args(argv)
    if a.cmd == "open":
        Project.open(a.image, a.projdir, lazy=a.lazy)
        print("opened (index only) ->" if a.lazy else "opened ->", a.projdir)
    elif a.cmd == "export":
        p = Project.open_existing(a.projdir)
        if not p.lazy:
            print("already extracted:", a.projdir)
        else:
            shown = [-1]

            def _cb(m, f):
                pct = int(f * 100)
                if pct >= shown[0] + 5 or pct == 100:
                    shown[0] = pct
                    print("%3d%%  %s" % (pct, m), file=sys.stderr, flush=True)
            res = p.export_all(progress=_cb)
            print("exported %d files, %d bytes ->" % (res["files"], res["bytes"]), p.working)
    elif a.cmd == "ls":
        for f in Project(a.projdir).list_files(): print(f)
    elif a.cmd == "restore":
        Project(a.projdir).restore(a.rel); print("restored", a.rel)
    elif a.cmd == "restore-all":
        Project(a.projdir).restore_all(); print("restored all")
    elif a.cmd == "build":
        Project(a.projdir).build(a.out); print("built", a.out)
    elif a.cmd == "pak-unpack":
        _pak.unpack(a.pak, a.dir); print("unpacked")
    elif a.cmd == "pak-repack":
        _pak.repack(a.dir, a.orig, a.out); print("repacked", a.out)
    elif a.cmd == "replace":
        with open(a.newfile, "rb") as f:
            Project(a.projdir).replace_file(a.rel, f.read())
        print("replaced", a.rel)
    elif a.cmd == "tweak":
        from pflib import tweaks
        tweaks.set_value(Project(a.projdir), a.key, a.value); print("tweaked", a.key, "=", a.value)
    elif a.cmd == "tweak-preset":
        from pflib import tweaks
        tweaks.apply_preset(Project(a.projdir), a.name); print("applied preset", a.name)
    elif a.cmd == "tex-encode":
        from pflib import texture
        from PIL import Image
        with open(a.orig, "rb") as f:
            blob = texture.encode_pspptx(Image.open(a.png), f.read())
        with open(a.out, "wb") as f:
            f.write(blob)
        print("encoded", a.out)
    elif a.cmd == "model-encode":
        return _cmd_model_encode(a.orig, a.obj, a.out)
    elif a.cmd == "anim-info":
        return _cmd_anim_info(a.path)
    elif a.cmd == "rig-info":
        return _cmd_rig_info(a.path)
    elif a.cmd == "trainer-cheats":
        return _cmd_trainer_cheats(a.base, a.out, a.names)
    elif a.cmd == "trainer-probe":
        return _cmd_trainer_probe(a.host, a.port)
    elif a.cmd == "at3-wav":
        return _cmd_at3_wav(a.src, a.dst, a.ffmpeg)
    elif a.cmd == "bank-extract":
        return _cmd_bank_extract(a.vib, a.vdb, a.outdir)
    elif a.cmd == "vehicle-registry":
        from pflib import vehicle_registry_data
        return vehicle_registry_data.main([a.path] + (["--json"] if a.json else []) + (["--table-names"] if a.table_names else []))
    return 0


def _cmd_model_encode(orig, obj, out):
    from pflib import encode
    data = open(orig, "rb").read()
    verts = []
    for line in open(obj):
        p = line.split()
        if p and p[0] == "v":
            verts.append((float(p[1]), float(p[2]), float(p[3])))
    vmap = encode.build_vertex_map(data)
    submesh_ids = sorted({v["submesh"] for v in vmap})
    if len(verts) == len(vmap):
        groups = {sid: [] for sid in submesh_ids}
        for v, m in zip(verts, vmap):
            groups[m["submesh"]].append(v)
        submeshes = [groups[sid] for sid in submesh_ids]
    elif len(submesh_ids) <= 1:
        submeshes = [verts]
    else:
        print("ERROR: changed vertex count requires a single-submesh model")
        return 2
    result = encode.reencode(data, submeshes)
    open(out, "wb").write(result)
    print(f"wrote {out} ({len(verts)} verts)")
    return 0


def _cmd_anim_info(path):
    from pfmcp.core import pf_decode_anim
    res = pf_decode_anim(path)
    print(f"clips: {res['clip_count']}")
    for i, c in enumerate(res["clips"]):
        print(f"  clip {i}: duration={c['duration']:.2f}  channels={c['channel_count']}")
    return 0


def _cmd_rig_info(path):
    from pfmcp.core import pf_decode_rig
    res = pf_decode_rig(path)
    print(f"bones: {res['bone_count']}")
    for b in res["bones"]:
        print(f"  id={b['id']}  parent={b['parent']}  pos={b['pos']}")
    return 0


def _cmd_trainer_cheats(base, out, names):
    from pftrainer import cheats
    open(out, "w").write(cheats.build_ini(cheats.GAME_ID, cheats.TITLE, int(base, 16), names.split(",")))
    print("wrote", out)
    return 0


def _cmd_trainer_probe(host, port):
    try:
        from pftrainer.client import PPSSPPClient
        from pftrainer.trainer import Trainer
        client = PPSSPPClient(host, port)
        t = Trainer(client)
        base = t.calibrate()
        if base is None:
            print("calibration failed (is the game running + remote debugger on?)")
            return 1
        print(t.state())
        return 0
    except (OSError, Exception) as e:
        print(f"connection error: {e}")
        return 1




def _cmd_bank_extract(vib, vdb, outdir):
    from pflib import bank
    n = bank.bank_to_wavs(vib, vdb, outdir)
    print(f"extracted {n} wavs to {outdir}")
    return 0


def _cmd_at3_wav(src, dst, ffmpeg):
    try:
        from pflib import audio
        audio.at3_to_wav(src, dst, ffmpeg)
        print("wrote", dst)
        return 0
    except RuntimeError as e:
        print(e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
