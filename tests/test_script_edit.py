from pflib import script

def test_node_helpers():
    root = script.Node("Main")
    gd = script.Node("GameData"); root.children.append(gd)
    gd.values["Mode"] = "0"
    found = script.find(root, "GameData")
    assert found is gd
    assert script.find(root, "Nope") is None
    found.values["Mode"] = "2"
    assert script.find(root, "GameData").values["Mode"] == "2"
    child = script.Node("Extra")
    gd.children.append(child)
    assert script.find(root, "Extra") is child
    gd.children.remove(child)
    assert script.find(root, "Extra") is None
    again = script.parse(script.write(root))
    assert script.find(again, "GameData").values["Mode"] == "2"
