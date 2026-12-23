from pflib import model
from tests.fixtures import make_pspp3d_min


def test_decode_min():
    blob = make_pspp3d_min([(100, 200, 300), (400, 500, 600), (700, 800, 900)])
    meshes = model.decode(blob)
    assert len(meshes) == 1
    m = meshes[0]
    assert len(m["verts"]) == 3
    assert len(m["faces"]) == 1            # tri-strip of 3 verts -> 1 triangle
    assert abs(m["verts"][0][0] - 100 / 32768.0) < 1e-6
    assert abs(m["verts"][2][2] - 900 / 32768.0) < 1e-6
    assert m["faces"][0] == [0, 1, 2]
