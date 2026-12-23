"""Re-apply 'frozen' values every tick (the game rewrites them each frame).
.step(be) is synchronous + testable; .start()/.stop() run it on a daemon thread."""
import threading
import time


class FreezeManager:
    def __init__(self, interval=0.05):
        self.interval = interval
        self._frozen = {}                     # addr -> (kind, value)
        self._lock = threading.Lock()
        self._thread = None
        self._stop = threading.Event()

    def set_f32(self, addr, value):
        with self._lock:
            self._frozen[addr] = ("f32", value)

    def set_u32(self, addr, value):
        with self._lock:
            self._frozen[addr] = ("u32", value)

    def clear(self, addr):
        with self._lock:
            self._frozen.pop(addr, None)

    def clear_all(self):
        with self._lock:
            self._frozen.clear()

    def keys(self):
        with self._lock:
            return list(self._frozen)

    def step(self, be):
        with self._lock:
            items = list(self._frozen.items())
        for addr, (kind, value) in items:
            try:
                if kind == "f32":
                    be.write_f32(addr, value)
                else:
                    be.write_u32(addr, value)
            except Exception:
                pass

    def start(self, be):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()

        def _loop():
            while not self._stop.is_set():
                self.step(be)
                time.sleep(self.interval)

        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None
