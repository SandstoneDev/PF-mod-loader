import glob
import os
import pytest
from pflib import charhub

from tests import gamedata


def _chpsp(name):
    return gamedata.need("Data/Characters/" + name + ".chpsp").read_bytes()


def test_skinned_payload():
    sk = charhub.skinned(_chpsp("Agent"), 0)
    assert sk["bones"] and len(sk["bones"]) == 22          # Agent = 22-bone rig
    b0 = sk["bones"][0]
    assert b0["parent_index"] == -1 and len(b0["matrix_local"]) == 16
    assert sk["submeshes"]
    s = sk["submeshes"][0]
    nv = len(s["positions"]) // 3
    assert nv > 0
    # 4 skin influences per vertex, weights normalized to ~1
    assert len(s["skinIndex"]) == nv * 4 and len(s["skinWeight"]) == nv * 4
    assert all(i < len(sk["bones"]) for i in s["skinIndex"])
    assert abs(sum(s["skinWeight"][:4]) - 1.0) < 1e-3
    assert len(s["uvs"]) == nv * 2


def test_compatible_anims_rule():
    # rule: max clip channel count <= bone_count
    CHARS = str(gamedata.need("Data/Characters"))
    agent = charhub.compatible_anims(CHARS, "Agent", 22)
    names = {a["name"] for a in agent}
    assert "Male1_OnFoot" in names                          # 21ch shared set
    assert "Killer66_Boss" not in names                     # 26ch > 22
    # boss-specific exact match flagged + sorted first
    cb = charhub.compatible_anims(CHARS, "Convicts_Boss", 21)
    assert cb and cb[0]["exact"] and cb[0]["name"].startswith("Convicts_Boss")
    yak = charhub.compatible_anims(CHARS, "Yakuza_Boss", 26)
    assert "Killer66_Boss" in {a["name"] for a in yak}      # 26ch fits 26-bone boss


def test_anim_tracks_shape():
    ad = gamedata.need("Data/Characters/Male1_OnFoot.anp").read_bytes()
    clips = charhub.anim_clips(ad, 22)
    assert clips and clips[0]["playable"]
    tr = charhub.anim_tracks(ad, 0)
    assert tr["fps"] == 30.0
    assert abs(tr["duration_seconds"] - tr["duration_frames"] / 30.0) < 1e-6
    assert tr["tracks"]
    t0 = tr["tracks"][0]
    n = len(t0["times"])
    assert len(t0["positions"]) == n * 3        # xyz per key
    assert len(t0["quaternions"]) == n * 4      # xyzw per key
