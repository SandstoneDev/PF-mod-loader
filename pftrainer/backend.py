"""Memory access abstraction for the trainer.

MemoryBackend is the interface every consumer uses; MockBackend is an in-memory
sparse implementation for tests; PPSSPPClient (client.py) is the live one.
"""
import abc
import struct


class MemoryBackend(abc.ABC):
    @abc.abstractmethod
    def read_u8(self, addr: int) -> int: ...
    @abc.abstractmethod
    def read_u16(self, addr: int) -> int: ...
    @abc.abstractmethod
    def read_u32(self, addr: int) -> int: ...
    @abc.abstractmethod
    def write_u8(self, addr: int, val: int) -> None: ...
    @abc.abstractmethod
    def write_u16(self, addr: int, val: int) -> None: ...
    @abc.abstractmethod
    def write_u32(self, addr: int, val: int) -> None: ...
    @abc.abstractmethod
    def read_bytes(self, addr: int, size: int) -> bytes: ...
    @abc.abstractmethod
    def write_bytes(self, addr: int, data: bytes) -> None: ...

    # concrete float helpers (same for every backend)
    def read_f32(self, addr: int) -> float:
        return struct.unpack("<f", self.read_bytes(addr, 4))[0]

    def write_f32(self, addr: int, val: float) -> None:
        self.write_bytes(addr, struct.pack("<f", val))


class MockBackend(MemoryBackend):
    """Sparse byte-addressed RAM (unset bytes read as 0)."""
    def __init__(self):
        self.mem = {}

    def read_bytes(self, addr, size):
        return bytes(self.mem.get(addr + i, 0) for i in range(size))

    def write_bytes(self, addr, data):
        for i, b in enumerate(data):
            self.mem[addr + i] = b

    def read_u8(self, addr):
        return self.mem.get(addr, 0)

    def read_u16(self, addr):
        return struct.unpack("<H", self.read_bytes(addr, 2))[0]

    def read_u32(self, addr):
        return struct.unpack("<I", self.read_bytes(addr, 4))[0]

    def write_u8(self, addr, val):
        self.mem[addr] = val & 0xFF

    def write_u16(self, addr, val):
        self.write_bytes(addr, struct.pack("<H", val & 0xFFFF))

    def write_u32(self, addr, val):
        self.write_bytes(addr, struct.pack("<I", val & 0xFFFFFFFF))
