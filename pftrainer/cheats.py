"""Generate CWCheat .ini text for static toggles (no live connection needed)."""
from . import addrmap as A

PSP_CHEAT_ORIGIN = 0x08000000
GAME_ID = "UCES00019"           # disc id of the EU release the offsets in addrmap belong to
TITLE = "Trainer (EU)"          # neutral label for the _G line; CWCheat matches by _S only


def cheat_addr(live_addr: int) -> int:
    return (live_addr - PSP_CHEAT_ORIGIN) & 0x0FFFFFFF


def _line(code_type: int, live_addr: int, value: int) -> str:
    return f"_L 0x{code_type:X}{cheat_addr(live_addr):07X} 0x{value:08X}"


def _unlock_all(base):
    addr = base + A.PROFILE + A.UNLOCK_OFF
    return ["_C0 Unlock All"] + [_line(2, addr + 4 * i, 0xFFFFFFFF) for i in range(7)]


def _no_traffic(base):
    return ["_C0 No Traffic", _line(0, base + A.TRAFFIC, 1)]   # engine: 1 = off


CHEATS = {"unlock_all": _unlock_all, "no_traffic": _no_traffic}


def build_ini(game_id: str, title: str, base: int, names) -> str:
    """CWCheat text: '_S <game_id>', '_G <title>', then one block per known cheat name."""
    lines = [f"_S {game_id}", f"_G {title}", ""]
    for n in names:
        if n in CHEATS:
            lines += CHEATS[n](base)
            lines.append("")
    return "\n".join(lines)
