"""
Memory System with Memory-Mapped I/O

Simulates the memory architecture of an industrial microcontroller.
Implements memory-mapped I/O — the same mechanism used in real ARM Cortex-M,
AVR, and other embedded processors where peripherals are accessed through
specific memory addresses.

Memory Map (4KB = 4096 bytes):
    0x0000–0x00FF : Interrupt Vector Table (64 vectors × 2 bytes each)
    0x0100–0x07FF : Program Memory (1792 bytes for instructions)
    0x0800–0x0FFF : RAM (2048 bytes for data + stack)
    0x1000–0x100F : GPIO Registers
    0x1010–0x101F : Timer Registers
    0x1020–0x102F : Interrupt Control Registers
    0x1030–0x103F : Peripheral Data Registers
"""

from dataclasses import dataclass, field
from typing import Callable, Optional


# Memory region boundaries
IVT_START = 0x0000
IVT_END = 0x00FF
PROGRAM_START = 0x0100
PROGRAM_END = 0x07FF
RAM_START = 0x0800
RAM_END = 0x0FFF
GPIO_START = 0x1000
GPIO_END = 0x100F
TIMER_START = 0x1010
TIMER_END = 0x101F
INT_CTRL_START = 0x1020
INT_CTRL_END = 0x102F
PERIPH_START = 0x1030
PERIPH_END = 0x103F

MEMORY_SIZE = 0x1040  # Total addressable memory


@dataclass
class MemoryRegion:
    """Defines a memory-mapped I/O region with optional read/write hooks."""
    name: str
    start: int
    end: int
    on_read: Optional[Callable[[int], int]] = None
    on_write: Optional[Callable[[int, int], None]] = None


class Memory:
    """
    Simulates the memory subsystem of an embedded microcontroller.
    
    Supports memory-mapped I/O: reads/writes to specific address ranges
    are intercepted and routed to peripheral handlers, exactly as in
    real hardware.
    """

    def __init__(self, size: int = MEMORY_SIZE):
        self._data = bytearray(size)
        self._size = size
        self._io_regions: list[MemoryRegion] = []
        self._access_log: list[dict] = []  # Track memory accesses for visualization
        self._max_log_size = 200

    def register_io_region(self, region: MemoryRegion):
        """Register a memory-mapped I/O region with read/write handlers."""
        self._io_regions.append(region)

    def read(self, address: int) -> int:
        """
        Read a byte from memory.
        
        If the address falls within a registered I/O region with a read
        handler, the handler is called instead of returning raw memory.
        This is how real MCUs read sensor values, GPIO states, etc.
        """
        if address < 0 or address >= self._size:
            raise MemoryError(f"Memory read out of bounds: 0x{address:04X}")

        # Check for memory-mapped I/O read hooks
        for region in self._io_regions:
            if region.start <= address <= region.end and region.on_read:
                value = region.on_read(address)
                self._log_access("read", address, value, region.name)
                return value & 0xFF

        value = self._data[address]
        self._log_access("read", address, value)
        return value

    def write(self, address: int, value: int):
        """
        Write a byte to memory.
        
        If the address falls within a registered I/O region with a write
        handler, the handler is called to propagate the write to the
        appropriate peripheral (e.g., setting a GPIO pin, configuring a timer).
        """
        if address < 0 or address >= self._size:
            raise MemoryError(f"Memory write out of bounds: 0x{address:04X}")

        value = value & 0xFF  # Clamp to byte

        # Check for memory-mapped I/O write hooks
        for region in self._io_regions:
            if region.start <= address <= region.end and region.on_write:
                region.on_write(address, value)
                self._data[address] = value
                self._log_access("write", address, value, region.name)
                return

        self._data[address] = value
        self._log_access("write", address, value)

    def read_word(self, address: int) -> int:
        """Read a 16-bit word (little-endian) from memory."""
        low = self.read(address)
        high = self.read(address + 1)
        return (high << 8) | low

    def write_word(self, address: int, value: int):
        """Write a 16-bit word (little-endian) to memory."""
        self.write(address, value & 0xFF)
        self.write(address + 1, (value >> 8) & 0xFF)

    def load_program(self, instructions: list[int], start: int = PROGRAM_START):
        """
        Load assembled instructions into program memory.
        Each instruction is stored as a 32-bit value (4 bytes).
        """
        addr = start
        for instruction in instructions:
            if addr + 3 > PROGRAM_END:
                raise MemoryError("Program too large for program memory")
            # Store 32-bit instruction in little-endian
            self._data[addr] = instruction & 0xFF
            self._data[addr + 1] = (instruction >> 8) & 0xFF
            self._data[addr + 2] = (instruction >> 16) & 0xFF
            self._data[addr + 3] = (instruction >> 24) & 0xFF
            addr += 4

    def fetch_instruction(self, pc: int) -> int:
        """Fetch a 32-bit instruction from program memory."""
        addr = PROGRAM_START + (pc * 4)
        if addr + 3 > PROGRAM_END:
            raise MemoryError(f"Instruction fetch out of bounds: PC={pc}")
        b0 = self._data[addr]
        b1 = self._data[addr + 1]
        b2 = self._data[addr + 2]
        b3 = self._data[addr + 3]
        return b0 | (b1 << 8) | (b2 << 16) | (b3 << 24)

    def get_region_data(self, start: int, end: int) -> list[int]:
        """Get a copy of data in a memory region (for visualization)."""
        return list(self._data[start:end + 1])

    def _log_access(self, op: str, address: int, value: int, region: str = ""):
        """Log memory access for dashboard visualization."""
        entry = {"op": op, "addr": address, "val": value}
        if region:
            entry["region"] = region
        self._access_log.append(entry)
        if len(self._access_log) > self._max_log_size:
            self._access_log.pop(0)

    def get_access_log(self) -> list[dict]:
        """Return recent memory access log and clear it."""
        log = self._access_log.copy()
        self._access_log.clear()
        return log

    def reset(self):
        """Clear all memory."""
        self._data = bytearray(self._size)
        self._access_log.clear()

    def get_snapshot(self) -> dict:
        """Get memory state snapshot for the dashboard."""
        return {
            "ivt": self.get_region_data(IVT_START, IVT_START + 0x1F),
            "program": self.get_region_data(PROGRAM_START, min(PROGRAM_START + 0x3F, PROGRAM_END)),
            "ram": self.get_region_data(RAM_START, min(RAM_START + 0x3F, RAM_END)),
            "gpio": self.get_region_data(GPIO_START, GPIO_END),
            "timer": self.get_region_data(TIMER_START, TIMER_END),
            "int_ctrl": self.get_region_data(INT_CTRL_START, INT_CTRL_END),
            "periph": self.get_region_data(PERIPH_START, PERIPH_END),
        }
