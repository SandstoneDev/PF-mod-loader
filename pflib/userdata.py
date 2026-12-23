"""pflib.userdata - the user data directory and the lookup files kept there.

Lookup files are made on the user's machine from the user's own copy of the game and are
never shipped with the tool. They live in data_dir(): $PF_DATA_DIR if set, else
%LOCALAPPDATA%/pf-mod-suite on Windows, else $XDG_DATA_HOME/pf-mod-suite or
~/.local/share/pf-mod-suite.

  pf_eboot_paths.txt      asset paths the game executable names (pflib.reachability)
  vehicles_registry.json  vehicle registry (pflib.vehicles)

Without them the tool still works: pflib.vehicles reads the registry from the game's
model files (pflib.vehicle_registry_data), pflib.reachability answers UNKNOWN.
"""
import os

PATHS_FILE = "pf_eboot_paths.txt"
REGISTRY_FILE = "vehicles_registry.json"
ENV_DATA_DIR = "PF_DATA_DIR"


def data_dir():
    """Directory for user-generated lookup files (not created here)."""
    env = os.environ.get(ENV_DATA_DIR)
    if env:
        return env
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "pf-mod-suite")


def find(name):
    """Path of a lookup file, or None. Looks in data_dir(), then next to the package (a
    developer tree that still has the file)."""
    for d in (data_dir(), os.path.join(os.path.dirname(__file__), "data"), os.path.dirname(__file__)):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
    return None


# Optional makers of missing lookup files: callables name -> path or None. The public tool
# registers none; a private build may add one.
MAKERS = []


def ensure(name):
    """Path of lookup file `name`: found, else made by a registered maker, else None."""
    p = find(name)
    if p:
        return p
    for make in MAKERS:
        try:
            p = make(name)
        except Exception:
            p = None
        if p:
            return p
    return None
