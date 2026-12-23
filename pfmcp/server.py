from mcp.server.fastmcp import FastMCP
from . import core

mcp = FastMCP("pf-mod-suite")

mcp.tool()(core.pf_open)
mcp.tool()(core.pf_list)
mcp.tool()(core.pf_read_text)
mcp.tool()(core.pf_decode_model)
mcp.tool()(core.pf_decode_texture)
mcp.tool()(core.pf_replace)
mcp.tool()(core.pf_tweak)
mcp.tool()(core.pf_apply_preset)
mcp.tool()(core.pf_list_presets)
mcp.tool()(core.pf_restore)
mcp.tool()(core.pf_restore_all)
mcp.tool()(core.pf_build)
mcp.tool()(core.pf_decode_anim)
mcp.tool()(core.pf_decode_rig)


def main():
    mcp.run()


if __name__ == "__main__":
    main()
