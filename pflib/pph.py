"""
pflib.pph — Pursuit Force .pph collision-hull format (invisible walls, map
collision, prop/box hulls). Read-only decoder for a 3D collision viewer that
overlays gizmos on the level terrain (same world space as land.pspchunk /
Mission.msp — PSP-native Y-up world units, no transform needed to align).

=== REVERSE-ENGINEERING NOTES (IDA base 0, EBOOT.elf) ===
Loader chain (all addresses base 0):
  * LoadLevel @0x53ca8           — loads "Land.pph" then "Walls.pph"/"Race_Walls.pph"/
                                    "TimeTrial_Walls.pph" via LoadFileFromPak, then
                                    sub_19A418 to register the hull.
  * sub_19A418 @0x19a418         — .pph register entry; calls the parser sub_199080.
  * sub_199080 @0x199080         — THE per-body walker. Confirms the layout:
                                      a1[0] = body-pointer table base,
                                      a1[1] = body count (== container +0x04).
                                    For each body v4:  leaf = *(v4 + 0x0C);
                                    if *(v4 + 0x44) == 2 and *(u16*)(leaf + 0x04) == 13
                                    -> sub_1A05B0 (wall bake). So:
                                      body+0x0C = leaf pointer,
                                      body+0x44 = collision class,
                                      leaf+0x04 = leaf TYPE (u16).
  * sub_1A05B0 @0x1a05b0         — wall bake; reads leaf at body+0x0C, body+0x38 flag.
  * sub_1A1D14 @0x1a1d14         — wall height fix-up (leaf+0x14 -= 94, leaf+0x24 += 100):
                                    the wall AABB Y range is what the prism extrudes over.
  * sub_E2DCC  @0xe2dcc          — collision-pair table init; loads
                                    "Data\\Objects\\StandardBox.pph" as the unit-box template.

=== CONTAINER (version-1 format; 205/284 real .pph use this) ===
  +0x00 u32  reloc/load-base marker (baked VADDR, e.g. 0x0045FC10; NOT a size)
  +0x04 u32  body_count N
  +0x08 u32  version (== 1)            <- is_pph gate
  +0x0C u32  0
  +0x10 N x u32  body_offsets (from container base; variable stride => var-size bodies)

The other 79 real .pph are all Data\\Characters\\FullCharacter.pph, a DIFFERENT
"pob-style" layout (header +0x08 == 0x920, not 1). is_pph rejects it; parse raises;
the viewer skips it. (TODO: decode FullCharacter.pph if character hulls are ever needed.)

=== BODY (offsets from a body_offset) ===
  +0x0C u32       leaf pointer (file offset; 0 => empty body, skip)
  +0x38 u32       runtime flag dword (high bit toggled by the wall bake)
  +0x44 u32       collision class (2 for the active wall/box/terrain bodies)
  +0x50 f32[16]   WORLD matrix, row-major 4x4 (R0/R1/R2 upper-left 3x3, translation = row3)
  +0x90 f32[16]   INVERSE of the +0x50 matrix (row3 = negated translation)
  (StandardBox.pph, a degenerate unit template, instead carries a 0.012-scaled matrix
   at +0x50 and the identity at +0x90 — so we pick whichever candidate's 3x3 row-vectors
   are closest to unit length. That auto-selects the forward world matrix in both cases.)

=== LEAF (offsets from a leaf pointer) — leaf+0x04 u16 = type ===
  +0x00 u32   vtable/reloc ptr
  +0x04 u16   TYPE   (2 = box, 13 = wall, 14 = terrain)
  +0x06 u16   subtype/flags

  TYPE 2 — BOX (local, centered at origin; transform by the body world matrix):
    +0x10 f32[3]  half-extents (X, Y, Z).   (+0x08 f32[2] = collision skin margins.)

  TYPE 13 — WALL (a 2D polyline extruded vertically; verts are WORLD-SPACE already —
            verified: vert X/Z ranges == leaf AABB exactly, and do NOT match the body
            translation, so the body matrix is NOT applied to wall verts):
    +0x10 f32[3]  AABB max (X, Y, Z)
    +0x20 f32[3]  AABB min (X, Y, Z)        Y range = extrude bottom..top
    +0x30 u32     vertex-array file offset
    +0x34 u32     vertex count
    +0x38 u32     edge-normal array file offset (unit 2D normals; not drawn)
    vertex stride = 8 bytes: f32 X, f32 Z  (Y comes from the AABB min/max)

  TYPE 14 — TERRAIN (triangle/heightfield; world-space f32 vertex stream begins ~leaf+0x50,
            stride 16: X,Y,Z,pad — but the index/triangle table is not fully cracked).
            We approximate terrain as its AABB box mesh (see meshes()). The body world
            matrix is identity for terrain, so its verts are world-space too. (TODO:
            decode the type-14 triangle indices for an exact terrain mesh.)
"""
import math
import struct

MAX_COORD = 1.0e5   # drop un-relocated / wild coordinates (same gate as pflib.chunk)

VERSION = 1
LEAF_BOX = 2
LEAF_WALL = 13
LEAF_TERRAIN = 14
_TYPE_NAME = {LEAF_BOX: "box", LEAF_WALL: "wall", LEAF_TERRAIN: "terrain"}

# body field offsets
_B_LEAF = 0x0C
_B_CLASS = 0x44
_B_MAT0 = 0x50      # forward world matrix candidate
_B_MAT1 = 0x90      # inverse (forward, for the StandardBox unit template)

# leaf field offsets
_L_TYPE = 0x04
_L_BOX_HALF = 0x10
_L_WALL_MAX = 0x10
_L_WALL_MIN = 0x20
_L_WALL_VPTR = 0x30
_L_WALL_VCNT = 0x34


def _u16(d, o):
    return struct.unpack_from("<H", d, o)[0]


def _u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def _f3(d, o):
    return list(struct.unpack_from("<3f", d, o))


def _finite(seq):
    return all(math.isfinite(v) for v in seq)


def _sane(seq):
    return all(math.isfinite(v) and abs(v) <= MAX_COORD for v in seq)


# ---------------------------------------------------------------- sniff / header

def is_pph(data: bytes) -> bool:
    """True for a version-1 .pph collision hull (the wall/box/terrain container).

    Rejects FullCharacter.pph (the pob-style layout, +0x08 != 1) and non-.pph
    such as b"\\x00"*64."""
    if len(data) < 0x14:
        return False
    try:
        if _u32(data, 8) != VERSION:
            return False
        n = _u32(data, 4)
        if not (1 <= n <= 200000):
            return False
        if 0x10 + n * 4 > len(data):
            return False
        first = _u32(data, 0x10)
        return 0x10 <= first < len(data)
    except struct.error:
        return False


def _body_offsets(data: bytes):
    n = _u32(data, 4)
    offs = []
    for i in range(n):
        o = 0x10 + i * 4
        if o + 4 > len(data):
            break
        offs.append(_u32(data, o))
    return offs


def _iter_bodies(data: bytes):
    """Yield (body_off, leaf_off, leaf_type, end) for each decodable body.

    `end` is the next body offset (or EOF) — used to bound the terrain scan.
    Skips empty/out-of-range bodies and leaves silently."""
    n = len(data)
    offs = _body_offsets(data)
    # sorted offsets give each body's natural extent (variable-size bodies)
    ordered = sorted(o for o in offs if 0 < o < n)
    nxt = {}
    for i, o in enumerate(ordered):
        nxt[o] = ordered[i + 1] if i + 1 < len(ordered) else n
    for body in offs:
        if not (0 < body < n) or body + _B_CLASS + 4 > n:
            continue
        leaf = _u32(data, body + _B_LEAF)
        if leaf == 0 or not (0 < leaf < n) or leaf + 8 > n:
            continue
        ltype = _u16(data, leaf + _L_TYPE)
        yield body, leaf, ltype, nxt.get(body, n)


# --------------------------------------------------------------------- matrices

def _row_norm(m):
    """Average length of the upper-left 3x3 row vectors of a row-major mat4."""
    rows = ((m[0], m[1], m[2]), (m[4], m[5], m[6]), (m[8], m[9], m[10]))
    return sum(math.sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2]) for r in rows) / 3.0


def _read_mat(data, off):
    if off + 64 > len(data):
        return None
    m = list(struct.unpack_from("<16f", data, off))
    return m if _finite(m) else None


def _world_matrix(data, body):
    """Pick the forward world transform: the candidate whose 3x3 rows are closest
    to unit length (StandardBox stores it at +0x90, every other body at +0x50)."""
    best = None
    best_err = None
    for off in (_B_MAT0, _B_MAT1):
        m = _read_mat(data, body + off)
        if m is None:
            continue
        err = abs(_row_norm(m) - 1.0)
        if best is None or err < best_err:
            best, best_err = m, err
    return best


def _xform(m, p):
    """Apply a row-major mat4 to a point (row-vector convention: p * M)."""
    x, y, z = p
    return [x * m[0] + y * m[4] + z * m[8] + m[12],
            x * m[1] + y * m[5] + z * m[9] + m[13],
            x * m[2] + y * m[6] + z * m[10] + m[14]]


# ------------------------------------------------------------------- leaf decode

def _leaf_box(data, leaf):
    half = _f3(data, leaf + _L_BOX_HALF)
    if not _finite(half):
        return None
    return {"half_extents": [round(v, 4) for v in half]}


def _leaf_wall(data, leaf, n):
    amax = _f3(data, leaf + _L_WALL_MAX)
    amin = _f3(data, leaf + _L_WALL_MIN)
    vptr = _u32(data, leaf + _L_WALL_VPTR)
    vcnt = _u32(data, leaf + _L_WALL_VCNT)
    if not (_finite(amax) and _finite(amin)):
        return None
    if not (0 < vptr < n) or not (1 <= vcnt <= 100000):
        return None
    if vptr + vcnt * 8 > n:
        return None
    verts = []
    for i in range(vcnt):
        x, z = struct.unpack_from("<2f", data, vptr + i * 8)
        verts.append((x, z))
    return {"verts2d": verts, "y_min": amin[1], "y_max": amax[1]}


def _aabb_of(amin, amax):
    return [amin[0], amin[1], amin[2], amax[0], amax[1], amax[2]]


# terrain (type 14) vertex stream: begins at leaf+0x50, stride 16 (X,Y,Z,pad),
# world-space (the body matrix is identity). The triangle/index table is not
# cracked, so we bound a scan by the next body offset and take the min/max as the
# tile's world AABB. Capped so a multi-MB land.pph stays fast.
_L_TERRAIN_VERTS = 0x50
_TERRAIN_STRIDE = 16
_TERRAIN_SCAN_CAP = 60000


def _terrain_aabb(data, leaf, end):
    n = len(data)
    start = leaf + _L_TERRAIN_VERTS
    limit = (min(end, n) - start) // _TERRAIN_STRIDE
    limit = max(0, min(limit, _TERRAIN_SCAN_CAP))
    mnx = mny = mnz = None
    mxx = mxy = mxz = None
    for i in range(limit):
        o = start + i * _TERRAIN_STRIDE
        x, y, z = struct.unpack_from("<3f", data, o)
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            continue
        if abs(x) > MAX_COORD or abs(y) > MAX_COORD or abs(z) > MAX_COORD:
            continue
        if mnx is None:
            mnx = mxx = x
            mny = mxy = y
            mnz = mxz = z
        else:
            mnx, mxx = min(mnx, x), max(mxx, x)
            mny, mxy = min(mny, y), max(mxy, y)
            mnz, mxz = min(mnz, z), max(mxz, z)
    if mnx is None:
        return None
    return [mnx, mny, mnz, mxx, mxy, mxz]


def _body_aabb(data, leaf, ltype, end=None):
    """World AABB for a body, from its leaf.

      * wall (13)    -> the AABB stored at leaf+0x10 (max) / +0x20 (min).
      * terrain (14) -> derived by scanning the world-space vertex stream
                        (bounded by `end`, the next body offset).
    """
    if ltype == LEAF_WALL:
        amax = _f3(data, leaf + _L_WALL_MAX)
        amin = _f3(data, leaf + _L_WALL_MIN)
        if _finite(amax) and _finite(amin):
            return _aabb_of(amin, amax)
    elif ltype == LEAF_TERRAIN:
        if end is None:
            end = len(data)
        return _terrain_aabb(data, leaf, end)
    return None


# ------------------------------------------------------------------------- parse

def _parse_body(data, body, leaf, ltype, end):
    """Return a body dict or None (skip)."""
    mat = _world_matrix(data, body)
    out = {
        "type": _TYPE_NAME.get(ltype, "type%d" % ltype),
        "leaf_type": ltype,
        "collision_class": _u32(data, body + _B_CLASS),
        "leaf_offset": leaf,
        "transform": [round(v, 6) for v in mat] if mat else None,
        "aabb": None,
    }
    if mat is not None:
        out["position"] = [round(mat[12], 3), round(mat[13], 3), round(mat[14], 3)]

    aabb = _body_aabb(data, leaf, ltype, end)
    if ltype == LEAF_BOX:
        box = _leaf_box(data, leaf)
        if box is not None:
            out["half_extents"] = box["half_extents"]
            # world AABB from transformed box corners (axis-aligned approx)
            if mat is not None:
                he = box["half_extents"]
                corners = [_xform(mat, (sx * he[0], sy * he[1], sz * he[2]))
                           for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
                if all(_finite(c) for c in corners):
                    xs = [c[0] for c in corners]
                    ys = [c[1] for c in corners]
                    zs = [c[2] for c in corners]
                    aabb = [min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)]
    elif ltype == LEAF_WALL:
        w = _leaf_wall(data, leaf, len(data))
        if w is not None:
            out["n_verts"] = len(w["verts2d"])
            out["y_range"] = [round(w["y_min"], 3), round(w["y_max"], 3)]

    if aabb is not None and _finite(aabb):
        out["aabb"] = [round(v, 3) for v in aabb]
    return out


def parse(data: bytes) -> dict:
    """Parse a .pph into {count, bodies:[...]}. Tolerant: a body that fails to
    decode is skipped, never raised. Raises only if the file is not a v1 .pph."""
    if not is_pph(data):
        raise ValueError("not a .pph collision hull (version != 1)")
    bodies = []
    for body, leaf, ltype, end in _iter_bodies(data):
        try:
            b = _parse_body(data, body, leaf, ltype, end)
        except (struct.error, ValueError):
            b = None
        if b is not None:
            bodies.append(b)
    return {"count": len(bodies), "bodies": bodies}


# ---------------------------------------------------------- wireframe / gizmos

# the 12 edges of a unit cube as index pairs into the 8 corners (ordered as the
# triple loop sx,sy,sz over (-1,1))
_CUBE = [(-1, -1, -1), (-1, -1, 1), (-1, 1, -1), (-1, 1, 1),
         (1, -1, -1), (1, -1, 1), (1, 1, -1), (1, 1, 1)]
_CUBE_EDGES = [(0, 1), (0, 2), (0, 4), (1, 3), (1, 5), (2, 3),
               (2, 6), (3, 7), (4, 5), (4, 6), (5, 7), (6, 7)]


def _box_lines(mat, half):
    """12 world-space edges of a box: corners = world matrix applied to +-half."""
    if mat is None:
        return []
    corners = [_xform(mat, (sx * half[0], sy * half[1], sz * half[2]))
               for (sx, sy, sz) in _CUBE]
    segs = []
    for a, b in _CUBE_EDGES:
        ca, cb = corners[a], corners[b]
        if _sane(ca) and _sane(cb):
            segs.append([ca, cb])
    return segs


def _aabb_lines(aabb):
    """12 edges of an axis-aligned box from [minx,miny,minz,maxx,maxy,maxz]."""
    mnx, mny, mnz, mxx, mxy, mxz = aabb
    corners = [[mnx if sx < 0 else mxx, mny if sy < 0 else mxy, mnz if sz < 0 else mxz]
               for (sx, sy, sz) in _CUBE]
    segs = []
    for a, b in _CUBE_EDGES:
        if _sane(corners[a]) and _sane(corners[b]):
            segs.append([corners[a], corners[b]])
    return segs


def _wall_lines(data, leaf):
    """Prism edges of a wall: bottom polyline @Ymin + top polyline @Ymax +
    vertical risers. Verts are world-space (X,Z); Y from the leaf AABB."""
    w = _leaf_wall(data, leaf, len(data))
    if w is None:
        return []
    y0, y1 = w["y_min"], w["y_max"]
    if not (math.isfinite(y0) and math.isfinite(y1)):
        return []
    bottom = [[x, y0, z] for (x, z) in w["verts2d"]]
    top = [[x, y1, z] for (x, z) in w["verts2d"]]
    segs = []
    for i in range(len(bottom) - 1):
        if _sane(bottom[i]) and _sane(bottom[i + 1]):
            segs.append([bottom[i], bottom[i + 1]])
        if _sane(top[i]) and _sane(top[i + 1]):
            segs.append([top[i], top[i + 1]])
    for i in range(len(bottom)):              # vertical risers
        if _sane(bottom[i]) and _sane(top[i]):
            segs.append([bottom[i], top[i]])
    return segs


def lines(data: bytes) -> list:
    """World-space line segments [[x,y,z],[x,y,z]] for a wireframe gizmo.

      * box (type 2)    -> 12 transformed cube edges (EXACT)
      * wall (type 13)  -> extruded-prism edges, world-space verts (EXACT)
      * terrain (14) / other -> the body AABB box edges (APPROXIMATE), if known.

    Wild / non-finite coordinates are filtered out (|c| > 1e5)."""
    if not is_pph(data):
        return []
    segs = []
    for body, leaf, ltype, end in _iter_bodies(data):
        try:
            if ltype == LEAF_BOX:
                box = _leaf_box(data, leaf)
                if box is not None:
                    segs.extend(_box_lines(_world_matrix(data, body), box["half_extents"]))
            elif ltype == LEAF_WALL:
                segs.extend(_wall_lines(data, leaf))
            else:                                   # terrain (14) -> AABB box
                aabb = _body_aabb(data, leaf, ltype, end)
                if aabb is not None and _sane(aabb):
                    segs.extend(_aabb_lines(aabb))
        except (struct.error, ValueError):
            continue
    return segs


# ------------------------------------------------------------------------ meshes

def _box_mesh(mat, half):
    verts = [_xform(mat, (sx * half[0], sy * half[1], sz * half[2]))
             for (sx, sy, sz) in _CUBE]
    if not all(_sane(v) for v in verts):
        return None
    # 12 triangles (2 per face) over the 8 _CUBE corners
    faces = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
             [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
    return {"verts": [[round(c, 3) for c in v] for v in verts], "faces": faces}


def _aabb_mesh(aabb):
    mnx, mny, mnz, mxx, mxy, mxz = aabb
    verts = [[mnx if sx < 0 else mxx, mny if sy < 0 else mxy, mnz if sz < 0 else mxz]
             for (sx, sy, sz) in _CUBE]
    if not all(_sane(v) for v in verts):
        return None
    faces = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
             [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
    return {"verts": [[round(c, 3) for c in v] for v in verts], "faces": faces,
            "approx": True}


def meshes(data: bytes) -> list:
    """Triangle meshes [{verts, faces}] for solid rendering.

      * box (type 2)    -> exact transformed box mesh.
      * terrain (14) / other complex -> the body AABB as a box mesh, tagged
        {"approx": True} (the type-14 triangle table is not fully decoded).

    Walls are better drawn via lines(); they are not emitted here."""
    if not is_pph(data):
        return []
    out = []
    for body, leaf, ltype, end in _iter_bodies(data):
        try:
            if ltype == LEAF_BOX:
                box = _leaf_box(data, leaf)
                mat = _world_matrix(data, body)
                if box is not None and mat is not None:
                    m = _box_mesh(mat, box["half_extents"])
                    if m is not None:
                        out.append(m)
            elif ltype == LEAF_TERRAIN:
                aabb = _body_aabb(data, leaf, ltype, end)
                if aabb is not None and _sane(aabb):
                    m = _aabb_mesh(aabb)
                    if m is not None:
                        out.append(m)
            # walls intentionally skipped (use lines())
        except (struct.error, ValueError):
            continue
    return out


# -------------------------------------------------------------------------- info

def info(data: bytes) -> dict:
    """UI summary: {count, by_type:{name:n}, n_segments, bbox:[minx..maxz]|None}."""
    parsed = parse(data)
    by_type = {}
    for b in parsed["bodies"]:
        by_type[b["type"]] = by_type.get(b["type"], 0) + 1
    segs = lines(data)
    bbox = None
    pts = [p for s in segs for p in s]
    if pts:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        zs = [p[2] for p in pts]
        bbox = [round(min(xs), 3), round(min(ys), 3), round(min(zs), 3),
                round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)]
    return {"count": parsed["count"], "by_type": by_type,
            "n_segments": len(segs), "bbox": bbox}
