"""Byte-safe in-place texture REPLACE for embedded model/character textures.

Covers:
  chtex.replace_submesh_texture  — texture embedded in a .chpsp (per skin submesh)
  texture.replace_embedded       — texture embedded in a .psppve / .pspp3d

Both must be the exact inverse of the matching decoder, so the canonical
round-trip decode(orig) -> replace(with that decode) -> decode is pixel-identical
and the output byte length is unchanged. A different solid-colour image must
visibly change the decode. Tests skip when the real game files are absent.

Inverted decoders:
  chtex.decode_texref / decode_submesh_texture  (pflib/chtex.py)
  texture.decode_embedded / _decode_tex_to_rgba (pflib/texture.py)
"""
import glob
from pathlib import Path

import pytest
from PIL import Image

from pflib import chpsp, skin, chtex, texture

from tests import gamedata


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _first_decodable_matref(d, mb):
    """First skin matref whose texture resolves+decodes, with its (w,h,rgba)."""
    for s in skin.parse_skin(d, mb):
        dec = chtex.decode_submesh_texture(d, mb, s["matref"])
        if dec:
            return s["matref"], dec
    return None, None


def _chpsp_path():
    # Prefer the spec's Agent.chpsp; fall back to any character file.
    if gamedata.has("Data/Characters/Agent.chpsp"):
        return gamedata.path("Data/Characters/Agent.chpsp")
    found = gamedata.glob("Data/Characters/*.chpsp")
    return Path(found[0]) if found else None


def _psppve_with_textures():
    """A real .psppve path that has >=1 embedded texture, plus its decode list."""
    for f in gamedata.glob("Data/Vehicles/**/*.psppve", recursive=True):
        d = Path(f).read_bytes()
        res = texture.decode_embedded(d)
        if res:
            return Path(f), res
    return None, None


_CHPSP = _chpsp_path()
_PSPPVE, _PSPPVE_TEX = _psppve_with_textures()


# ---------------------------------------------------------------------------
# .chpsp  (chtex.replace_submesh_texture)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(_CHPSP is None, reason="game .chpsp files absent")
def test_chpsp_roundtrip_identity_and_length():
    d = _CHPSP.read_bytes()
    mb = chpsp.parse_header(d)["model_offsets"][0]
    matref, (w, h, rgba0) = _first_decodable_matref(d, mb)
    assert matref is not None, "no decodable texture in chpsp"

    img = Image.frombytes("RGBA", (w, h), rgba0)
    out = chtex.replace_submesh_texture(d, mb, matref, img, w, h)

    # byte-length preserved
    assert len(out) == len(d)
    # decode of the replaced data is pixel-identical (encode is exact inverse)
    w2, h2, rgba2 = chtex.decode_submesh_texture(out, mb, matref)
    assert (w2, h2) == (w, h)
    assert rgba2 == rgba0
    # untouched bytes really are untouched: only the pixel region differs from
    # the original, and here it differs nowhere (same image) -> files identical
    assert out == d


@pytest.mark.skipif(_CHPSP is None, reason="game .chpsp files absent")
def test_chpsp_roundtrip_raw_bytes_path():
    d = _CHPSP.read_bytes()
    mb = chpsp.parse_header(d)["model_offsets"][0]
    matref, (w, h, rgba0) = _first_decodable_matref(d, mb)
    # raw RGBA bytes input (not a PIL image) must round-trip identically too
    out = chtex.replace_submesh_texture(d, mb, matref, rgba0, w, h)
    assert len(out) == len(d)
    assert chtex.decode_submesh_texture(out, mb, matref)[2] == rgba0


@pytest.mark.skipif(_CHPSP is None, reason="game .chpsp files absent")
def test_chpsp_solid_colour_changes_decode():
    d = _CHPSP.read_bytes()
    mb = chpsp.parse_header(d)["model_offsets"][0]
    matref, (w, h, rgba0) = _first_decodable_matref(d, mb)

    red = Image.new("RGBA", (w, h), (255, 0, 0, 255))
    out = chtex.replace_submesh_texture(d, mb, matref, red, w, h)
    assert len(out) == len(d)

    w2, h2, rgba2 = chtex.decode_submesh_texture(out, mb, matref)
    # visibly changed from the original
    assert rgba2 != rgba0
    # a solid input yields a single uniform colour after re-decode (every texel
    # maps to the same palette entry). Indexed textures keep their existing
    # palette, so the colour is the nearest palette entry to red rather than
    # pure red — but it is uniform and the warmest available colour.
    px = {bytes(rgba2[i:i + 4]) for i in range(0, len(rgba2), 4)}
    assert len(px) == 1
    (rr, gg, bb, aa), = [tuple(c) for c in px]
    assert rr >= gg and rr >= bb            # nearest-to-red is red-dominant
    assert aa == 255


@pytest.mark.skipif(_CHPSP is None, reason="game .chpsp files absent")
def test_chpsp_invalid_inputs_raise_and_do_not_corrupt():
    d = _CHPSP.read_bytes()
    mb = chpsp.parse_header(d)["model_offsets"][0]
    matref, (w, h, _) = _first_decodable_matref(d, mb)
    img = Image.new("RGBA", (w, h), (1, 2, 3, 255))

    # null / external matref -> ValueError
    with pytest.raises(ValueError):
        chtex.replace_submesh_texture(d, mb, 0, img, w, h)
    with pytest.raises(ValueError):
        chtex.replace_submesh_texture(d, mb, 0xFF000003, img, w, h)
    # raw bytes with wrong declared dims -> ValueError (no resize for raw bytes)
    with pytest.raises(ValueError):
        chtex.replace_submesh_texture(d, mb, matref, b"\x00" * 16, 2, 2)
    # original bytes never mutated
    assert _CHPSP.read_bytes() == d


@pytest.mark.skipif(_CHPSP is None, reason="game .chpsp files absent")
def test_chpsp_pil_resize_policy():
    """A PIL image of the wrong size is resized to the texture's real dims."""
    d = _CHPSP.read_bytes()
    mb = chpsp.parse_header(d)["model_offsets"][0]
    matref, (w, h, _) = _first_decodable_matref(d, mb)
    small = Image.new("RGBA", (max(1, w // 2), max(1, h // 2)), (0, 0, 0, 255))
    out = chtex.replace_submesh_texture(d, mb, matref, small, small.width, small.height)
    assert len(out) == len(d)
    # decodes at the texture's real dimensions, not the input's
    w2, h2, _ = chtex.decode_submesh_texture(out, mb, matref)
    assert (w2, h2) == (w, h)


# ---------------------------------------------------------------------------
# .psppve  (texture.replace_embedded)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(_PSPPVE is None, reason="no .psppve with embedded textures")
def test_psppve_roundtrip_identity_and_length():
    d = _PSPPVE.read_bytes()
    name, w, h, rgba0 = _PSPPVE_TEX[0]
    img = Image.frombytes("RGBA", (w, h), rgba0)

    out = texture.replace_embedded(d, 0, img, w, h)
    assert len(out) == len(d)
    res2 = texture.decode_embedded(out)
    assert res2[0][1:3] == (w, h)
    assert res2[0][3] == rgba0          # exact inverse of decode
    assert out == d                     # same image -> bytes unchanged


@pytest.mark.skipif(_PSPPVE is None, reason="no .psppve with embedded textures")
def test_psppve_all_textures_roundtrip():
    """Every embedded texture in the file round-trips, incl. idx4 ones."""
    d = _PSPPVE.read_bytes()
    for idx, (name, w, h, rgba0) in enumerate(_PSPPVE_TEX):
        img = Image.frombytes("RGBA", (w, h), rgba0)
        out = texture.replace_embedded(d, idx, img, w, h)
        assert len(out) == len(d), f"length changed at {name}"
        assert texture.decode_embedded(out)[idx][3] == rgba0, f"not identical at {name}"


@pytest.mark.skipif(_PSPPVE is None, reason="no .psppve with embedded textures")
def test_psppve_solid_colour_changes_decode():
    d = _PSPPVE.read_bytes()
    name, w, h, rgba0 = _PSPPVE_TEX[0]
    blue = Image.new("RGBA", (w, h), (0, 0, 255, 255))

    out = texture.replace_embedded(d, 0, blue, w, h)
    assert len(out) == len(d)
    rgba2 = texture.decode_embedded(out)[0][3]
    assert rgba2 != rgba0
    px = {bytes(rgba2[i:i + 4]) for i in range(0, len(rgba2), 4)}
    assert len(px) == 1                                   # uniform after replace
    (rr, gg, bb, aa), = [tuple(c) for c in px]
    assert bb >= rr and bb >= gg                          # nearest-to-blue is blue-dominant


@pytest.mark.skipif(_PSPPVE is None, reason="no .psppve with embedded textures")
def test_psppve_invalid_index_raises_and_does_not_corrupt():
    d = _PSPPVE.read_bytes()
    name, w, h, _ = _PSPPVE_TEX[0]
    img = Image.new("RGBA", (w, h), (1, 2, 3, 255))
    with pytest.raises(ValueError):
        texture.replace_embedded(d, len(_PSPPVE_TEX), img, w, h)   # out of range
    with pytest.raises(ValueError):
        texture.replace_embedded(d, -1, img, w, h)
    with pytest.raises(ValueError):
        texture.replace_embedded(d, 0, b"\x00" * 4, 1, 1)          # raw bytes wrong dims
    assert _PSPPVE.read_bytes() == d
