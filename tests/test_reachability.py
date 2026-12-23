"""Reachability classifier — locks the verdicts that prevent 'edited but unchanged
in-game' (RE workflow wpn0bscrw). Synthetic literal set so the test needs no EBOOT."""
from pflib import reachability as R

MNT = "PSP_GAME/USRDIR/ALL.PAK__unpacked/"
PATHS = {
    "data/vehicles/civbus.psppve",
    "data/vehicles/shared.pspptb",
    "data/characters/agent.chpsp",
    "data/effects/glow.pspptx",
    "data/frontend/vehicleselect/icons/icon_sport_police.pspptx",
    "data/frontend/resultsscreen/grade_a.pspptx",
    "data/frontend/shared/arrowtexture.pspptx",
    "data/frontend/frontendcombi_textures.pspp3d",
}
BASES = {p.rsplit("/", 1)[-1] for p in PATHS}


def cl(rel):
    return R.classify(MNT + rel, PATHS, BASES)


def test_shadowed_frontend_texture_is_flagged():
    v = cl("Data/Frontend/ArcadeSelect/GameSelect_Maingame.pspptx")
    assert v["status"] == "SHADOWED_BY"
    assert "frontendcombi_textures" in v["redirect"]


def test_referenced_frontend_textures_are_loaded():
    assert cl("Data/Frontend/VehicleSelect/icons/icon_sport_police.pspptx")["status"] == "LOADED"
    assert cl("Data/Frontend/ResultsScreen/Grade_A.pspptx")["status"] == "LOADED"
    assert cl("Data/Frontend/Shared/ArrowTexture.pspptx")["status"] == "LOADED"


def test_literal_assets_loaded():
    for r in ("Data/Vehicles/CivBus.psppve", "Data/Characters/Agent.chpsp",
              "Data/Effects/glow.pspptx", "Data/Vehicles/shared.pspptb"):
        assert cl(r)["status"] == "LOADED", r


def test_runtime_built_paths():
    assert cl("Data/missionspp/City01/land.pspchunk")["status"] == "LOADED_VIA_PATTERN"
    assert cl("Data/Text/FEC_EN.dat")["status"] == "LOADED_VIA_PATTERN"
    assert cl("Data/Sounds/Vehicles/pursuit.eva")["status"] == "LOADED_VIA_PATTERN"


def test_unknown_level_not_pattern_loaded():
    # a level dir not in MISSION_NAMES must NOT be falsely LOADED_VIA_PATTERN
    assert cl("Data/missionspp/Nope99/land.pspchunk")["status"] != "LOADED_VIA_PATTERN"


def test_stf_inner_is_repacked():
    v = cl("Data/missionspp/City01/Mission.stf__unpacked/data/missions/City01/Mission.msp")
    assert v["status"] == "IN_LOADED_STF" and v["redirect"]


def test_dead_and_manifest_unreferenced():
    assert cl("Data/Vehicles/Old.ps2l3d")["status"] == "UNREFERENCED"
    assert cl("Data/CommonStaticDataList.dat")["status"] == "UNREFERENCED"


def test_unreferenced_frontend_nontexture_or_unknown():
    # a frontend texture not referenced + not a survivor -> shadowed (the safety net)
    assert cl("Data/Frontend/CaseSelect/CaseSelect_BG.pspptx")["status"] == "SHADOWED_BY"


def test_eboot_literals_whole_token_no_substring():
    # 'text' must NOT be considered a referenced path just because it's inside a filename
    paths, bases = R.eboot_literals(b"junk data\\frontend\\shared\\arrowtexture.pspptx junk")
    assert "data/frontend/shared/arrowtexture.pspptx" in paths
    assert "text" not in paths and "texture" not in paths
