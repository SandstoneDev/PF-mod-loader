"""Optional tests on your own game data.

Set PF_GAME_DIR to a folder that holds the unpacked data PAK of your own copy of the
game (the contents of ALL.PAK, so PF_GAME_DIR/Data/... exists; see `pftool pak-unpack`).
Music tracks are looked up in PF_GAME_DIR/Music (a copy of PSP_GAME/USRDIR/Music).
Without PF_GAME_DIR these tests are skipped. Nothing here searches the disk outside
PF_GAME_DIR, and nothing runs at import time except an environment lookup.
"""
import glob as _glob
import os
from pathlib import Path

import pytest

ENV = "PF_GAME_DIR"
REASON = "set PF_GAME_DIR to your own unpacked game data (a folder with Data/)"


def root():
    """PF_GAME_DIR as a Path, or None when unset or not a directory."""
    v = os.environ.get(ENV)
    return Path(v) if v and os.path.isdir(v) else None


def path(rel):
    """PF_GAME_DIR/rel, or None without PF_GAME_DIR."""
    r = root()
    return r / rel if r is not None else None


def has(rel):
    p = path(rel)
    return p is not None and p.exists()


def need(rel):
    """PF_GAME_DIR/rel; skips the test when it is not there."""
    p = path(rel)
    if p is None:
        pytest.skip(REASON)
    if not p.exists():
        pytest.skip("not in PF_GAME_DIR: " + rel)
    return p


def glob(pattern, recursive=False):
    """Sorted matches of pattern under PF_GAME_DIR ([] without it)."""
    r = root()
    if r is None:
        return []
    return sorted(_glob.glob(str(r / pattern), recursive=recursive))


def requires(rel):
    """skipif marker: the test needs PF_GAME_DIR/rel."""
    return pytest.mark.skipif(not has(rel), reason=REASON if root() is None else "not in PF_GAME_DIR: " + rel)
