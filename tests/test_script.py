from pflib import script


def test_inp_roundtrip():
    root = script.Node("Main")
    gd = script.Node("GameData"); gd.values["Mode"] = "1"
    root.children.append(gd)
    blob = script.write(root)
    again = script.parse(blob)
    assert again.children[0].name == "GameData"
    assert again.children[0].values["Mode"] == "1"


def test_inp_preserves_duplicate_keys():
    root = script.Node("Main")
    sl = script.Node("SurfaceList")
    sl.pairs = [["Friction", "5.0"], ["Friction", "4.5"], ["Wet", "0.1"]]
    root.children = [sl]
    r2 = script.parse(script.serialize(root))
    assert r2.children[0].pairs == [["Friction", "5.0"], ["Friction", "4.5"], ["Wet", "0.1"]]
    assert r2.children[0].values["Friction"] == "4.5"      # dict view = last wins
    r2.children[0].values["Wet"] = "0.9"                   # write-through to pairs
    assert ["Wet", "0.9"] in r2.children[0].pairs
