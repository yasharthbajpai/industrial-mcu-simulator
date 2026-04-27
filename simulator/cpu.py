"""
Virtual CPU

Simulates the CPU core of an industrial microcontroller with:
    - 16 general-purpose registers (R0-R15)
    - Special registers: PC, SP, SR (status register)
    - ALU with arithmetic, logic, and comparison operations
    - Fetch-Decode-Execute cycle
    - Stack operations for subroutine calls and interrupt handling

Status Register (SR) bits:
    Bit 0: Zero flag (Z)
    Bit 1: Carry flag (C)
    Bit 2: Negative flag (N)
    Bit 3: Overflow flag (V)
    Bit 4: Interrupt Enable (I)

Instruction encoding (32-bit):
    [31:24] opcode (8 bits)
    [23:20] Rd     (4 bits) destination register
    [19:16] Rs     (4 bits) source register 1
    [15:12] Rt     (4 bits) source register 2
    [11:0]  imm    (12 bits) immediate value
"""

from enum import IntEnum
from typing import Optional

from simulator.memory import Memory, RAM_END, PROGRAM_START


class Opcode(IntEnum):
    NOP = 0x00
    MOV_IMM = 0x01   # MOV Rd, #imm
    MOV_REG = 0x02   # MOV Rd, Rs
    LDR = 0x03       # LDR Rd, [addr]
    STR = 0x04       # STR Rs, [addr]
    LDR_REG = 0x05   # LDR Rd, [Rs]
    STR_REG = 0x06   # STR Rs, [Rd]  (store Rs to address in Rd)
    ADD = 0x10       # ADD Rd, Rs, Rt
    SUB = 0x11       # SUB Rd, Rs, Rt
    MUL = 0x12       # MUL Rd, Rs, Rt
    ADD_IMM = 0x13   # ADD Rd, Rs, #imm
    SUB_IMM = 0x14   # SUB Rd, Rs, #imm
    AND = 0x20       # AND Rd, Rs, Rt
    OR = 0x21        # OR Rd, Rs, Rt
    XOR = 0x22       # XOR Rd, Rs, Rt
    NOT = 0x23       # NOT Rd, Rs
    SHL = 0x24       # SHL Rd, Rs, #imm
    SHR = 0x25       # SHR Rd, Rs, #imm
    CMP = 0x30       # CMP Rs, Rt
    CMP_IMM = 0x31   # CMP Rs, #imm
    BEQ = 0x40       # Branch if equal (Z=1)
    BNE = 0x41       # Branch if not equal (Z=0)
    BGT = 0x42       # Branch if greater than
    BLT = 0x43       # Branch if less than
    BGE = 0x44       # Branch if greater or equal
    BLE = 0x45       # Branch if less or equal
    JMP = 0x46       # Unconditional jump
    PUSH = 0x50      # PUSH Rs
    POP = 0x51       # POP Rd
    CALL = 0x60      # CALL addr (push PC, jump)
    RET = 0x61       # RET (pop PC)
    RETI = 0x62      # Return from interrupt
    SEI = 0x70       # Set interrupt enable
    CLI = 0x71       # Clear interrupt enable
    HALT = 0xF0      # Halt CPU
    TOGGLE = 0xF1    # TOGGLE [addr] — XOR memory byte with 0xFF
    MOV_IMM16 = 0xF2 # MOV Rd, #imm16 — load 16-bit immediate


NUM_REGS = 16

# SR flag bit positions
FLAG_Z = 0  # Zero
FLAG_C = 1  # Carry
FLAG_N = 2  # Negative
FLAG_V = 3  # Overflow
FLAG_I = 4  # Interrupt enable


def encode_instruction(opcode: int, rd: int = 0, rs: int = 0, rt: int = 0, imm: int = 0) -> int:
    """Encode an instruction into a 32-bit word."""
    return ((opcode & 0xFF) << 24 |
            (rd & 0x0F) << 20 |
            (rs & 0x0F) << 16 |
            (rt & 0x0F) << 12 |
            (imm & 0xFFF))


class CPU:
    """Virtual CPU with fetch-decode-execute cycle."""

    def __init__(self, memory: Memory):
        self.memory = memory
        self.registers = [0] * NUM_REGS
        self.pc = 0          # Program counter (instruction index, not byte address)
        self.sp = RAM_END    # Stack pointer (grows downward)
        self.sr = 0          # Status register
        self.halted = False
        self.cycle_count = 0
        self._current_instruction_text = ""
        # Interrupt handling
        self._in_isr = False
        self._isr_return_pc = 0
        self._isr_return_sr = 0
        # Callbacks
        self._on_sei = None
        self._on_cli = None
        self._on_reti = None

    def set_callbacks(self, on_sei=None, on_cli=None, on_reti=None):
        self._on_sei = on_sei
        self._on_cli = on_cli
        self._on_reti = on_reti

    def _set_flag(self, flag: int, value: bool):
        if value:
            self.sr |= (1 << flag)
        else:
            self.sr &= ~(1 << flag)

    def _get_flag(self, flag: int) -> bool:
        return bool((self.sr >> flag) & 1)

    def _update_flags(self, result: int):
        """Update Z and N flags based on result."""
        self._set_flag(FLAG_Z, (result & 0xFFFF) == 0)
        self._set_flag(FLAG_N, bool(result & 0x8000))

    def _push(self, value: int):
        """Push a 16-bit value onto the stack."""
        self.sp -= 1
        self.memory.write(self.sp, value & 0xFF)
        self.sp -= 1
        self.memory.write(self.sp, (value >> 8) & 0xFF)

    def _pop(self) -> int:
        """Pop a 16-bit value from the stack."""
        high = self.memory.read(self.sp)
        self.sp += 1
        low = self.memory.read(self.sp)
        self.sp += 1
        return (high << 8) | low

    def enter_isr(self, vector_address: int):
        """Enter an interrupt service routine."""
        self._push(self.pc)
        self._push(self.sr)
        self._in_isr = True
        self.pc = vector_address
        self._set_flag(FLAG_I, False)  # Disable interrupts in ISR by default

    def tick(self) -> bool:
        """
        Execute one instruction cycle.
        Returns True if an instruction was executed, False if halted.
        """
        if self.halted:
            return False

        # Fetch
        try:
            instruction = self.memory.fetch_instruction(self.pc)
        except MemoryError:
            self.halted = True
            return False

        # Decode
        opcode = (instruction >> 24) & 0xFF
        rd = (instruction >> 20) & 0x0F
        rs = (instruction >> 16) & 0x0F
        rt = (instruction >> 12) & 0x0F
        imm = instruction & 0xFFF
        # Sign-extend 12-bit immediate for branches
        if imm & 0x800:
            imm_signed = imm - 0x1000
        else:
            imm_signed = imm

        # Execute
        self.pc += 1
        self.cycle_count += 1

        if opcode == Opcode.NOP:
            self._current_instruction_text = "NOP"

        elif opcode == Opcode.MOV_IMM:
            self.registers[rd] = imm & 0xFFFF
            self._current_instruction_text = f"MOV R{rd}, #{imm}"

        elif opcode == Opcode.MOV_IMM16:
            # 16-bit immediate: use rs and rt fields + imm for full 16 bits
            val16 = ((rs & 0x0F) << 12) | (imm & 0xFFF)
            self.registers[rd] = val16 & 0xFFFF
            self._current_instruction_text = f"MOV R{rd}, #{val16}"

        elif opcode == Opcode.MOV_REG:
            self.registers[rd] = self.registers[rs]
            self._current_instruction_text = f"MOV R{rd}, R{rs}"

        elif opcode == Opcode.LDR:
            addr = imm
            # For addresses > 12 bits, combine rs field
            if rs:
                addr = (rs << 12) | imm
            val = self.memory.read(addr)
            self.registers[rd] = val
            self._current_instruction_text = f"LDR R{rd}, [0x{addr:04X}]"

        elif opcode == Opcode.STR:
            addr = imm
            if rd:
                addr = (rd << 12) | imm
            val = self.registers[rs] & 0xFF
            self.memory.write(addr, val)
            self._current_instruction_text = f"STR R{rs}, [0x{addr:04X}]"

        elif opcode == Opcode.LDR_REG:
            addr = self.registers[rs] & 0xFFFF
            self.registers[rd] = self.memory.read(addr)
            self._current_instruction_text = f"LDR R{rd}, [R{rs}]"

        elif opcode == Opcode.STR_REG:
            addr = self.registers[rd] & 0xFFFF
            self.memory.write(addr, self.registers[rs] & 0xFF)
            self._current_instruction_text = f"STR R{rs}, [R{rd}]"

        elif opcode == Opcode.ADD:
            result = self.registers[rs] + self.registers[rt]
            self._set_flag(FLAG_C, result > 0xFFFF)
            self.registers[rd] = result & 0xFFFF
            self._update_flags(self.registers[rd])
            self._current_instruction_text = f"ADD R{rd}, R{rs}, R{rt}"

        elif opcode == Opcode.SUB:
            result = self.registers[rs] - self.registers[rt]
            self._set_flag(FLAG_C, result < 0)
            self.registers[rd] = result & 0xFFFF
            self._update_flags(self.registers[rd])
            self._current_instruction_text = f"SUB R{rd}, R{rs}, R{rt}"

        elif opcode == Opcode.MUL:
            result = self.registers[rs] * self.registers[rt]
            self.registers[rd] = result & 0xFFFF
            self._update_flags(self.registers[rd])
            self._current_instruction_text = f"MUL R{rd}, R{rs}, R{rt}"

        elif opcode == Opcode.ADD_IMM:
            result = self.registers[rs] + imm
            self._set_flag(FLAG_C, result > 0xFFFF)
            self.registers[rd] = result & 0xFFFF
            self._update_flags(self.registers[rd])
            self._current_instruction_text = f"ADD R{rd}, R{rs}, #{imm}"

        elif opcode == Opcode.SUB_IMM:
            result = self.registers[rs] - imm
            self._set_flag(FLAG_C, result < 0)
            self.registers[rd] = result & 0xFFFF
            self._update_flags(self.registers[rd])
            self._current_instruction_text = f"SUB R{rd}, R{rs}, #{imm}"

        elif opcode == Opcode.AND:
            self.registers[rd] = self.registers[rs] & self.registers[rt]
            self._update_flags(self.registers[rd])
            self._current_instruction_text = f"AND R{rd}, R{rs}, R{rt}"

        elif opcode == Opcode.OR:
            self.registers[rd] = self.registers[rs] | self.registers[rt]
            self._update_flags(self.registers[rd])
            self._current_instruction_text = f"OR R{rd}, R{rs}, R{rt}"

        elif opcode == Opcode.XOR:
            self.registers[rd] = self.registers[rs] ^ self.registers[rt]
            self._update_flags(self.registers[rd])
            self._current_instruction_text = f"XOR R{rd}, R{rs}, R{rt}"

        elif opcode == Opcode.NOT:
            self.registers[rd] = (~self.registers[rs]) & 0xFFFF
            self._update_flags(self.registers[rd])
            self._current_instruction_text = f"NOT R{rd}, R{rs}"

        elif opcode == Opcode.SHL:
            self.registers[rd] = (self.registers[rs] << imm) & 0xFFFF
            self._update_flags(self.registers[rd])
            self._current_instruction_text = f"SHL R{rd}, R{rs}, #{imm}"

        elif opcode == Opcode.SHR:
            self.registers[rd] = self.registers[rs] >> imm
            self._update_flags(self.registers[rd])
            self._current_instruction_text = f"SHR R{rd}, R{rs}, #{imm}"

        elif opcode == Opcode.CMP:
            result = self.registers[rs] - self.registers[rt]
            self._set_flag(FLAG_Z, result == 0)
            self._set_flag(FLAG_N, result < 0)
            self._set_flag(FLAG_C, self.registers[rs] < self.registers[rt])
            self._current_instruction_text = f"CMP R{rs}, R{rt}"

        elif opcode == Opcode.CMP_IMM:
            result = self.registers[rs] - imm
            self._set_flag(FLAG_Z, result == 0)
            self._set_flag(FLAG_N, result < 0)
            self._set_flag(FLAG_C, self.registers[rs] < imm)
            self._current_instruction_text = f"CMP R{rs}, #{imm}"

        elif opcode == Opcode.BEQ:
            if self._get_flag(FLAG_Z):
                self.pc += imm_signed - 1  # -1 because we already incremented
            self._current_instruction_text = f"BEQ {imm_signed:+d}"

        elif opcode == Opcode.BNE:
            if not self._get_flag(FLAG_Z):
                self.pc += imm_signed - 1
            self._current_instruction_text = f"BNE {imm_signed:+d}"

        elif opcode == Opcode.BGT:
            if not self._get_flag(FLAG_Z) and not self._get_flag(FLAG_N):
                self.pc += imm_signed - 1
            self._current_instruction_text = f"BGT {imm_signed:+d}"

        elif opcode == Opcode.BLT:
            if self._get_flag(FLAG_N):
                self.pc += imm_signed - 1
            self._current_instruction_text = f"BLT {imm_signed:+d}"

        elif opcode == Opcode.BGE:
            if not self._get_flag(FLAG_N):
                self.pc += imm_signed - 1
            self._current_instruction_text = f"BGE {imm_signed:+d}"

        elif opcode == Opcode.BLE:
            if self._get_flag(FLAG_Z) or self._get_flag(FLAG_N):
                self.pc += imm_signed - 1
            self._current_instruction_text = f"BLE {imm_signed:+d}"

        elif opcode == Opcode.JMP:
            self.pc = imm
            self._current_instruction_text = f"JMP {imm}"

        elif opcode == Opcode.PUSH:
            self._push(self.registers[rs])
            self._current_instruction_text = f"PUSH R{rs}"

        elif opcode == Opcode.POP:
            self.registers[rd] = self._pop()
            self._current_instruction_text = f"POP R{rd}"

        elif opcode == Opcode.CALL:
            self._push(self.pc)
            self.pc = imm
            self._current_instruction_text = f"CALL {imm}"

        elif opcode == Opcode.RET:
            self.pc = self._pop()
            self._current_instruction_text = "RET"

        elif opcode == Opcode.RETI:
            self.sr = self._pop()
            self.pc = self._pop()
            self._in_isr = False
            if self._on_reti:
                self._on_reti()
            self._current_instruction_text = "RETI"

        elif opcode == Opcode.SEI:
            self._set_flag(FLAG_I, True)
            if self._on_sei:
                self._on_sei()
            self._current_instruction_text = "SEI"

        elif opcode == Opcode.CLI:
            self._set_flag(FLAG_I, False)
            if self._on_cli:
                self._on_cli()
            self._current_instruction_text = "CLI"

        elif opcode == Opcode.HALT:
            self.halted = True
            self._current_instruction_text = "HALT"

        elif opcode == Opcode.TOGGLE:
            addr = imm
            if rd:
                addr = (rd << 12) | imm
            current = self.memory.read(addr)
            self.memory.write(addr, current ^ 0xFF)
            self._current_instruction_text = f"TOGGLE [0x{addr:04X}]"

        else:
            self._current_instruction_text = f"UNKNOWN 0x{opcode:02X}"

        return True

    def reset(self):
        self.registers = [0] * NUM_REGS
        self.pc = 0
        self.sp = RAM_END
        self.sr = 0
        self.halted = False
        self.cycle_count = 0
        self._in_isr = False
        self._current_instruction_text = ""

    def get_state(self) -> dict:
        return {
            "registers": self.registers[:],
            "pc": self.pc,
            "sp": self.sp,
            "sr": self.sr,
            "flags": {
                "Z": self._get_flag(FLAG_Z),
                "C": self._get_flag(FLAG_C),
                "N": self._get_flag(FLAG_N),
                "V": self._get_flag(FLAG_V),
                "I": self._get_flag(FLAG_I),
            },
            "halted": self.halted,
            "cycle_count": self.cycle_count,
            "current_instruction": self._current_instruction_text,
            "in_isr": self._in_isr,
        }
