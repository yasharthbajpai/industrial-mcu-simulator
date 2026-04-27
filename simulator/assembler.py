"""
Assembler

Converts human-readable assembly source code into machine code (list of
32-bit instruction words) that can be loaded into the virtual CPU's program memory.

Supported syntax:
    MOV R0, #255        ; Load immediate
    MOV R0, R1          ; Register copy
    LDR R0, [0x1030]    ; Load from memory address
    STR R0, [0x1000]    ; Store to memory address
    ADD R0, R1, R2      ; Add registers
    SUB R0, R1, #10     ; Subtract immediate
    CMP R0, R1          ; Compare registers
    CMP R0, #100        ; Compare with immediate
    BEQ LABEL           ; Branch if equal
    JMP LABEL           ; Unconditional jump
    LABEL:              ; Label definition
    ; comment           ; Line comment
    SEI / CLI           ; Enable/disable interrupts
    HALT                ; Stop execution
    TOGGLE [0x1000]     ; Toggle byte at address
"""

import re
from simulator.cpu import Opcode, encode_instruction


class AssemblerError(Exception):
    def __init__(self, line_num: int, message: str):
        self.line_num = line_num
        super().__init__(f"Line {line_num}: {message}")


def _parse_register(token: str) -> int:
    """Parse a register token like 'R0', 'R15'."""
    token = token.strip().rstrip(",").upper()
    if not token.startswith("R"):
        raise ValueError(f"Expected register, got '{token}'")
    num = int(token[1:])
    if num < 0 or num > 15:
        raise ValueError(f"Register out of range: {token}")
    return num


def _parse_immediate(token: str) -> int:
    """Parse an immediate value like '#255', '#0xFF'."""
    token = token.strip().rstrip(",")
    if token.startswith("#"):
        token = token[1:]
    if token.lower().startswith("0x"):
        return int(token, 16)
    return int(token)


def _parse_address(token: str) -> int:
    """Parse a memory address like '[0x1030]'."""
    token = token.strip()
    if token.startswith("[") and token.endswith("]"):
        addr_str = token[1:-1].strip()
        if addr_str.lower().startswith("0x"):
            return int(addr_str, 16)
        return int(addr_str)
    raise ValueError(f"Expected [address], got '{token}'")


def assemble(source: str) -> tuple[list[int], dict[str, int], list[str]]:
    """
    Assemble source code into machine instructions.
    
    Returns:
        (instructions, labels, source_lines)
        - instructions: list of 32-bit encoded instruction words
        - labels: dict mapping label names to instruction indices
        - source_lines: cleaned source lines for display
    """
    lines = source.strip().split("\n")
    labels: dict[str, int] = {}
    instructions: list[int] = []
    source_lines: list[str] = []
    
    # First pass: find labels
    instruction_index = 0
    for line in lines:
        line = line.split(";")[0].strip()  # Remove comments
        if not line:
            continue
        if line.endswith(":"):
            label_name = line[:-1].strip()
            labels[label_name] = instruction_index
        else:
            instruction_index += 1

    # Second pass: assemble instructions
    instruction_index = 0
    line_num = 0
    for line in lines:
        line_num += 1
        original = line
        line = line.split(";")[0].strip()
        if not line:
            continue
        if line.endswith(":"):
            continue  # Skip label definitions

        try:
            instr = _assemble_line(line, labels, instruction_index, line_num)
            instructions.append(instr)
            source_lines.append(original.strip())
            instruction_index += 1
        except Exception as e:
            raise AssemblerError(line_num, f"Failed to assemble '{line}': {e}")

    return instructions, labels, source_lines


def _assemble_line(line: str, labels: dict, current_idx: int, line_num: int) -> int:
    """Assemble a single line into a 32-bit instruction."""
    # Tokenize: split on whitespace and commas, keeping brackets together
    parts = re.split(r'[,\s]+', line.strip())
    parts = [p for p in parts if p]  # Remove empty strings
    
    mnemonic = parts[0].upper()

    if mnemonic == "NOP":
        return encode_instruction(Opcode.NOP)

    elif mnemonic == "HALT":
        return encode_instruction(Opcode.HALT)

    elif mnemonic == "SEI":
        return encode_instruction(Opcode.SEI)

    elif mnemonic == "CLI":
        return encode_instruction(Opcode.CLI)

    elif mnemonic == "RET":
        return encode_instruction(Opcode.RET)

    elif mnemonic == "RETI":
        return encode_instruction(Opcode.RETI)

    elif mnemonic == "MOV":
        rd = _parse_register(parts[1])
        if parts[2].startswith("#"):
            imm = _parse_immediate(parts[2])
            if imm > 0xFFF:
                # Use MOV_IMM16 for values > 12 bits
                rs_field = (imm >> 12) & 0x0F
                imm_field = imm & 0xFFF
                return encode_instruction(Opcode.MOV_IMM16, rd=rd, rs=rs_field, imm=imm_field)
            return encode_instruction(Opcode.MOV_IMM, rd=rd, imm=imm)
        else:
            rs = _parse_register(parts[2])
            return encode_instruction(Opcode.MOV_REG, rd=rd, rs=rs)

    elif mnemonic == "LDR":
        rd = _parse_register(parts[1])
        addr_token = parts[2]
        # Reassemble bracketed expression if split
        if addr_token.startswith("[") and not addr_token.endswith("]"):
            for i in range(3, len(parts)):
                addr_token += parts[i]
                if parts[i].endswith("]"):
                    break
        if addr_token.startswith("[R") or addr_token.startswith("[r"):
            # LDR Rd, [Rs]
            reg_str = addr_token[1:-1]
            rs = _parse_register(reg_str)
            return encode_instruction(Opcode.LDR_REG, rd=rd, rs=rs)
        else:
            addr = _parse_address(addr_token)
            rs_field = (addr >> 12) & 0x0F
            imm_field = addr & 0xFFF
            return encode_instruction(Opcode.LDR, rd=rd, rs=rs_field, imm=imm_field)

    elif mnemonic == "STR":
        rs = _parse_register(parts[1])
        addr_token = parts[2]
        if addr_token.startswith("[") and not addr_token.endswith("]"):
            for i in range(3, len(parts)):
                addr_token += parts[i]
                if parts[i].endswith("]"):
                    break
        if addr_token.startswith("[R") or addr_token.startswith("[r"):
            reg_str = addr_token[1:-1]
            rd = _parse_register(reg_str)
            return encode_instruction(Opcode.STR_REG, rd=rd, rs=rs)
        else:
            addr = _parse_address(addr_token)
            rd_field = (addr >> 12) & 0x0F
            imm_field = addr & 0xFFF
            return encode_instruction(Opcode.STR, rd=rd_field, rs=rs, imm=imm_field)

    elif mnemonic == "ADD":
        rd = _parse_register(parts[1])
        rs = _parse_register(parts[2])
        if parts[3].startswith("#"):
            imm = _parse_immediate(parts[3])
            return encode_instruction(Opcode.ADD_IMM, rd=rd, rs=rs, imm=imm)
        else:
            rt = _parse_register(parts[3])
            return encode_instruction(Opcode.ADD, rd=rd, rs=rs, rt=rt)

    elif mnemonic == "SUB":
        rd = _parse_register(parts[1])
        rs = _parse_register(parts[2])
        if parts[3].startswith("#"):
            imm = _parse_immediate(parts[3])
            return encode_instruction(Opcode.SUB_IMM, rd=rd, rs=rs, imm=imm)
        else:
            rt = _parse_register(parts[3])
            return encode_instruction(Opcode.SUB, rd=rd, rs=rs, rt=rt)

    elif mnemonic == "MUL":
        rd = _parse_register(parts[1])
        rs = _parse_register(parts[2])
        rt = _parse_register(parts[3])
        return encode_instruction(Opcode.MUL, rd=rd, rs=rs, rt=rt)

    elif mnemonic in ("AND", "OR", "XOR"):
        opmap = {"AND": Opcode.AND, "OR": Opcode.OR, "XOR": Opcode.XOR}
        rd = _parse_register(parts[1])
        rs = _parse_register(parts[2])
        rt = _parse_register(parts[3])
        return encode_instruction(opmap[mnemonic], rd=rd, rs=rs, rt=rt)

    elif mnemonic == "NOT":
        rd = _parse_register(parts[1])
        rs = _parse_register(parts[2])
        return encode_instruction(Opcode.NOT, rd=rd, rs=rs)

    elif mnemonic in ("SHL", "SHR"):
        opmap = {"SHL": Opcode.SHL, "SHR": Opcode.SHR}
        rd = _parse_register(parts[1])
        rs = _parse_register(parts[2])
        imm = _parse_immediate(parts[3])
        return encode_instruction(opmap[mnemonic], rd=rd, rs=rs, imm=imm)

    elif mnemonic == "CMP":
        rs = _parse_register(parts[1])
        if parts[2].startswith("#"):
            imm = _parse_immediate(parts[2])
            return encode_instruction(Opcode.CMP_IMM, rs=rs, imm=imm)
        else:
            rt = _parse_register(parts[2])
            return encode_instruction(Opcode.CMP, rs=rs, rt=rt)

    elif mnemonic in ("BEQ", "BNE", "BGT", "BLT", "BGE", "BLE"):
        opmap = {
            "BEQ": Opcode.BEQ, "BNE": Opcode.BNE, "BGT": Opcode.BGT,
            "BLT": Opcode.BLT, "BGE": Opcode.BGE, "BLE": Opcode.BLE,
        }
        target = parts[1]
        if target in labels:
            offset = labels[target] - current_idx
            # Encode as 12-bit signed offset
            if offset < 0:
                offset = offset & 0xFFF
            return encode_instruction(opmap[mnemonic], imm=offset)
        else:
            # Try as numeric offset
            offset = int(target)
            if offset < 0:
                offset = offset & 0xFFF
            return encode_instruction(opmap[mnemonic], imm=offset)

    elif mnemonic == "JMP":
        target = parts[1]
        if target in labels:
            return encode_instruction(Opcode.JMP, imm=labels[target])
        else:
            return encode_instruction(Opcode.JMP, imm=int(target))

    elif mnemonic == "PUSH":
        rs = _parse_register(parts[1])
        return encode_instruction(Opcode.PUSH, rs=rs)

    elif mnemonic == "POP":
        rd = _parse_register(parts[1])
        return encode_instruction(Opcode.POP, rd=rd)

    elif mnemonic == "CALL":
        target = parts[1]
        if target in labels:
            return encode_instruction(Opcode.CALL, imm=labels[target])
        else:
            return encode_instruction(Opcode.CALL, imm=int(target))

    elif mnemonic == "TOGGLE":
        addr_token = parts[1]
        if addr_token.startswith("[") and not addr_token.endswith("]"):
            for i in range(2, len(parts)):
                addr_token += parts[i]
                if parts[i].endswith("]"):
                    break
        addr = _parse_address(addr_token)
        rd_field = (addr >> 12) & 0x0F
        imm_field = addr & 0xFFF
        return encode_instruction(Opcode.TOGGLE, rd=rd_field, imm=imm_field)

    else:
        raise ValueError(f"Unknown mnemonic: {mnemonic}")
