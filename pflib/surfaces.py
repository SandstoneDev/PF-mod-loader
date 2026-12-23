"""
pflib.surfaces - surface table of Surfaces.inp as rows, for both games.

Both games keep the surfaces as one flat value list, a run of surfaces each starting at a 'Name'
key (Tarmac, Water, DryDirt, ...): PFEJ data_psp/Surfaces.INP in node 'Main', PF1 Data/Surfaces.inp
in 'Main/SurfaceList'. Keys differ per surface (PFEJ Water has no skid samples). This module turns both
into [{name, pairs}] rows and back, keeping key order, duplicates and the file's byte layout
(pflib.inp_pfej.serialize_like), so an unchanged table gives the original bytes.

The same file sits in the data PAK and in mission STF (PFEJ: MAIN.PAK + 42 Mission.stf in the
full images); pflib.copies.sync writes an edit into every copy.
"""
from . import inp_pfej as _inp_pfej, script as _script

FILE_NAME = "surfaces.inp"


def is_surfaces(rel):
    return str(rel).replace("\\", "/").lower().endswith("/" + FILE_NAME) or str(rel).lower() == FILE_NAME


def _flat_node(root):
    """The node holding the flat 'Name'-run value list (PFEJ: Main, PF1: Main/SurfaceList)."""
    stack = [root]
    while stack:
        n = stack.pop(0)
        if n.pairs and n.pairs[0][0] == "Name":
            return n
        stack.extend(n.children)
    raise ValueError("no surface list (a value list starting with 'Name') in this .inp")


def rows(root):
    """{'node': name of the list node, 'surfaces': [{'name', 'pairs': [[k, v], ...]}], 'keys': [...]}"""
    flat = _flat_node(root)
    out = []
    for k, v in flat.pairs:
        if k == "Name":
            out.append({"name": v, "pairs": []})
        out[-1]["pairs"].append([k, v])
    keys = []
    for s in out:
        for k, _ in s["pairs"]:
            if k not in keys:
                keys.append(k)
    return {"node": flat.name, "surfaces": out, "keys": keys}


def apply_rows(root, surfaces):
    """Write rows (as returned by rows(), pairs possibly edited) back into the tree (in place).
    Every surface must start with its 'Name' key; empty keys are dropped."""
    flat = _flat_node(root)
    pairs = []
    for s in surfaces:
        ps = [[str(k), "" if v is None else str(v)] for k, v in s["pairs"] if k not in (None, "")]
        if not ps or ps[0][0] != "Name":
            raise ValueError("each surface must start with its 'Name' key")
        pairs.extend(ps)
    flat.pairs = pairs
    return root


def read(data):
    return rows(_script.parse(data))


def rebuild(orig, surfaces):
    """New bytes of `orig` with the edited rows, in the byte layout of `orig` (`orig` itself when
    the rows equal its content)."""
    root = _script.parse(orig)
    before = root.to_dict()
    apply_rows(root, surfaces)
    if root.to_dict() == before:
        return orig
    return _inp_pfej.serialize_like(orig, root)
