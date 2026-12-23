"""pflib.mission — mission enumeration + scene-hierarchy assembly for the Mission hub.

Ties together the RE pieces (see docs "Миссии — система (RE)"):
- Data/Missions.inp -> Main>Missions pairs `Mission=<City>` give the 31 missions
  in order (= mission ID). Race.inp/TimeTrial.inp = the route subsets.
- Each <City> has Data/missionspp/<City>/{Mission,Race,TimeTrial}.stf (the 3 game
  modes). Inside a .stf: data\\missions\\<City>\\<Mode>.MSP (placement+script) +
  Resource.INP (asset manifest). pflib.stf mounts it; pflib.msp parses the .MSP.
- The scene hierarchy a mission instantiates = MSP tag-15 vehicles + tag-17
  characters + tag-18 objects + tag-52 pos-effects + triggers, PLUS the per-mode
  Resource.INP preload + the global CommonMissionStuff.dat list.
"""
import os
from . import script, stf, msp

MODES = ["Mission", "Race", "TimeTrial"]


def list_missions(missions_inp_bytes):
    """Ordered city names from Missions.inp (Main>Missions `Mission=<City>` pairs)."""
    root = script.parse(missions_inp_bytes)
    node = None
    for c in [root] + list(root.children):
        sub = script.find(c, "Missions")
        if sub:
            node = sub
            break
    if node is None:
        node = root.children[0] if root.children else root
    return [v for (k, v) in node.pairs if k.lower() == "mission" and v]


def msp_member(city, mode):
    """The .MSP path inside the <City>/<mode>.stf."""
    return "data\\missions\\%s\\%s.MSP" % (city, mode)


def resource_member(city, mode):
    base = {"Mission": "Resource", "Race": "Race", "TimeTrial": "TimeTrial"}[mode]
    return "data\\missions\\%s\\%s.INP" % (city, base)


def _ascii_paths(data):
    """Pull file paths out of an ASCII manifest (.dat / Resource.INP-ish text)."""
    try:
        txt = data.decode("latin1")
    except Exception:
        return []
    out = []
    for ln in txt.replace("\r", "\n").split("\n"):
        ln = ln.strip()
        if ln and not ln.startswith("#") and ("\\" in ln or "/" in ln or "." in ln):
            out.append(ln)
    return out


def _placed(lst):
    """Drop empty pool slots — a .MSP reserves fixed-size vehicle/character arrays
    and the unused entries are all-zero (type_id 0 at world origin). Rendering them
    piles 200 phantom spawns on (0,0,0), which looks like a broken cluster. Keep only
    entries with a non-origin position."""
    out = []
    for v in lst:
        p = v.get("position") or [0, 0, 0]
        if p[0] == 0 and p[1] == 0 and p[2] == 0:
            continue
        out.append(v)
    return out


def build_scene(msp_bytes, veh_names=None):
    """Scene hierarchy from a mission .MSP — categorized object lists with
    transforms/roles for a Unity-style inspector."""
    veh = _placed(msp.list_vehicles(msp_bytes))
    if veh_names:
        for v in veh:
            tid = v.get("type_id", -1)
            if 0 <= tid < len(veh_names):
                v["name"] = veh_names[tid]
    out = {
        "vehicles": veh,
        "characters": _placed(msp.list_characters(msp_bytes)),
        "objects": _placed(msp.list_objects(msp_bytes)),
        "poseffects": _placed(msp.list_poseffects(msp_bytes)),
    }
    try:
        out["triggers"] = msp.list_triggers(msp_bytes, out["characters"])
    except Exception:
        out["triggers"] = []
    out["counts"] = {k: len(v) for k, v in out.items() if isinstance(v, list)}
    return out
