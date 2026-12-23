from pfmcp import core
from tests.fixtures import make_anp_min

def test_pf_decode_anim_from_path(tmp_path):
    p = tmp_path / "a.anp"
    p.write_bytes(make_anp_min(compressed=False))
    res = core.pf_decode_anim(str(p))
    assert res["clip_count"] == 1
    assert res["clips"][0]["channel_count"] == 1
    assert round(res["clips"][0]["duration"], 1) == 10.0

def test_tools_registered():
    import pfmcp.server as s
    names = {t.name for t in s.mcp._tool_manager.list_tools()}
    assert {"pf_decode_rig", "pf_decode_anim"} <= names
