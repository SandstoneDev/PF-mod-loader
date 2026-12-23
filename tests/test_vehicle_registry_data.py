"""pflib.vehicle_registry_data on synthetic vehicle images (no game bytes): the registry is
built from the model files of a project or an unpacked tree, without the executable, and
pflib.vehicles / pflib.reachability work without the EBOOT lookup files."""
import json
import struct

import pytest

from pflib import reachability, userdata, vehicle_registry_data as VRD, vehicles


def image(vid, kind=1, shape=0, main_off=0xB0, size=0x200):
    """A minimal .psppve-like image: Vehicle_Main offset at 0, id/kind/shape at main_off."""
    b = bytearray(size)
    struct.pack_into("<I", b, 0, main_off)
    struct.pack_into("<3I", b, main_off, vid, kind, shape)
    return bytes(b)


def write_tree(root, files):
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def test_read_header():
    h = VRD.read_header(image(7, kind=3, shape=2))
    assert h == {"id": 7, "kind_code": 3, "kind": "2Wheel", "shape": 2}
    assert VRD.read_header(image(1, kind=9))["kind"] == "kind9"
    past_end = struct.pack("<I", 0x400) + b"\0" * 60                  # offset beyond the file
    for bad in (b"", b"\0" * 64, past_end, image(1, main_off=0x2000, size=0x2100), image(99999)):
        with pytest.raises(VRD.VehicleDataError):
            VRD.read_header(bad)


def test_build_registry_order_conflicts_skipped():
    reg = VRD.build_registry([("x/Data/Vehicles/Bravo.psppve", image(5, kind=5)),
                              ("x/Data/Vehicles/Alpha.psppve", image(2, kind=1, shape=6)),
                              ("x/Data/Vehicles/Copy.psppve", image(5)),
                              ("x/Data/Vehicles/Junk.psppve", b"\0" * 8)])
    assert reg["source"] == "data" and reg["classes"] == []
    assert [(v["id"], v["name"], v["kind"]) for v in reg["vehicles"]] == [(2, "Alpha", "4Wheel"), (5, "Bravo", "Boat")]
    assert reg["vehicles"][0]["model_path"] == "Data/Vehicles/Alpha.psppve"
    assert reg["vehicles"][0]["class_code"] is None and reg["vehicles"][0]["shape"] == 6
    assert reg["conflicts"] == [{"id": 5, "model_path": "Data/Vehicles/Copy.psppve",
                                 "kept": "Data/Vehicles/Bravo.psppve"}]
    assert [s["model_path"] for s in reg["skipped"]] == ["Data/Vehicles/Junk.psppve"]


def test_model_rels_prefers_pak_over_stf_copies():
    rels = ["PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/missionspp/City01/Mission.stf__unpacked/data\\vehicles\\Alpha.psppve",
            "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Vehicles/Alpha.psppve",
            "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/missionspp/City01/Mission.stf__unpacked/data\\vehicles\\Only.psppve",
            "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Vehicles/Animation/Car.anp",
            "PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Vehicles/Sub/Deep.psppve"]
    m = VRD.model_rels(rels)
    assert m["data/vehicles/alpha.psppve"] == rels[1]
    assert m["data/vehicles/only.psppve"] == rels[2]
    assert set(m) == {"data/vehicles/alpha.psppve", "data/vehicles/only.psppve"}


def test_from_dir_and_cli(tmp_path, capsys):
    write_tree(tmp_path, {"Data/Vehicles/Alpha.psppve": image(0),
                          "Data/Vehicles/Heli.psppve": image(3, kind=4, shape=5),
                          "Data/Vehicles/shared.pspptb": b"tex"})
    reg = VRD.from_dir(str(tmp_path))
    assert [(v["id"], v["name"]) for v in reg["vehicles"]] == [(0, "Alpha"), (3, "Heli")]
    assert VRD.main([str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["vehicles"][1]["kind"] == "Heli"
    assert VRD.main([str(tmp_path)]) == 0
    from pftool import cli
    assert cli.main(["vehicle-registry", str(tmp_path), "--table-names"]) == 0
    assert VRD.main([str(tmp_path / "missing")]) == 1


class FakeProject:
    """Just what from_project and the vehicle hub use: list_files + read_bytes."""

    def __init__(self, root, files):
        self.root = root
        self.files = files
        self.reads = []

    def list_files(self):
        return sorted(self.files)

    def read_bytes(self, rel, pristine=False):
        self.reads.append(rel)
        return self.files[rel]


PAK = "PSP_GAME/USRDIR/ALL.PAK__unpacked/"


def fake_project(tmp_path):
    return FakeProject(tmp_path, {PAK + "Data/Vehicles/Alpha.psppve": image(0, shape=0),
                                  PAK + "Data/Vehicles/Boat.psppve": image(4, kind=5, shape=10),
                                  PAK + "Data/Text/x.dat": b"t"})


@pytest.fixture
def no_eboot_files(monkeypatch):
    """No generated lookup files and no $PF_EBOOT: the public 'plugin only' install."""
    monkeypatch.setattr(userdata, "find", lambda name: None)
    monkeypatch.setattr(userdata, "MAKERS", [])
    monkeypatch.delenv("PF_EBOOT", raising=False)
    vehicles.reset_registry()
    yield
    vehicles.reset_registry()


def test_vehicles_falls_back_to_project_data(tmp_path, no_eboot_files):
    p = fake_project(tmp_path)
    assert vehicles.list_vehicles() == []                       # no project, no EBOOT: empty
    vs = vehicles.list_vehicles(project=p)
    assert vs == [{"id": 0, "name": "Alpha", "class": "4Wheel"}, {"id": 4, "name": "Boat", "class": "Boat"}]
    assert vehicles.registry_source(project=p) == "data"
    n = len(p.reads)
    vehicles.list_vehicles(project=p)
    assert len(p.reads) == n                                     # cached per project
    r = vehicles.resolve(4, project=p)
    assert r["model"] == "Data/Vehicles/Boat.psppve" and r["class"] == {"code": None, "name": "Boat"}
    assert r["kind"] == "Boat" and r["body_shape"] == 10
    assert r["audio"] == {"eva": "", "vbf": ""} and r["anim"] == "" and r["driver_anp"] == ""
    assert r["camera_entry"] is None and r["registry_source"] == "data"
    with pytest.raises(KeyError):
        vehicles.resolve(1, project=p)


def test_eboot_registry_wins_over_data(tmp_path, monkeypatch):
    out = tmp_path / "d"
    out.mkdir()
    reg = {"vehicles": [{"id": 0, "name": "V_Alpha", "model_path": "Data/Vehicles/Alpha.psppve", "class_code": 0}],
           "classes": [{"code": 0, "name": "Sports_Car", "audio_base": "Data/Sounds/Vehicles/Pursuit"}]}
    (out / userdata.REGISTRY_FILE).write_text(json.dumps(reg), encoding="utf-8")
    monkeypatch.setattr(userdata, "find", lambda name: str(out / name) if (out / name).exists() else None)
    vehicles.reset_registry()
    try:
        p = fake_project(tmp_path)
        assert vehicles.list_vehicles(project=p) == [{"id": 0, "name": "V_Alpha", "class": "Sports_Car"}]
        assert vehicles.registry_source(project=p) == "eboot"
        r = vehicles.resolve(0, project=p)
        assert r["audio"]["eva"] == "Data/Sounds/Vehicles/Pursuit.eva" and r["registry_source"] == "eboot"
        assert p.reads == []
    finally:
        vehicles.reset_registry()


def test_reachability_without_list_says_unknown(no_eboot_files):
    a = reachability.Analyzer()
    assert a.source is None and not a.has_literals
    v = a.classify("PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Characters/Someone.chpsp")
    assert v["status"] == "UNKNOWN" and v["confidence"] == "LOW"
    # verdicts that do not need the EBOOT list stay as they are
    v = a.classify("PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Frontend/X/Y.pspptx")
    assert v["status"] == "SHADOWED_BY" and v["confidence"] == "LOW"
    assert a.classify("PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/FrontEnd/frontendcombi_textures.pspp3d")["status"] == "UNKNOWN"
    assert a.classify("PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/Vehicles/Old.ps2l3d")["status"] == "UNREFERENCED"
    assert a.classify("PSP_GAME/USRDIR/ALL.PAK__unpacked/Data/missionspp/City01/Mission.stf__unpacked/"
                      "data\\missions\\city01\\x.pob")["status"] == "IN_LOADED_STF"
    # with a list, the old verdict
    assert reachability.classify("Data/Characters/Someone.chpsp", set())["status"] == "UNREFERENCED"


def test_web_vehicle_hub_without_eboot(tmp_path, no_eboot_files):
    from fastapi.testclient import TestClient
    from web.server import app, STATE
    old = STATE["project"]
    STATE["project"] = fake_project(tmp_path)
    try:
        c = TestClient(app)
        j = c.get("/vehicles").json()
        assert j["source"] == "data" and [v["id"] for v in j["vehicles"]] == [0, 4]
        assert c.get("/vehicle", params={"id": 9}).status_code == 404
    finally:
        STATE["project"] = old


def test_on_game_data_without_eboot():
    """PF_GAME_DIR: every model file of the user's copy is a vehicle image with its own id."""
    from tests import gamedata
    root = gamedata.root()
    if root is None:
        pytest.skip(gamedata.REASON)
    reg = VRD.from_dir(str(root))
    vs = reg["vehicles"]
    assert vs and not reg["conflicts"] and not reg["skipped"]
    assert len({v["id"] for v in vs}) == len(vs)
    assert all(v["kind"] in VRD.KIND_NAMES.values() for v in vs)
    for v in vs:
        assert (root / v["model_path"]).is_file()


def resource_inp(idents):
    from pflib import script
    root = script.Node("Main")
    veh = script.Node("Vehicles")
    veh.pairs = [["Vehicle_Model", i] for i in idents]
    root.children = [veh]
    return script.serialize(root)


def bundle(level, idents, models):
    """A synthetic level bundle: Resource.INP naming `idents` + the given model files."""
    from pflib import stf
    files = [("DATA\MISSIONS\%s\RESOURCE.INP" % level, resource_inp(idents))]
    files += [("DATA\VEHICLES\%s.PSPPVE" % m.upper(), image(i)) for i, m in enumerate(models)]
    return stf.new(files)


def test_bundle_pair_and_table_names():
    one = bundle("L1", ["Team_Alpha", "Bravo", "Bravo"], ["Alpha", "Bravo"])
    assert VRD.bundle_pair(one) == ("alpha", "Team_Alpha")
    assert VRD.bundle_pair(bundle("L2", ["X_A", "X_B"], ["A", "B"])) is None          # two unmatched: no guess
    assert VRD.bundle_pair(bundle("L3", ["Bravo"], ["Bravo"])) is None                # all matched
    from pflib import stf
    assert VRD.bundle_pair(stf.new([("DATA\X.INP", b"")])) is None                  # no Resource.INP
    assert VRD.infer_table_names([one, one, b"not a bundle"]) == {"alpha": "Team_Alpha"}
    # a model paired with two identifiers (or an identifier with two models) is dropped
    other = bundle("L4", ["Team_Other", "Bravo"], ["Alpha", "Bravo"])
    assert VRD.infer_table_names([one, other]) == {}
    twin = bundle("L5", ["Team_Alpha", "Bravo"], ["Charlie", "Bravo"])
    assert VRD.infer_table_names([one, twin]) == {}


def test_table_names_in_registry(tmp_path):
    write_tree(tmp_path, {"Data/Vehicles/Alpha.psppve": image(0),
                          "Data/Vehicles/Bravo.psppve": image(1),
                          "Data/missionspp/L1/Mission.stf": bundle("L1", ["Team_Alpha", "Bravo"], ["Alpha", "Bravo"])})
    plain = VRD.from_dir(str(tmp_path))
    assert [v["name"] for v in plain["vehicles"]] == ["Alpha", "Bravo"]
    reg = VRD.from_dir(str(tmp_path), table_names=True)
    assert [v["name"] for v in reg["vehicles"]] == ["Team_Alpha", "Bravo"]
    assert reg["vehicles"][0]["model_path"] == "Data/Vehicles/Alpha.psppve"
    assert reg["vehicles"][0]["name_source"] == "resource.inp" and "name_source" not in reg["vehicles"][1]
    files = {PAK + "Data/Vehicles/Alpha.psppve": image(0), PAK + "Data/Vehicles/Bravo.psppve": image(1),
             PAK + "Data/missionspp/L1/Mission.stf": bundle("L1", ["Team_Alpha", "Bravo"], ["Alpha", "Bravo"]),
             PAK + "Data/missionspp/L1/Mission.stf__unpacked/x.stf": b"inside a mount"}
    p = FakeProject(tmp_path, files)
    assert [v["name"] for v in VRD.from_project(p, table_names=True)["vehicles"]] == ["Team_Alpha", "Bravo"]
    assert PAK + "Data/missionspp/L1/Mission.stf__unpacked/x.stf" not in p.reads
