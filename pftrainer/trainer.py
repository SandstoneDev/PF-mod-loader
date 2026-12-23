"""High-level trainer façade used by the web panel and CLI."""
import threading
import time

from . import addrmap as A
from . import calibrate as C
from .freeze import FreezeManager
from .patch import CodePatch

GOD_HEALTH = 9999.0


class Trainer:
    def __init__(self, backend):
        self.be = backend
        self.base = None
        self.freeze = FreezeManager()
        self._cam_patch = None
        self._god = False
        self._thread = None
        self._stop = threading.Event()

    # --- connection / calibration ---
    def calibrate(self):
        self.base = C.detect_base(self.be)
        return self.base

    def _require(self):
        if self.base is None:
            raise RuntimeError("not calibrated — call calibrate() first")

    def state(self):
        self._require()
        return C.probe(self.be, self.base)

    def _player(self):
        self._require()
        return A.player_obj(self.be, self.base)

    # --- features ---
    def set_health(self, value):
        self.be.write_f32(self._player() + A.HEALTH, value)

    def god(self, on):
        self._require()
        self._god = bool(on)
        if self._god:
            self.be.write_f32(self._player() + A.HEALTH, GOD_HEALTH)   # immediate

    def teleport(self, x, y, z):
        obj = self._player()
        self.be.write_f32(obj + A.POS_X, x)
        self.be.write_f32(obj + A.POS_Y, y)
        self.be.write_f32(obj + A.POS_Z, z)

    def set_timescale(self, factor):
        """factor 0 = pause, <1 = slow-mo, 1 = normal. Frozen so it sticks each frame."""
        self._require()
        if factor >= 1.0:
            self.freeze.clear(self.base + A.DT1); self.freeze.clear(self.base + A.DT2)
        else:
            for off in (A.DT1, A.DT2):
                cur = self.be.read_f32(self.base + off)
                self.freeze.set_f32(self.base + off, cur * factor)

    def set_skin(self, index):
        self._require()
        rec = A.find_player_actor(self.be, self.base)
        if rec is None:
            raise RuntimeError("player actor not found (verify PLAYER_ROLE_BIT)")
        self.be.write_u8(rec + A.ACTOR_SKIN, index)

    def freecam(self, on):
        self._require()
        if on:
            if self._cam_patch is None:
                self._cam_patch = CodePatch(self.base + A.CAM_WRITER, A.CAM_WRITER_SIZE)
            self._cam_patch.apply_nop(self.be)
        elif self._cam_patch is not None:
            self._cam_patch.restore(self.be)

    def set_camera(self, x, y, z, index=0):
        self._require()
        cam = A.camera(self.be, self.base, index)
        self.be.write_f32(cam + A.CAM_POSX, x)
        self.be.write_f32(cam + A.CAM_POSY, y)
        self.be.write_f32(cam + A.CAM_POSZ, z)

    # --- re-apply loop ---
    def tick(self):
        if self.base is None:
            return
        if self._god:
            try:
                self.be.write_f32(self._player() + A.HEALTH, GOD_HEALTH)   # re-resolve each tick (no stale ptr)
            except Exception:
                pass
        self.freeze.step(self.be)

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()

        def _loop():
            while not self._stop.is_set():
                self.tick()
                time.sleep(0.05)

        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None

    def disconnect_cleanup(self):
        """Stop loop, restore any code patch, clear freezes + god (call on disconnect/exit)."""
        self.stop()
        if self._cam_patch is not None:
            self._cam_patch.restore(self.be)
        self.freeze.clear_all()
        self._god = False
