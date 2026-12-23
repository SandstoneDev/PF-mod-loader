from pftrainer.cheats import cheat_addr, build_ini, GAME_ID, TITLE

def test_cheat_addr_maps_psp_ram():
    assert cheat_addr(0x08804000) == 0x00804000

def test_build_ini_has_unlock_and_header():
    base = 0x08804000
    ini = build_ini(GAME_ID, TITLE, base, ["unlock_all", "no_traffic"])
    assert "_S UCES00019" in ini
    assert "_G Trainer (EU)" in ini
    assert ini.count("0xFFFFFFFF") == 7
    assert "_C0 Unlock All" in ini
    assert "_C0 No Traffic" in ini
    assert "0x00000001" in ini
