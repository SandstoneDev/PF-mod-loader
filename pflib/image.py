import os, tempfile
from . import iso as _iso, cso as _cso


class Image:
    def __init__(self, path, iso_out=None):
        self.path = path
        if _cso.is_cso(path):
            self.kind = "cso"
            if iso_out is not None:
                self._iso = iso_out
            else:
                self._iso = os.path.join(tempfile.mkdtemp(prefix="pflib_"), "image.iso")
            _cso.cso_to_iso(path, self._iso)
        else:
            self.kind = "iso"
            self._iso = path

    @property
    def iso_path(self):
        return self._iso

    def extract(self, out_dir, progress=None):
        return _iso.extract(self._iso, out_dir, progress=progress)

    def build(self, working_dir, out_path):
        """Rebuild image. If out_path ends .cso, produce CSO; else ISO."""
        if out_path.lower().endswith(".cso"):
            tmp = out_path + ".tmp.iso"
            _iso.rebuild(self._iso, working_dir, tmp)
            _cso.iso_to_cso(tmp, out_path)
            os.remove(tmp)
        else:
            _iso.rebuild(self._iso, working_dir, out_path)


def open_image(path, iso_out=None):
    return Image(path, iso_out=iso_out)
