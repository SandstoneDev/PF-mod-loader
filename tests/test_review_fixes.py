"""Regression tests pinning the code-review fixes (workflow wouf2m86u, 2026-06-06):
- path-traversal containment in Project.replace_file / restore (security)
- encode_pspptx preserves the GE descriptor header (texture replace did-nothing bug)
- mission._placed drops phantom origin pool-slots
- encode build_vertex_map handles vptr==0 models (decode/encode symmetry)
"""
import struct
import pytest
from pflib.project import Project


def _proj(tmp_path):
    p = Project(str(tmp_path))
    p.working.mkdir(parents=True, exist_ok=True)
    p.pristine.mkdir(parents=True, exist_ok=True)
    return p


def test_replace_file_rejects_path_traversal(tmp_path):
    p = _proj(tmp_path)
    with pytest.raises(ValueError):
        p.replace_file("../escape.txt", b"x")
    assert not (tmp_path / "escape.txt").exists()       # nothing written outside working/


def test_replace_file_rejects_absolute(tmp_path):
    p = _proj(tmp_path)
    target = tmp_path / "abs_escape.txt"
    with pytest.raises(ValueError):
        p.replace_file(str(target), b"x")
    assert not target.exists()


def test_replace_file_allows_normal_rel(tmp_path):
    p = _proj(tmp_path)
    p.replace_file("sub/dir/ok.bin", b"data")
    assert (p.working / "sub" / "dir" / "ok.bin").read_bytes() == b"data"


def test_restore_rejects_path_traversal(tmp_path):
    p = _proj(tmp_path)
    with pytest.raises(ValueError):
        p.restore("../../escape.txt")


def test_encode_pspptx_preserves_ge_descriptor(tmp_path):
    from PIL import Image
    from pflib import texture
    from tests.fixtures import make_pspptx
    like = bytearray(make_pspptx(8, 8, 3, [(10, 20, 30, 255)] * 64))
    # stamp a recognizable PSP GE texture descriptor into 0x14..0x20
    struct.pack_into("<I", like, 0x14, 0x100)
    struct.pack_into("<I", like, 0x18, 0x20)
    struct.pack_into("<I", like, 0x1C, 0x107)
    out = texture.encode_pspptx(Image.new("RGBA", (8, 8), (1, 2, 3, 255)), bytes(like))
    assert out[0x14:0x20] == bytes(like)[0x14:0x20], "GE descriptor must be copied from source"


def test_placed_drops_origin_pool_slots():
    from pflib.mission import _placed
    rows = [{"position": [0, 0, 0], "type_id": 0},
            {"position": [1.5, 0, 0], "type_id": 22},
            {"position": [0, 0, 0]}]
    out = _placed(rows)
    assert len(out) == 1 and out[0]["position"] == [1.5, 0, 0]


def test_build_vertex_map_handles_vptr0():
    """A .pspp3d whose vertex buffer sits at offset 0 must yield positions on the
    encode side (it did not before the 0<=vptr fix) so decode->reencode stays exact."""
    from pflib.encode import build_vertex_map
    from pflib.model import decode
    from tests.fixtures import make_pspp3d_min
    orig = make_pspp3d_min([(100, 200, 300), (400, 500, 600), (700, 800, 900)])
    assert len(decode(orig)[0]["verts"]) == 3
    assert len(build_vertex_map(orig)) == 3   # was 0 before the vptr==0 guard fix
