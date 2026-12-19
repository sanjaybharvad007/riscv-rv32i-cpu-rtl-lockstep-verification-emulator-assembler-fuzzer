"""The processor, in Amaranth (a hardware description language embedded in Python).

A multi-cycle design: every instruction takes two clock cycles (fetch, execute), loads take three.

    FETCH    put the program counter on the memory address lines
    EXEC     the instruction is on the memory data lines: decode it, compute, write the register or the
             memory, choose the next program counter. A load puts its address on the memory instead.
    LOAD     the loaded word is on the data lines: pick the byte or half, extend it, write the register
    HALT     reached by ecall, ebreak or a trap; stays there

The core has a "retire" port: in the cycle an instruction completes, it shows what the instruction did
(program counter, instruction word, register written, memory written). Verification compares that port,
instruction by instruction, with the reference emulator. The idea is the one behind the RISC-V Formal
Interface (RVFI).

`bug` plants one known mistake in the hardware (see BUGS). It exists to measure whether the verification
would have caught that mistake.
"""
from amaranth import Array, Cat, Const, Elaboratable, Module, Mux, Signal, signed
from amaranth.lib.memory import Memory

from . import MEM_SIZE

BUGS = {
    "slt_unsigned": "slt and slti compare as unsigned numbers",
    "sltu_signed": "sltu and sltiu compare as signed numbers",
    "sra_logical": "sra and srai shift in zeros instead of the sign bit",
    "sub_as_add": "sub adds",
    "bge_as_bgt": "bge is not taken when the operands are equal",
    "bltu_signed": "bltu compares as signed numbers",
    "lb_no_sign": "lb does not sign-extend the byte",
    "lh_no_sign": "lh does not sign-extend the half word",
    "jalr_keep_bit0": "jalr does not clear bit 0 of the target",
    "x0_writable": "writes to register x0 are kept",
    "auipc_as_lui": "auipc forgets to add the program counter",
    "jal_link_pc": "jal saves its own address instead of the address of the next instruction",
    "sb_writes_word": "sb writes all four bytes of the word",
    "sh_wrong_lane": "sh to the upper half of a word writes the lower half",
    "andi_zero_ext": "andi zero-extends its immediate",
    "branch_imm_unsigned": "branch offsets are not sign-extended, so backward branches go forward",
}


class CPU(Elaboratable):
    def __init__(self, program: bytes = b"", bug: str = None):
        if bug is not None and bug not in BUGS:
            raise ValueError(f"unknown bug {bug!r}")
        if len(program) > MEM_SIZE:
            raise ValueError("program larger than memory")
        padded = program + b"\x00" * (-len(program) % 4)
        self.init = [int.from_bytes(padded[i:i + 4], "little") for i in range(0, len(padded), 4)]
        self.bug = bug
        # the retire port
        self.retire_valid = Signal()
        self.retire_pc = Signal(32)
        self.retire_insn = Signal(32)
        self.retire_rd = Signal(5)
        self.retire_rd_value = Signal(32)
        self.retire_store_size = Signal(3)
        self.retire_store_addr = Signal(32)
        self.retire_store_data = Signal(32)
        # status
        self.halted = Signal()
        self.cause = Signal(3)
        self.pc = Signal(32)

    def ports(self):
        return [self.retire_valid, self.retire_pc, self.retire_insn, self.retire_rd, self.retire_rd_value, self.retire_store_size,
                self.retire_store_addr, self.retire_store_data, self.halted, self.cause, self.pc]
