"""Render every vehicle model (.psppve) to PNG for a visual check of the decoder.

Usage:
    python tools/vehicle_gallery.py <Data/Vehicles dir> <out dir> [--label NAME] [--only A,B]
                                    [--pflib DIR] [--no-mirror]

For each model the script writes <out>/<label>/<Model>.png with three views
(3/4 front, side, top) rendered by a small software rasterizer (z-buffer,
textures from pflib.model.textured, simple lambert shade), plus a contact sheet
<out>/<label>_sheet.png. The pictures come from the user's own game files: keep
them out of the repository.

pflib is imported from the checkout this script belongs to, or from the
directory given with --pflib (useful to render the previous decoder for a
before/after comparison).
"""
import argparse
import base64
import io
import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

VIEW_W, VIEW_H = 300, 220
BG = (24, 26, 34)


def _load_pflib(path):
    root = Path(path) if path else Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    from pflib import model  # noqa: E402
    return model


def _tex_array(url):
    if not url:
        return None
    raw = base64.b64decode(url.split(",", 1)[1])
    return np.asarray(Image.open(io.BytesIO(raw)).convert("RGBA"), dtype=np.float32) / 255.0


def _look(eye, target):
    f = np.asarray(target, float) - np.asarray(eye, float)
    f /= np.linalg.norm(f)
    up = np.array([0.0, 1.0, 0.0])
    if abs(f @ up) > 0.99:
        up = np.array([0.0, 0.0, -1.0])
    r = np.cross(f, up); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return np.stack([r, u, f])


def _render(meshes, eye_dir, center, radius):
    """Orthographic render of all meshes looking along -eye_dir at center."""
    img = np.zeros((VIEW_H, VIEW_W, 3), np.float32)
    img[:] = np.array(BG, np.float32) / 255.0
    zbuf = np.full((VIEW_H, VIEW_W), np.inf, np.float32)
    eye = center + np.asarray(eye_dir, float) * radius * 3
    R = _look(eye, center)
    scale = min(VIEW_W, VIEW_H) * 0.46 / max(radius, 1e-6)
    light = np.array([0.4, 0.8, 0.45]); light /= np.linalg.norm(light)
    for m in meshes:
        V = np.asarray(m["verts"], np.float64)
        F = np.asarray(m["faces"], np.int64)
        if not len(V) or not len(F):
            continue
        UV = np.asarray(m["uvs"], np.float64) if m.get("uvs") and len(m["uvs"]) == len(V) else None
        tex = m.get("_tex")
        P = (V - center) @ R.T
        sx = VIEW_W / 2 + P[:, 0] * scale
        sy = VIEW_H / 2 - P[:, 1] * scale
        sz = P[:, 2]
        for a, b, c in F:
            if a == b or b == c or a == c:
                continue
            n = np.cross(V[b] - V[a], V[c] - V[a])
            ln = np.linalg.norm(n)
            if ln < 1e-12:
                continue
            shade = 0.45 + 0.55 * abs(n @ light) / ln
            x0, x1 = int(max(0, math.floor(min(sx[a], sx[b], sx[c])))), int(min(VIEW_W - 1, math.ceil(max(sx[a], sx[b], sx[c]))))
            y0, y1 = int(max(0, math.floor(min(sy[a], sy[b], sy[c])))), int(min(VIEW_H - 1, math.ceil(max(sy[a], sy[b], sy[c]))))
            if x0 > x1 or y0 > y1:
                continue
            xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            d = (sy[b] - sy[c]) * (sx[a] - sx[c]) + (sx[c] - sx[b]) * (sy[a] - sy[c])
            if abs(d) < 1e-9:
                continue
            w0 = ((sy[b] - sy[c]) * (xs - sx[c]) + (sx[c] - sx[b]) * (ys - sy[c])) / d
            w1 = ((sy[c] - sy[a]) * (xs - sx[c]) + (sx[a] - sx[c]) * (ys - sy[c])) / d
            w2 = 1 - w0 - w1
            inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not inside.any():
                continue
            z = w0 * sz[a] + w1 * sz[b] + w2 * sz[c]
            sub = zbuf[y0:y1 + 1, x0:x1 + 1]
            vis = inside & (z < sub)
            if tex is not None and UV is not None:
                u = w0 * UV[a, 0] + w1 * UV[b, 0] + w2 * UV[c, 0]
                v = w0 * UV[a, 1] + w1 * UV[b, 1] + w2 * UV[c, 1]
                th, tw = tex.shape[:2]
                tx = (np.floor(u * tw).astype(np.int64)) % tw
                ty = (np.floor(v * th).astype(np.int64)) % th
                col = tex[ty, tx]
                vis &= col[..., 3] > 0.3
                rgb = col[..., :3]
            else:
                c = m.get("color")                            # untextured: the material's own colour
                if c is not None and c[3] < 77:               # (nearly) clear glass: skip like alpha < 0.3
                    continue
                base_rgb = [x / 255.0 for x in c[:3]] if c is not None else [0.62, 0.64, 0.68]
                rgb = np.broadcast_to(np.array(base_rgb, np.float32), xs.shape + (3,))
            if not vis.any():
                continue
            sub[vis] = z[vis]
            img[y0:y1 + 1, x0:x1 + 1][vis] = rgb[vis] * shade
    return Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))


def render_model(model, data, shared=None, title="", mirror=True):
    meshes = model.textured(data, 0, 0, shared)
    if not meshes:
        meshes = [dict(m, tex=None) for m in model.decode(data)]
    for m in meshes:
        m["_tex"] = _tex_array(m.get("tex"))
        if mirror:  # game space is left-handed; mirror X like the web viewer does
            m["verts"] = [[-x, y, z] for x, y, z in m["verts"]]
    pts = np.asarray([v for m in meshes for v in m["verts"]], float) if meshes else np.zeros((1, 3))
    lo, hi = pts.min(0), pts.max(0)
    center = (lo + hi) / 2
    radius = float(np.linalg.norm(hi - lo) / 2) or 1.0
    views = [(1.0, 0.7, 1.2), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)]
    sheet = Image.new("RGB", (VIEW_W * 3, VIEW_H + 18), BG)
    for i, e in enumerate(views):
        e = np.asarray(e, float); e /= np.linalg.norm(e)
        sheet.paste(_render(meshes, e, center, radius), (i * VIEW_W, 18))
    size = hi - lo
    nv = sum(len(m["verts"]) for m in meshes)
    ImageDraw.Draw(sheet).text(
        (6, 3), "%s  %d v  %d meshes  size %.2f x %.2f x %.2f" % (title, nv, len(meshes), *size),
        fill=(210, 220, 230))
    return sheet


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("vehicles_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--label", default="after")
    ap.add_argument("--only", default="")
    ap.add_argument("--pflib", default="")
    ap.add_argument("--no-mirror", action="store_true",
                    help="draw raw game space (left-handed), as the viewer did before the fix")
    a = ap.parse_args(argv)
    model = _load_pflib(a.pflib)
    vdir, out = Path(a.vehicles_dir), Path(a.out_dir) / a.label
    out.mkdir(parents=True, exist_ok=True)
    shared_p = vdir / "shared.pspptb"
    shared = shared_p.read_bytes() if shared_p.exists() else None
    files = sorted(vdir.glob("*.psppve"))
    if a.only:
        keep = {s.strip().lower() for s in a.only.split(",")}
        files = [f for f in files if f.stem.lower() in keep]
    tiles = []
    for f in files:
        try:
            im = render_model(model, f.read_bytes(), shared, f.stem, not a.no_mirror)
        except Exception as e:  # keep going: one broken model must not stop the gallery
            im = Image.new("RGB", (VIEW_W * 3, VIEW_H + 18), (60, 20, 20))
            ImageDraw.Draw(im).text((6, 3), "%s: %s" % (f.stem, e), fill=(255, 200, 200))
        im.save(out / (f.stem + ".png"))
        tiles.append(im)
        print(f.stem, flush=True)
    if tiles:
        cols = 2
        rows = (len(tiles) + cols - 1) // cols
        tw, th = tiles[0].size
        sheet = Image.new("RGB", (tw * cols, th * rows), BG)
        for i, t in enumerate(tiles):
            sheet.paste(t, ((i % cols) * tw, (i // cols) * th))
        sheet.save(Path(a.out_dir) / (a.label + "_sheet.png"))


if __name__ == "__main__":
    main()
