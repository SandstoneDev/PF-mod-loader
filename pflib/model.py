"""
pflib.model — PSP GE display-list decoder for .pspp3d files.

Ported from tools/pspp3d_to_obj.py. Returns JSON-friendly dicts instead of
tuples. The ONE behavioural difference vs the original tool: vptr == 0 is
allowed (the original rejected vptr <= 0; the real vertex buffer CAN sit at
offset 0 in a minimal / synthetic blob).

Public API
----------
decode(data: bytes) -> list[dict]
    Each dict has keys:
      verts : list of [x, y, z]  (floats, scaled)
      faces : list of [a, b, c]  (int indices, 0-based)
      uvs   : list of [u, v]     (floats; empty list when no tex coords)
"""
import math
import struct

SZ = [0, 1, 2, 4]
COLB = {0: 0, 4: 2, 5: 2, 6: 2, 7: 4}
VALID_CMD = {0x00, 0x01, 0x02, 0x04, 0x10, 0x12, 0x0B, 0x0F, 0x13, 0x16, 0x18, 0x1C}


def vtype_layout(v):
    """Decode PSP VTYPE word -> (layout dict, stride).

    layout keys: 'pos', 'tex', 'col', 'nrm', 'wt'  (only present when != 0)
    Each value: (byte_offset, type_code, byte_count)

    Morphing (VTYPE bits 18..20 = morph count - 1): every vertex holds that many
    complete copies of its attributes one after another, as the GE reads them
    (PPSSPP VertexDecoder: onesize * morphcount). The offsets in `layout` address
    the first copy (morph 0, the undeformed shape) and `stride` covers all copies.
    Vehicle bodies use 2 morphs (intact and crushed); the engine sets the weights
    from the mesh group (strip draw: MW0 = group+0x0C, MW1 = 1 - MW0; 1.0 in
    the files). Reading them with the one-copy stride shredded the hulls.
    """
    tex, col, nrm, pos = v & 3, (v >> 2) & 7, (v >> 5) & 3, (v >> 7) & 3
    wt, nwt = (v >> 9) & 3, ((v >> 14) & 7) + 1
    comps = [("wt", SZ[wt], SZ[wt] * nwt, wt),
             ("tex", SZ[tex], SZ[tex] * 2, tex),
             ("col", COLB.get(col, 0), COLB.get(col, 0), col),
             ("nrm", SZ[nrm], SZ[nrm] * 3, nrm),
             ("pos", SZ[pos], SZ[pos] * 3, pos)]
    off, maxal, lay = 0, 1, {}
    for nm, al, nb, code in comps:
        if nb == 0:
            continue
        if al:
            off = (off + al - 1) // al * al
            maxal = max(maxal, al)
        lay[nm] = (off, code, nb)
        off += nb
    one = (off + maxal - 1) // maxal * maxal if maxal else off
    return lay, one * vtype_morphs(v)


def vtype_morphs(v):
    """Number of morph targets stored per vertex (VTYPE bits 18..20, plus one)."""
    return ((v >> 18) & 7) + 1


def _find_lists(d):
    """Scan binary blob for PSP GE display lists.

    A list starts with a VTYPE command (0x12...) followed immediately by
    another valid GE command; it ends at RET (0x0B) or SIGNAL (0x0F).
    Only lists that contain at least one PRIM command are returned.
    """
    n = len(d)
    u = lambda o: struct.unpack_from("<I", d, o)[0]
    out, o = [], 0
    while o < n - 4:
        if (u(o) >> 24) == 0x12 and (u(o + 4) >> 24) in (0x10, 0x01, 0x04):
            k, prims, ok = o + 4, [], False
            while k <= n - 4:
                c = u(k) >> 24
                if c in (0x0B, 0x0F):
                    ok = True
                    break
                if c not in VALID_CMD:
                    break
                if c == 0x04:
                    prims.append(((u(k) >> 16) & 7, u(k) & 0xFFFF))
                k += 4
            if ok and prims:
                out.append({"list": o, "vtype": u(o) & 0xFFFFFF, "prims": prims})
                o = k + 4
                continue
        o += 4
    return out


def _scale(code, raw):
    """Scale a raw integer vertex component according to its PSP type code."""
    return raw / 128.0 if code == 1 else raw / 32768.0 if code == 2 else raw


def _faces(ptype, base, cnt):
    """Generate triangle face indices for a GE primitive.

    ptype 3 = triangle list, 4 = triangle strip, 5 = triangle fan.
    Returns list of [a, b, c] lists (0-based absolute indices).
    """
    f = []
    if ptype == 3:
        for i in range(0, cnt - 2, 3):
            f.append([base + i, base + i + 1, base + i + 2])
    elif ptype == 4:
        for i in range(cnt - 2):
            f.append([base + i, base + i + 1, base + i + 2] if i % 2 == 0
                     else [base + i + 1, base + i, base + i + 2])
    elif ptype == 5:
        for i in range(1, cnt - 1):
            f.append([base, base + i, base + i + 1])
    return f


def _read_morph_pos(data, vptr, cnt, lay, stride, morphs, k):
    """Positions of morph copy `k` (0 = first) for `cnt` vertices. Each of the
    `morphs` copies is stride // morphs bytes long and repeats the whole layout."""
    one = stride // max(1, morphs)
    pos_off, pos_code, _ = lay["pos"]
    out = []
    for i in range(cnt):
        bo = vptr + i * stride + k * one + pos_off
        if pos_code == 3:
            out.append(list(struct.unpack_from("<3f", data, bo)))
        else:
            fmt = "<3b" if pos_code == 1 else "<3h"
            out.append([_scale(pos_code, c) for c in struct.unpack_from(fmt, data, bo)])
    return out


def _read_prim(data, vptr, cnt, lay, stride):
    """Read `cnt` interleaved vertices starting at file offset `vptr`.

    Returns (verts, uvs): verts is a list of [x, y, z] (scaled), uvs is a list
    of [u, v] ([] when the layout has no tex coords). Shared by the prelist
    decoder (`decode`) and the block decoder (`decode_blocks`).
    """
    pos_off, pos_code, _ = lay["pos"]
    tex = lay.get("tex")
    verts, uvs = [], []
    for i in range(cnt):
        bo = vptr + i * stride
        if pos_code == 3:
            x, y, z = struct.unpack_from("<3f", data, bo + pos_off)
        else:
            fmt = "<3b" if pos_code == 1 else "<3h"
            x, y, z = (_scale(pos_code, c)
                       for c in struct.unpack_from(fmt, data, bo + pos_off))
        verts.append([x, y, z])
        if tex:
            to, tc, _ = tex
            if tc == 3:
                uu, vv = struct.unpack_from("<2f", data, bo + to)
            elif tc == 1:
                uu, vv = (c / 128.0 for c in struct.unpack_from("<2B", data, bo + to))  # unsigned u8
            else:
                uu, vv = (c / 32768.0 for c in struct.unpack_from("<2h", data, bo + to))
            uvs.append([uu, vv])
    return verts, uvs


def decode(data: bytes) -> list:
    """Decode a .pspp3d blob into a list of mesh dicts.

    Each returned dict:
      {
        "verts": [[x, y, z], ...],   # floats, scaled from raw integer coords
        "faces": [[a, b, c], ...],   # triangle indices (0-based)
        "uvs":   [[u, v], ...],      # texture coords; [] when absent
      }

    Key difference from the original tool: vptr == 0 is accepted (the vertex
    buffer may legitimately start at offset 0 in a minimal blob).
    """
    n = len(data)
    u = lambda o: struct.unpack_from("<I", data, o)[0]
    meshes = []
    for info in _find_lists(data):
        lay, stride = vtype_layout(info["vtype"])
        if "pos" not in lay:
            continue
        G = len(info["prims"])
        ga = info["list"] - 8 * G
        if ga < 0:
            continue
        verts, uvs, faces = [], [], []
        try:
            for gi, (ptype, cnt) in enumerate(info["prims"]):
                vptr = u(ga + 8 * gi + 4)
                # Allow vptr == 0 (vertex buffer at start of blob).
                # Original tool rejected vptr <= 0; we relax that.
                if cnt < 1 or vptr < 0 or vptr + cnt * stride > n:
                    continue
                base = len(verts)
                rv, ru = _read_prim(data, vptr, cnt, lay, stride)
                verts += rv
                uvs += ru
                faces += _faces(ptype, base, cnt)
        except Exception:
            pass
        if verts:
            meshes.append({"verts": verts, "faces": faces, "uvs": uvs})
    return meshes


# ---------------------------------------------------------------------------
# Block mode — GE BASE+VADDR addressed lists (cooked .pspchunk terrain).
#
# Cooked terrain emits GE lists whose vertex pointer is a *runtime* address
# encoded as BASE(0x10)+VADDR(0x01): full_va = (base_payload << 8) | vaddr_low.
# That address has no fixed offset to the file, but within a contiguous block
# of lists the relocation is constant. Each block is anchored by a leading
# pointer-table entry {count@list-8, file_offset@list-4}; the block delta is
#   delta = full_va(first prim) - u32(anchor_list - 4)
# and every prim's file offset is full_va - delta. This recovers the ~40% of
# terrain lists that the prelist path (decode) addresses incorrectly.
#
# Block mode is used ONLY by chunk.decode (which filters wild coords). It is
# NOT merged into decode() because it regresses vehicle/.pspp3d geometry, which
# the prelist path already decodes correctly.
# ---------------------------------------------------------------------------

def _scan_lists_ge(d):
    """Yield GE display lists with per-prim full VADDR + table-anchor info.

    Each record: {off, vtype, anchored, base_file, prims:[(ptype, count, full_va)]}.
    full_va = (BASE_payload << 8) | (VADDR_low & 0xFFFFFF) per the PSP GE rule.
    """
    n = len(d)
    u = lambda o: struct.unpack_from("<I", d, o)[0]
    o = 0
    while o < n - 4:
        if (u(o) >> 24) == 0x12 and (u(o + 4) >> 24) in (0x10, 0x01, 0x04):
            vtype = u(o) & 0xFFFFFF
            k, base_payload, vaddr_low, prims, ok = o + 4, 0, 0, [], False
            while k <= n - 4:
                w = u(k)
                c = w >> 24
                if c in (0x0B, 0x0F):
                    ok = True
                    break
                if c not in VALID_CMD and c != 0x05:
                    break
                if c == 0x10:
                    base_payload = w & 0xFFFFFF
                elif c == 0x01:
                    vaddr_low = w & 0xFFFFFF
                elif c == 0x04:
                    full_va = (base_payload << 8) | (vaddr_low & 0xFFFFFF)
                    prims.append(((w >> 16) & 7, w & 0xFFFF, full_va))
                k += 4
            if ok and prims:
                anchored = (o >= 8 and 0 < u(o - 8) < 0x100
                            and 0 < u(o - 4) < n and (u(o - 4) & 0xF) == 0)
                yield {"off": o, "vtype": vtype, "anchored": anchored,
                       "base_file": u(o - 4) if o >= 4 else 0, "prims": prims}
                o = k + 4
                continue
        o += 4


def _find_blocks(d):
    """Group GE lists into relocation blocks. A block opens at a table-anchored
    list and absorbs following non-anchored continuation lists."""
    blocks, cur = [], None
    for L in _scan_lists_ge(d):
        if L["anchored"]:
            cur = {"base_file": L["base_file"], "lists": [L]}
            blocks.append(cur)
        elif cur is not None:
            cur["lists"].append(L)
    return blocks


def _prelist_prims(data):
    """Set of (vptr, count) keys the prelist `decode` path actually emits.
    Used by chunk.decode to dedup block-mode lists already covered by prelist."""
    n = len(data)
    u = lambda o: struct.unpack_from("<I", data, o)[0]
    seen = set()
    for info in _find_lists(data):
        lay, stride = vtype_layout(info["vtype"])
        if "pos" not in lay:
            continue
        G = len(info["prims"])
        ga = info["list"] - 8 * G
        if ga < 0:
            continue
        for gi, (ptype, cnt) in enumerate(info["prims"]):
            vptr = u(ga + 8 * gi + 4)
            if cnt < 1 or vptr < 0 or vptr + cnt * stride > n:
                continue
            seen.add((vptr, cnt))
    return seen


def decode_blocks(data: bytes) -> list:
    """Decode BASE+VADDR block-addressed GE lists (cooked terrain).

    Returns one mesh dict per GE list, each carrying a hidden `_prims` key
    (list of (vptr, count)) so chunk.decode can dedup vs the prelist path.
    Wild/garbage meshes from bad block deltas are left for the caller's
    coordinate filter to drop.
    """
    n = len(data)
    meshes = []
    for blk in _find_blocks(data):
        first = blk["lists"][0]
        if not first["prims"]:
            continue
        base_va = first["prims"][0][2]
        delta = base_va - blk["base_file"]
        for L in blk["lists"]:
            lay, stride = vtype_layout(L["vtype"])
            if "pos" not in lay:
                continue
            verts, uvs, faces, keys = [], [], [], []
            try:
                for (ptype, cnt, full_va) in L["prims"]:
                    vptr = full_va - delta
                    if cnt < 1 or vptr < 0 or vptr + cnt * stride > n:
                        continue
                    base = len(verts)
                    rv, ru = _read_prim(data, vptr, cnt, lay, stride)
                    verts += rv
                    uvs += ru
                    faces += _faces(ptype, base, cnt)
                    keys.append((vptr, cnt))
            except Exception:
                pass
            if verts:
                meshes.append({"verts": verts, "faces": faces, "uvs": uvs, "_prims": keys})
    return meshes


# ---------------------------------------------------------------------------
# VA-relocated decode for .pspp3d / .psppve / .pob (vehicles, props, frontend).
#
# These models store geometry as pre-built GE display lists whose vertex pointer
# is a RUNTIME virtual address full_va = (BASE_payload<<8)|VADDR_low (Pspp3d_Build
# DisplayList @0x18C9A8) — NOT a {count,vptr} prelist table. A single per-file
# relocation delta maps full_va -> file offset; the anchor is one of the model
# header pointers (the vertex-buffer ptr u32@+0x04). Vehicle positions are s16
# normalized to a unit cube, so the correct delta yields coords within ~±1.
# decode()/decode_blocks() are kept as-is for terrain; this is the model path.
# ---------------------------------------------------------------------------

def _list_map(data, model_base):
    """{display-list file offset -> (list, layout, stride)} for pos-bearing lists."""
    out = {}
    for L in _scan_lists_ge(data):
        if L["off"] < model_base:
            continue
        lay, stride = vtype_layout(L["vtype"])
        if "pos" in lay:
            out[L["off"]] = (L, lay, stride)
    return out


def _iter_submeshes(data, model_base, lmap):
    """Yield (matref, list, lay, stride, [(count, vptr_abs), ...]) per submesh.

    Submesh struct (16B, same as skin.py): matref@+0, group_array_ptr@+4,
    group_count@+8 (u16), display_list_ptr@+0x0C. The group array holds the real
    {count, vertexPtr} entries (vptr = model_base + (value & 0xFFFFFF)); the GE
    list only supplies prim types. Display-list pointer is model-relative
    (.psppve/.pspp3d) or file-absolute (.pob) — accept either."""
    n = len(data)
    u = lambda o: struct.unpack_from("<I", data, o)[0]
    uh = lambda o: struct.unpack_from("<H", data, o)[0]
    o = model_base
    while o + 16 <= n:
        dl = u(o + 0x0C)
        cand = model_base + (dl & 0xFFFFFF)
        hit = cand if cand in lmap else (dl if dl in lmap else None)
        if hit is not None:
            L, lay, stride = lmap[hit]
            gptr = model_base + (u(o + 4) & 0xFFFFFF)
            gcnt = uh(o + 8)
            groups = []
            if 0 < gptr < n and 0 < gcnt < 4096:
                for gi in range(gcnt):
                    ge = gptr + gi * 8
                    if ge + 8 > n:
                        break
                    cnt = u(ge)
                    vptr = model_base + (u(ge + 4) & 0xFFFFFF)
                    groups.append((cnt, vptr))
            yield u(o), L, lay, stride, groups
            o += 16
        else:
            o += 4


def _xform(v, w):
    """Apply a row-major 4x4 (16 floats, translation in row3) to a point using the
    PSP row-vector convention: v_world = x*row0 + y*row1 + z*row2 + row3."""
    x, y, z = v
    return (x * w[0] + y * w[4] + z * w[8]  + w[12],
            x * w[1] + y * w[5] + z * w[9]  + w[13],
            x * w[2] + y * w[6] + z * w[10] + w[14])


def _scaled(w, s):
    """Row-major 4x4 with its upper 3x3 multiplied by `s` (translation kept): the
    engine's Viewport::SetWorldMatrix (scales matrix rows 0..2)."""
    if s == 1.0:
        return w
    return [c * s for c in w[:12]] + list(w[12:])


def _vehicle_node_map(data):
    """Scene-graph placement of a .psppve vehicle (load-in-place, model_base 0).

    Returns a list of placements, one per drawn node:
    {node, world, cur, groups: [{dls, scale}, ...]} where `world` is the node's
    pre-baked WORLD matrix (16 floats, row-major), `groups` the node's mesh groups
    (display-list offsets + vertex scale) and `cur` the group the file selects.
    Vertices are stored in node-LOCAL space, quantized to the unit cube; the
    engine draws them with
        v_world = (v_local * scale) * world[0..2] + world[3]
    Returns [] for any file that doesn't match this layout (effects/.pob/synthetic)
    so other models are untouched.

    Chain (all values are file offsets, base 0):
      node-header = *(*(*(data+0x04)));  node-header+0x0C -> NODE_TABLE
      NODE_TABLE  = {u32 count, u32 ptrArray};  ptrArray[i] -> NODE
      NODE: LOCAL 4x4 @+0x00, WORLD 4x4 @+0x40, parent@+0x80, sibling@+0x84,
            child@+0x88, flags u32 @+0x8C, draw-enable byte @+0x91 (bit0),
            mesh-group count u8 @+0x92, current index u8 @+0x93,
            opacity object @+0x94 (runtime only), distance-fade object @+0x98,
            mesh-group table @+0x9C (one ptr per entry).
      MESH_GROUP: {u32 submeshArr, u16 submeshCount @+4, f32 scale @+8,
            f32 morph weight @+0x0C, material @+0x10}; submesh(16B): DL @+0x0C.

    Draw rules (Node::Draw and the strip mesh-group draw):
      * kind = (flags >> 28) & 7; kinds 1 and 4 draw the strip mesh group,
        2 and 3 are other renderers (not used by any shipped vehicle), 0 = empty node;
      * flags bit 0x10000 and byte +0x91 bit 0 must be set;
      * the drawn group is table[+0x93]; +0x92 is the number of groups, NOT the
        submesh count. The game switches +0x93 from the part's damage
        (0 intact, 1 damaged, 2 broken); every shipped file has 0;
      * the world matrix is node+0x40 scaled by the group's f32 @+8.
    One display list can be shared by several nodes (CivSUV wheel hubs), so the
    result is per node, not keyed by display list.
    """
    n = len(data)
    if n < 0x90:
        return []
    U = lambda o: struct.unpack_from("<I", data, o)[0] if 0 <= o and o + 4 <= n else 0
    H = lambda o: struct.unpack_from("<H", data, o)[0] if 0 <= o and o + 2 <= n else 0
    F = lambda o: struct.unpack_from("<f", data, o)[0] if 0 <= o and o + 4 <= n else 0.0

    def group(mg):
        if not (0 < mg and mg + 0x0C <= n):
            return None
        sarr, sc = U(mg), H(mg + 4)           # sc = real submesh count (NOT node+0x92)
        if not (0 < sarr and 0 < sc < 512):
            return None
        scale = F(mg + 8)
        if not (math.isfinite(scale) and 0.0 < scale < 1000.0):
            scale = 1.0
        dls = []
        for si in range(sc):
            sm = sarr + si * 16
            if sm + 16 > n:
                break
            dl = U(sm + 0x0C)
            if 0 < dl < n:
                dls.append(dl)
        return {"dls": dls, "scale": scale} if dls else None

    try:
        nh = U(U(U(4)))                       # node-header via the buf[1] chain
        if not (0 < nh and nh + 0x10 <= n):
            return []
        nt = U(nh + 0x0C)                     # NODE_TABLE ptr
        if not (0 < nt and nt + 8 <= n):
            return []
        count, arr = U(nt), U(nt + 4)
        if not (0 < count < 256 and 0 < arr and arr + count * 4 <= n):
            return []
        n0 = U(arr)                           # sanity: node[0] looks like an affine matrix
        if not (0 < n0 and n0 + 0x80 <= n) or abs(F(n0) - 1.0) > 0.06 or abs(F(n0 + 0x3C) - 1.0) > 0.06:
            return []
        out = []
        for ni in range(count):
            node = U(arr + ni * 4)
            if not (0 < node and node + 0xA0 <= n):
                continue
            flags = U(node + 0x8C)
            if ((flags >> 28) & 7) not in (1, 4) or not (flags & 0x10000) or not (data[node + 0x91] & 1):
                continue
            ngrp, cur = data[node + 0x92], data[node + 0x93]
            if cur >= ngrp:
                continue
            lodt = U(node + 0x9C)             # mesh-group table
            if not (0 < lodt and lodt + 4 * ngrp <= n):
                continue
            groups = [group(U(lodt + 4 * gi)) for gi in range(ngrp)]
            if groups[cur] is None:
                continue
            world = [F(node + 0x40 + 4 * k) for k in range(16)]
            out.append({"node": ni, "world": world, "cur": cur, "groups": groups})
        return out
    except Exception:
        return []


PART_MORPH = 0x4000      # part flag: 2-morph body, crushed by damage (no group switch)
PART_DETACH = 0x2000     # part flag: the game detaches the part when it reaches group 2


def vehicle_parts(data):
    """Damage table of a .psppve vehicle: {node index: u16 part flags}.

    Layout (file offsets, base 0): A = *(data+4) = {model0, model1, ?, ?, u32 part
    count @+0x10}; model0 = {node header, f32, pad, part entries @+0x0C}; entry =
    {s16 node (-1 = none), u16 flags}. model1 is a one-node far LOD. The game keeps a
    0..1 damage value per part, raised by hits near it; for flag PART_MORPH the
    body morph weight becomes 1 - damage, otherwise the node's group becomes
    (flags >> (2 * int(damage * 3))) & 3: one 2-bit group number per third of
    damage (and full damage). Returns {} when the file has no such table."""
    n = len(data)
    U = lambda o: struct.unpack_from("<I", data, o)[0] if 0 <= o and o + 4 <= n else 0
    try:
        A = U(4)
        m0, count = U(A), U(A + 0x10)
        ent = U(m0 + 0x0C)
        if not (0 < A and 0 < m0 and 0 < count < 512 and 0 < ent and ent + 4 * count <= n):
            return {}
        out = {}
        for i in range(count):
            node, flags = struct.unpack_from("<hH", data, ent + 4 * i)
            if node >= 0:
                out[node] = flags
        return out
    except Exception:
        return {}


def part_group(flags, damage):
    """Mesh group a non-morph part shows at `damage` (0..1), as the game picks it."""
    band = int(min(1.0, max(0.0, float(damage))) * 3)
    return (flags >> (2 * band)) & 3


def decode_va(data: bytes, model_base: int = 0, max_coord: float = 1.05,
              damage: float = 0.0, variants: bool = False, local: bool = False) -> list:
    """Decode a .pspp3d/.psppve/.pob model via the submesh group arrays (the real
    {count,vertexPtr} table at submesh+0x04), the way the engine reads it. Returns
    decode()-style mesh dicts (+ hidden _off/_matref). `model_base` = embedded
    model start (0 for loose .pspp3d/.psppve; u32@+0x54 for a .pob). Prims whose
    vertices fall outside the unit-cube tolerance are dropped.

    Vehicles only (.psppve, model_base 0):
      * `damage` 0..1 applies the same damage to every part, as the game does per
        part (vehicle_parts): 2-morph bodies blend toward the crushed shape and
        other parts switch to the group their damage table names;
      * `variants=True` also returns the node's other mesh groups (damage states)
        with `_state` = group index, `_states` = group count, `_default` = drawn
        by the file, `_part` = the node's part flags (or None); the crushed shape
        of group 0 comes as `_dmg` (posed verts);
      * `local=True` keeps the vertices in node space and gives the node matrix
        (row-major, group scale included) as `_world` (Blender import).
    Every mesh also carries `_vb` = [(vertex ptr, count), ...] of the prims it
    read and `_fmt` = (pos offset, pos code, stride, morph count), so an editor
    can write positions back in place (encode.reencode_vehicle).
    """
    n = len(data)
    lmap = _list_map(data, model_base)
    if not lmap:
        return []
    meshes = []
    for matref, L, lay, stride, groups in _iter_submeshes(data, model_base, lmap):
        prims = L["prims"]
        morphs = vtype_morphs(L["vtype"])
        # s8/s16 positions are normalized to the unit cube; float positions (VTYPE
        # pos code 3, some bus and helicopter bodies) are plain model units.
        lim = max_coord if lay["pos"][1] != 3 else 1.0e4
        verts, uvs, faces, m1, vb = [], [], [], [], []
        try:
            for gi, (cnt, vptr) in enumerate(groups):
                ptype = prims[gi][0] if gi < len(prims) else 4   # GE prim type (4 = tri-strip)
                if cnt < 1 or cnt > 0xFFFF or vptr < 0 or vptr + cnt * stride > n:
                    continue
                rv, ru = _read_prim(data, vptr, cnt, lay, stride)
                if any((not math.isfinite(c)) or abs(c) > lim for v in rv for c in v):
                    continue
                rm = _read_morph_pos(data, vptr, cnt, lay, stride, morphs, 1) if morphs > 1 else None
                if rm is not None and any((not math.isfinite(c)) or abs(c) > lim for v in rm for c in v):
                    rm = rv                   # unusable crushed copy: keep the intact shape
                base = len(verts)
                verts += rv
                uvs += ru
                if rm is not None:
                    m1 += rm
                faces += _faces(ptype, base, cnt)
                vb.append((vptr, cnt))
        except Exception:
            pass
        if verts:
            # _vb/_fmt: where these vertices sit in the file (encode.reencode_vehicle)
            m = {"verts": verts, "faces": faces, "uvs": uvs, "_off": L["off"], "_matref": matref,
                 "_vb": vb, "_fmt": (lay["pos"][0], lay["pos"][1], stride, morphs)}
            if morphs > 1 and len(m1) == len(verts):
                m["_m1"] = m1
            meshes.append(m)
    # Vehicle (.psppve) posing: each submesh's verts are in its scene-graph node's
    # LOCAL space; place one copy per drawing node with the node's WORLD matrix
    # scaled by the mesh group's vertex scale.
    if model_base == 0:
        nodes = _vehicle_node_map(data)
        if nodes:
            by_off = {}
            for m in meshes:
                by_off.setdefault(m["_off"], []).append(m)
            d = min(1.0, max(0.0, float(damage)))
            parts = vehicle_parts(data)
            posed = []
            for pl in nodes:
                grps = pl["groups"]
                pf = parts.get(pl["node"])
                show = pl["cur"]
                if d > 0.0 and pf is not None and not (pf & PART_MORPH):
                    g = part_group(pf, d)
                    if g < len(grps) and grps[g] is not None:
                        show = g
                for gi in (range(len(grps)) if variants else (show,)):
                    g = grps[gi]
                    if g is None:
                        continue
                    w = _scaled(pl["world"], g["scale"])
                    for dl in g["dls"]:
                        for m in by_off.get(dl, ()):
                            src = m["verts"]
                            # the game writes the morph weight only for PART_MORPH parts
                            m1 = m.get("_m1") if (pf is not None and pf & PART_MORPH) else None
                            if m1 is not None and gi == 0 and d > 0.0:
                                src = [[a + (b - a) * d for a, b in zip(v0, v1)]
                                       for v0, v1 in zip(src, m1)]
                            out = {k: v for k, v in m.items() if k != "_m1"}
                            if local:
                                out.update(verts=[list(v) for v in src], _world=list(w), _node=pl["node"])
                            else:
                                out.update(verts=[_xform(v, w) for v in src], _node=pl["node"])
                            if variants:
                                out.update(_state=gi, _states=len(grps), _default=(gi == pl["cur"]), _part=pf)
                                if m1 is not None and gi == 0:
                                    out["_dmg"] = [list(v) for v in m1] if local else [_xform(v, w) for v in m1]
                            posed.append(out)
            if posed:
                return posed
    for m in meshes:
        m.pop("_m1", None)
    return meshes


def material_color(data: bytes, tex_base: int, matref):
    """Diffuse RGBA (0..255) of an untextured submesh material, or None.

    A material whose first word is 0 has no texture; the GE draws it with the
    colour at mat+0x04 (bytes R, G, B, A). Vehicles use it for tinted glass
    (dark, alpha 0x51..0xE5), near-invisible boat screens (alpha 2) and
    2..5 cm magenta (FF00FF) quads at light positions."""
    if matref is None:
        return None
    mat = tex_base + (matref & 0xFFFFFF)
    if not (0 < mat and mat + 8 <= len(data)):
        return None
    if struct.unpack_from("<I", data, mat)[0] != 0:
        return None
    return list(data[mat + 4:mat + 8])


def textured(data: bytes, model_base: int = 0, tex_base: int = 0, shared: bytes = None,
             damage: float = 0.0, variants: bool = False) -> list:
    """decode_va + per-submesh texture as a PNG data URL. Returns
    [{verts, faces, uvs, tex}]. A submesh's material first dword (the texref
    pointer) is either an embedded texref (model-relative, decoded via chtex) or,
    when 0xFF-tagged (0xFF0000NN), an INDEX into the vehicle's shared bundle
    `shared` (Data/Vehicles/shared.pspptb) — the same external-texture scheme the
    particle system uses. `tex_base` = model base for texture pointers (0 for
    .psppve/.pob); `shared` = shared.pspptb bytes (optional)."""
    import base64
    import io
    from . import chtex
    from PIL import Image
    n = len(data)
    cache = {}
    def _png_from(img, mr):
        buf = io.BytesIO(); img.save(buf, "PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    def png(mr):
        if mr in cache:
            return cache[mr]
        cache[mr] = None
        try:
            mat = tex_base + (mr & 0xFFFFFF)
            mat0 = struct.unpack_from("<I", data, mat)[0] if 0 <= mat + 4 <= n else 0
            if (mat0 >> 24) == 0xFF:                         # external -> shared.pspptb[index]
                if shared is not None:
                    from . import texture as _tex
                    cache[mr] = _png_from(_tex.bundle_decode(shared, mat0 & 0xFFFFFF), mr)
            else:                                            # embedded texref
                t = chtex.decode_submesh_texture(data, tex_base, mr)
                if t:
                    cache[mr] = _png_from(Image.frombytes("RGBA", (t[0], t[1]), bytes(t[2])), mr)
        except Exception:
            pass
        return cache[mr]

    def blend_hint(mr):
        """Per-submesh blend mode read from the on-disk 60B runtime material at
        `mat = tex_base + (matref & 0xFFFFFF)` (RE wavt7g0k2, HIGH, verified on
        6 vehicle classes). The discriminators that ARE stored in the file:
          mat+0x24 alpha-test FUNC > 0  -> ALPHA-TEST cutout (ref = mat+0x25)
          mat+0x07 diffuse alpha  < 0xFF -> ALPHA-BLEND translucent (glass)
          mat+0x11 bit1 (0x02)           -> double-sided / no-cull
        Blend SRC/DST/EQ (+0x15..0x17) are constant (0,2,3) in every shipped
        vehicle material, so they are NOT used. ADDITIVE is never file-flagged on
        a vehicle submesh — lightbar/flash glow is a runtime layer, left to the
        viewer's name/path heuristic. Returns a dict or None (unknown/opaque)."""
        if mr is None:
            return None
        try:
            mat = tex_base + (mr & 0xFFFFFF)
            if not (0 < mat and mat + 0x28 <= n):
                return None
            mat0 = struct.unpack_from("<I", data, mat)[0]
            double = bool(data[mat + 0x11] & 0x02)
            if (mat0 >> 24) == 0xFF:                         # shared bundle tex: no inline material
                return {"mode": "opaque", "double": double, "shared_tex": mat0 & 0xFFFFFF}
            atst = data[mat + 0x24]
            if atst > 0:                                     # cutout (grille/fence/window-frame/lens)
                return {"mode": "alphatest", "ref": data[mat + 0x25] / 255.0, "double": double}
            alpha = (struct.unpack_from("<I", data, mat + 4)[0] >> 24) & 0xFF
            if alpha < 0xFF:                                 # translucent tinted quad (glass)
                return {"mode": "alphablend", "opacity": alpha / 255.0, "double": double}
            return {"mode": "opaque", "double": double}
        except Exception:
            return None

    out = []
    for m in decode_va(data, model_base, damage=damage, variants=variants):
        r = {"verts": m["verts"], "faces": m["faces"], "uvs": m["uvs"],
             "tex": png(m.get("_matref"))}
        r["blend"] = blend_hint(m.get("_matref"))
        if not r["tex"]:
            c = material_color(data, tex_base, m.get("_matref"))
            if c:
                r["color"] = c
        if "_node" in m:
            r["node"] = m["_node"]
        if variants and "_state" in m:
            r.update(state=m["_state"], states=m["_states"], default=m["_default"], part=m.get("_part"))
            if "_dmg" in m:
                r["verts_dmg"] = m["_dmg"]
        out.append(r)
    return out
