from pathlib import Path
import pytest
from fastapi.testclient import TestClient
import web.server as S

from tests import gamedata


def test_chpsp_no_project_409():
    S.STATE["project"] = None
    r = TestClient(S.app).get("/chpsp?rel=Data/Characters/x.chpsp")
    assert r.status_code == 409


@gamedata.requires("Data/Characters/Convicts_Lieutenant.chpsp")
def test_chpsp_real_returns_textured_submeshes():
    class _Proj:
        working = gamedata.root()

        def wpath(self, rel):            # eager stand-in for Project.wpath (lazy-open API)
            return self.working / rel
    S.STATE["project"] = _Proj()
    try:
        r = TestClient(S.app).get("/chpsp?rel=Data/Characters/Convicts_Lieutenant.chpsp")
        assert r.status_code == 200
        j = r.json()
        assert len(j["submeshes"]) >= 1
        s = j["submeshes"][0]
        assert "verts" in s and "uvs" in s and "faces" in s
        assert any(sm["tex"] and sm["tex"].startswith("data:image/png") for sm in j["submeshes"])
    finally:
        S.STATE["project"] = None
