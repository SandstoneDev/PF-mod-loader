def test_server_imports_and_registers_tools():
    import pfmcp.server as s
    assert s.mcp is not None
    from pfmcp import core
    for name in ["pf_open", "pf_list", "pf_read_text", "pf_decode_model",
                 "pf_replace", "pf_tweak", "pf_apply_preset", "pf_build"]:
        assert hasattr(core, name)
    assert callable(getattr(s, "main"))
