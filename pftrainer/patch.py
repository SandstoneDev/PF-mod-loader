"""Temporary in-RAM code patch with guaranteed restore (used for free-cam: NOP the
camera-writer so the game stops overwriting the camera matrix)."""

NOP4 = b"\x00\x00\x00\x00"          # MIPS NOP (sll $zero,$zero,0)


class CodePatch:
    def __init__(self, addr: int, size: int):
        self.addr = addr
        self.size = size
        self._orig = None
        self.applied = False

    def apply(self, be, new_bytes: bytes) -> None:
        if len(new_bytes) != self.size:
            raise ValueError(f"patch needs {self.size} bytes, got {len(new_bytes)}")
        if self._orig is None:
            self._orig = be.read_bytes(self.addr, self.size)
        be.write_bytes(self.addr, new_bytes)
        self.applied = True

    def apply_nop(self, be) -> None:
        self.apply(be, NOP4 * (self.size // 4))

    def restore(self, be) -> None:
        if self._orig is not None and self.applied:
            be.write_bytes(self.addr, self._orig)
            self.applied = False
