"""
pflib.tweaks — data-driven gameplay tweaks applied to .inp files.

Operates on the mounted ALL.PAK files at:
  PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/...

No engine patch — only edits the working-dir .inp binary trees.
"""
from . import script

GAMEDATA_REL = "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/GameData.inp"

PRESETS = {
    "no_traffic":  [("Generate_Traffic", "false")],
    "all_traffic": [("Generate_Traffic", "true")],
    "game_mode_1": [("Game_Mode", "1")],
}


def list_presets():
    """Return sorted list of built-in preset names."""
    return sorted(PRESETS)


def _edit_gamedata(project, fn):
    """Parse GameData.inp, apply fn(gd_node), write back."""
    path = project.wpath(GAMEDATA_REL)
    root = script.parse(path.read_bytes())
    gd = script.find(root, "GameData") or root
    fn(gd)
    with open(path, "wb") as f:
        f.write(script.write(root))


def set_value(project, key, value):
    """Set a single key/value pair in the GameData node."""
    _edit_gamedata(project, lambda gd: gd.values.__setitem__(key, str(value)))


def apply_preset(project, name):
    """Apply a named preset (a collection of key/value tweaks) to the project.

    Raises KeyError if name is not in PRESETS.
    """
    if name not in PRESETS:
        raise KeyError(name)
    for key, val in PRESETS[name]:
        set_value(project, key, val)
