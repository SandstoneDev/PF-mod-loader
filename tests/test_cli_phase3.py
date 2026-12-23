import subprocess, sys, struct
from pathlib import Path
from tests.fixtures import make_pspp3d_min
from pflib.model import decode

def test_model_encode_grow(tmp_path):
    orig = tmp_path / "m.pspp3d"
    orig.write_bytes(make_pspp3d_min([(1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12)]))
    obj = tmp_path / "m.obj"
    obj.write_text("".join(f"v {i/32768} {i/32768} {i/32768}\n" for i in range(1, 7)))
    out = tmp_path / "out.pspp3d"
    r = subprocess.run([sys.executable, "-m", "pftool.cli", "model-encode",
                        str(orig), str(obj), str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    meshes = decode(out.read_bytes())
    assert len(meshes[0]["verts"]) == 6
