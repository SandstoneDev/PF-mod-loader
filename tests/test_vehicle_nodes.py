"""Vehicle (.psppve) scene-graph posing on a synthetic file (no game data).

Builds a minimal load-in-place vehicle image: header chain -> node table ->
nodes (WORLD matrix, flags, mesh-group table) -> mesh groups (submeshes +
vertex scale) -> GE display lists + group arrays -> s16 vertices, and checks
that pflib.model.decode_va places every part the way the engine draws it.
"""
import struct

import pytest

from pflib import model

IDENT = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]


class _Blob:
    def __init__(self):
        self.b = bytearray(0x10)

    def alloc(self, n, align=16):
        while len(self.b) % align:
            self.b.append(0)
        off = len(self.b)
        self.b += bytes(n)
        return off

    def u32(self, o, v):
        struct.pack_into("<I", self.b, o, v)

    def f32s(self, o, vals):
        struct.pack_into("<%df" % len(vals), self.b, o, *vals)


def _translate(x, y, z):
    m = list(IDENT)
    m[12:15] = [x, y, z]
    return m


def _build(morph=False):
    """Returns (bytes, expected) for a 5-node vehicle.

    node0: root, group A (scale 2.0)             at (0, 0, 0)
    node1: same group A (shared display list)   at (5, 0, 0)
    node2: kind 0 (empty node) pointing at group B   -> not drawn
    node3: two groups, current index 1 -> group C (scale 0.5) at (0, 3, 0)
    node4: draw byte +0x91 cleared, group B     -> not drawn
    """
    B = _Blob()
    vtype = (2 << 7) | ((1 << 18) if morph else 0)          # s16 pos (+ 2 morphs)
    one = 6
    stride = one * (2 if morph else 1)
    tri = [(16384, 0, 0), (0, 16384, 0), (0, 0, 16384)]      # 0.5 units on each axis

    def mesh(verts):
        vb = B.alloc(len(verts) * stride)
        for i, v in enumerate(verts):
            struct.pack_into("<3h", B.b, vb + i * stride, *v)
            if morph:                                         # crushed copy: must be ignored
                struct.pack_into("<3h", B.b, vb + i * stride + one, -30000, -30000, -30000)
        ga = B.alloc(8)
        B.u32(ga, len(verts)); B.u32(ga + 4, vb)
        dl = B.alloc(5 * 4)
        for k, w in enumerate([(0x12 << 24) | vtype, 0x10 << 24, 0x01 << 24,
                               (0x04 << 24) | (3 << 16) | len(verts), 0x0B << 24]):
            B.u32(dl + 4 * k, w)
        return ga, dl, len(verts)

    def group(m, scale):
        ga, dl, cnt = m
        sm = B.alloc(16)
        B.u32(sm, 0); B.u32(sm + 4, ga); struct.pack_into("<H", B.b, sm + 8, 1); B.u32(sm + 0x0C, dl)
        mg = B.alloc(0x14)
        B.u32(mg, sm); struct.pack_into("<H", B.b, mg + 4, 1); B.f32s(mg + 8, [scale, 1.0])
        return mg

    gA = group(mesh(tri), 2.0)
    gB = group(mesh([(1000, 1000, 1000), (2000, 1000, 1000), (1000, 2000, 1000)]), 1.0)
    gC = group(mesh([(32000, 0, 0), (0, 32000, 0), (0, 0, 32000)]), 0.5)

    def node(world, groups, kind=1, draw=1, cur=0):
        nd = B.alloc(0xA0)
        B.f32s(nd, IDENT)
        B.f32s(nd + 0x40, world)
        B.u32(nd + 0x8C, (kind << 28) | 0x10000)
        B.b[nd + 0x91] = draw
        B.b[nd + 0x92] = len(groups)
        B.b[nd + 0x93] = cur
        t = B.alloc(4 * len(groups))
        for i, g in enumerate(groups):
            B.u32(t + 4 * i, g)
        B.u32(nd + 0x9C, t)
        return nd

    nodes = [node(_translate(0, 0, 0), [gA]),
             node(_translate(5, 0, 0), [gA]),
             node(_translate(9, 9, 9), [gB], kind=0),
             node(_translate(0, 3, 0), [gB, gC], cur=1),
             node(_translate(7, 7, 7), [gB], draw=0)]
    arr = B.alloc(4 * len(nodes))
    for i, nd in enumerate(nodes):
        B.u32(arr + 4 * i, nd)
    nt = B.alloc(8)
    B.u32(nt, len(nodes)); B.u32(nt + 4, arr)
    nh = B.alloc(0x10)
    B.u32(nh + 0x0C, nt)
    p2 = B.alloc(4); B.u32(p2, nh)
    p1 = B.alloc(4); B.u32(p1, p2)
    B.u32(4, p1)
    return bytes(B.b)


def _pts(meshes, node):
    return sorted(tuple(round(c, 4) for c in v) for m in meshes if m.get("_node") == node
                  for v in m["verts"])


@pytest.mark.parametrize("morph", [False, True])
def test_vehicle_parts_posed_scaled_and_instanced(morph):
    ms = model.decode_va(_build(morph))
    assert sorted({m["_node"] for m in ms}) == [0, 1, 3]      # empty + disabled nodes dropped
    # group scale 2.0 turns the 0.5-unit triangle into 1.0 (Viewport::SetWorldMatrix)
    assert _pts(ms, 0) == [(0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)]
    # the shared display list is drawn again at node1's translation
    assert _pts(ms, 1) == [(5.0, 0.0, 1.0), (5.0, 1.0, 0.0), (6.0, 0.0, 0.0)]
    # node3 draws its current group (index 1, scale 0.5), not group 0
    s = round(32000 / 32768.0 * 0.5, 4)
    assert _pts(ms, 3) == sorted([(s, 3.0, 0.0), (0.0, 3.0 + s, 0.0), (0.0, 3.0, s)])


def test_vtype_morph_stride():
    lay, stride = model.vtype_layout(0x121)                    # u8 uv, s8 nrm, s16 pos
    lay2, stride2 = model.vtype_layout(0x40121)                 # same, 2 morph targets
    assert lay == lay2 and stride2 == 2 * stride
    assert model.vtype_morphs(0x121) == 1 and model.vtype_morphs(0x40121) == 2


def test_non_vehicle_untouched():
    # a blob without the node chain keeps the plain decode (no posing, no _node)
    blob = bytearray(_build())
    struct.pack_into("<I", blob, 4, 0)
    ms = model.decode_va(bytes(blob))
    assert ms and all("_node" not in m for m in ms)


def _build_states(part_flags=0xA4):
    """node0 with 3 groups: group 0 a 2-morph s16 triangle, groups 1 and 2 small
    triangles; damage table entry for node 0 = `part_flags` (0xA4: group 0, 1, 2, 2
    for the damage thirds)."""
    B = _Blob()
    vt = (2 << 7) | (1 << 18)                                 # s16 pos, 2 morphs
    intact, crushed = [(16384, 0, 0), (0, 16384, 0), (0, 0, 16384)], [(8192, 0, 0), (0, 8192, 0), (0, 0, 8192)]
    vb = B.alloc(3 * 12)
    for i in range(3):
        struct.pack_into("<3h", B.b, vb + 12 * i, *intact[i])
        struct.pack_into("<3h", B.b, vb + 12 * i + 6, *crushed[i])
    groups = []
    for k, vtype, buf in ((0, vt, vb), (1, 2 << 7, None), (2, 2 << 7, None)):
        if buf is None:
            buf = B.alloc(18)
            for i, v in enumerate([(100 * (k + 1), 0, 0), (0, 100, 0), (0, 0, 100)]):
                struct.pack_into("<3h", B.b, buf + 6 * i, *v)
        ga = B.alloc(8); B.u32(ga, 3); B.u32(ga + 4, buf)
        dl = B.alloc(20)
        for j, w in enumerate([(0x12 << 24) | vtype, 0x10 << 24, 0x01 << 24, (0x04 << 24) | (3 << 16) | 3, 0x0B << 24]):
            B.u32(dl + 4 * j, w)
        mat = B.alloc(0x28)                                   # untextured material, colour 10 20 30 80
        B.b[mat + 4:mat + 8] = bytes([10, 20, 30, 0x80])
        sm = B.alloc(16); B.u32(sm, mat); B.u32(sm + 4, ga); struct.pack_into("<H", B.b, sm + 8, 1); B.u32(sm + 0x0C, dl)
        mg = B.alloc(0x14); B.u32(mg, sm); struct.pack_into("<H", B.b, mg + 4, 1); B.f32s(mg + 8, [2.0, 1.0])
        groups.append(mg)
    nd = B.alloc(0xA0)
    B.f32s(nd, IDENT); B.f32s(nd + 0x40, _translate(1, 0, 0))
    B.u32(nd + 0x8C, (1 << 28) | 0x10000); B.b[nd + 0x91] = 1; B.b[nd + 0x92] = 3
    t = B.alloc(12)
    for i, g in enumerate(groups):
        B.u32(t + 4 * i, g)
    B.u32(nd + 0x9C, t)
    arr = B.alloc(4); B.u32(arr, nd)
    nt = B.alloc(8); B.u32(nt, 1); B.u32(nt + 4, arr)
    nh = B.alloc(0x10); B.u32(nh + 0x0C, nt)
    ent = B.alloc(8)                                          # part table: node 0, and a node-less entry
    struct.pack_into("<hH", B.b, ent, 0, part_flags)
    struct.pack_into("<hH", B.b, ent + 4, -1, 0x0040)
    p2 = B.alloc(0x10); B.u32(p2, nh); B.u32(p2 + 0x0C, ent)      # model 0
    p1 = B.alloc(0x14); B.u32(p1, p2); B.u32(p1 + 0x10, 2)        # A: models, part count
    B.u32(4, p1)
    return bytes(B.b)


def test_vehicle_parts_table():
    assert model.vehicle_parts(_build_states()) == {0: 0xA4}
    assert [model.part_group(0xA4, d) for d in (0.0, 0.3, 0.5, 0.7, 1.0)] == [0, 0, 1, 2, 2]
    assert [model.part_group(0x50, d) for d in (0.0, 0.5, 0.7, 1.0)] == [0, 0, 1, 1]


def test_damage_morph_and_group_like_the_game():
    morph = _build_states(model.PART_MORPH)
    assert [round(c, 4) for c in model.decode_va(morph)[0]["verts"][0]] == [2.0, 0.0, 0.0]   # 0.5 * 2 + 1
    half = model.decode_va(morph, damage=0.5)
    assert [round(c, 4) for c in half[0]["verts"][0]] == [1.75, 0.0, 0.0]     # (0.5+0.25)/2 * 2 + 1
    crushed = model.decode_va(morph, damage=1.0)
    assert [round(c, 4) for c in crushed[0]["verts"][0]] == [1.5, 0.0, 0.0]
    table = _build_states(0xA4)                               # non-morph part: group by damage third
    s = 2.0 / 32768.0
    assert [round(c, 5) for c in model.decode_va(table, damage=0.2)[0]["verts"][1]] == [1.0, 1.0, 0.0]   # group 0, intact
    g1 = model.decode_va(table, damage=0.5)[0]["verts"][0]
    assert [round(c, 5) for c in g1] == [round(1 + 200 * s, 5), 0.0, 0.0]    # group 1 vertex (200, 0, 0)
    g2 = model.decode_va(table, damage=0.9)[0]["verts"][0]
    assert [round(c, 5) for c in g2] == [round(1 + 300 * s, 5), 0.0, 0.0]    # group 2 vertex (300, 0, 0)


def test_variants_list_all_damage_states():
    ms = model.decode_va(_build_states(model.PART_MORPH), variants=True)
    assert sorted((m["_state"], m["_states"], m["_default"]) for m in ms) == [(0, 3, True), (1, 3, False), (2, 3, False)]
    assert {m["_part"] for m in ms} == {model.PART_MORPH}
    assert all("_dmg" not in m for m in model.decode_va(_build_states(0xA4), variants=True))   # no morph flag
    g0 = [m for m in ms if m["_state"] == 0][0]
    assert [round(c, 4) for c in g0["_dmg"][0]] == [1.5, 0.0, 0.0]                # crushed copy, posed
    assert all("_dmg" not in m for m in ms if m["_state"])


def test_local_keeps_node_space_and_matrix():
    ms = model.decode_va(_build_states(), local=True)
    assert [round(c, 4) for c in ms[0]["verts"][0]] == [0.5, 0.0, 0.0]
    w = ms[0]["_world"]
    assert w[0] == 2.0 and w[5] == 2.0 and w[12:15] == [1.0, 0.0, 0.0]          # scale in 3x3, translation kept


def test_untextured_material_colour():
    tx = model.textured(_build_states())
    assert tx[0]["tex"] is None and tx[0]["color"] == [10, 20, 30, 0x80]
    assert tx[0]["blend"]["mode"] == "alphablend"                               # alpha 0x80 < 0xFF
