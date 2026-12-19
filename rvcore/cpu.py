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

    def elaborate(self, platform):
        m, bug = Module(), self.bug
        m.submodules.mem = mem = Memory(shape=32, depth=MEM_SIZE // 4, init=self.init)
        rport = mem.read_port()
        wport = mem.write_port(granularity=8)
        regs = Array(Signal(32, name=f"x{i}") for i in range(32))
        pc = self.pc
        insn = Signal(32)                 # the instruction word: straight from memory in EXEC, latched for LOAD
        insn_latch = Signal(32)
        load_addr = Signal(32)

        # ---- decode ---------------------------------------------------------------------------------
        opcode, rd, funct3, rs1, rs2, funct7 = insn[0:7], insn[7:12], insn[12:15], insn[15:20], insn[20:25], insn[25:32]
        a, b = Signal(32), Signal(32)
        m.d.comb += [a.eq(regs[rs1]), b.eq(regs[rs2])]
        imm_i, imm_s, imm_b, imm_j, imm_u = Signal(signed(32)), Signal(signed(32)), Signal(signed(32)), Signal(signed(32)), Signal(32)
        m.d.comb += [
            imm_i.eq(insn[20:32].as_signed()),
            imm_s.eq(Cat(insn[7:12], insn[25:32]).as_signed()),
            imm_j.eq(Cat(Const(0, 1), insn[21:31], insn[20], insn[12:20], insn[31]).as_signed()),
            imm_u.eq(Cat(Const(0, 12), insn[12:32])),
        ]
        branch_offset = Cat(Const(0, 1), insn[8:12], insn[25:31], insn[7], insn[31])
        m.d.comb += imm_b.eq(branch_offset.as_unsigned() if bug == "branch_imm_unsigned" else branch_offset.as_signed())

        is_lui, is_auipc, is_jal, is_jalr = opcode == 0x37, opcode == 0x17, opcode == 0x6F, opcode == 0x67
        is_branch, is_load, is_store, is_opimm, is_op = opcode == 0x63, opcode == 0x03, opcode == 0x23, opcode == 0x13, opcode == 0x33
        is_fence, is_system = opcode == 0x0F, opcode == 0x73

        # ---- arithmetic -----------------------------------------------------------------------------
        operand = Signal(32)              # second operand: register or immediate
        m.d.comb += operand.eq(Mux(is_op, b, imm_i.as_unsigned()))
        if bug == "andi_zero_ext":
            with m.If(is_opimm & (funct3 == 7)):
                m.d.comb += operand.eq(insn[20:32])
        shamt = operand[0:5]
        alt = Signal()                    # funct7 = 0100000: sub instead of add, arithmetic instead of logical shift
        m.d.comb += alt.eq(funct7 == 0x20)
        less_signed, less_unsigned = Signal(), Signal()
        m.d.comb += [less_signed.eq(a.as_signed() < operand.as_signed()), less_unsigned.eq(a < operand)]
        alu = Signal(32)
        with m.Switch(funct3):
            with m.Case(0):
                subtract = is_op & alt
                m.d.comb += alu.eq(Mux(subtract, a + operand if bug == "sub_as_add" else a - operand, a + operand))
            with m.Case(1):
                m.d.comb += alu.eq(a << shamt)
            with m.Case(2):
                m.d.comb += alu.eq(less_unsigned if bug == "slt_unsigned" else less_signed)
            with m.Case(3):
                m.d.comb += alu.eq(less_signed if bug == "sltu_signed" else less_unsigned)
            with m.Case(4):
                m.d.comb += alu.eq(a ^ operand)
            with m.Case(5):
                arithmetic = (a >> shamt) if bug == "sra_logical" else (a.as_signed() >> shamt)
                m.d.comb += alu.eq(Mux(alt, arithmetic, a >> shamt))
            with m.Case(6):
                m.d.comb += alu.eq(a | operand)
            with m.Case(7):
                m.d.comb += alu.eq(a & operand)

        # ---- branches -------------------------------------------------------------------------------
        b_less_signed, b_less_unsigned = a.as_signed() < b.as_signed(), a < b
        taken = Signal()
        with m.Switch(funct3):
            with m.Case(0):
                m.d.comb += taken.eq(a == b)
            with m.Case(1):
                m.d.comb += taken.eq(a != b)
            with m.Case(4):
                m.d.comb += taken.eq(b_less_signed)
            with m.Case(5):
                m.d.comb += taken.eq((a.as_signed() > b.as_signed()) if bug == "bge_as_bgt" else ~b_less_signed)
            with m.Case(6):
                m.d.comb += taken.eq(b_less_signed if bug == "bltu_signed" else b_less_unsigned)
            with m.Case(7):
                m.d.comb += taken.eq(~b_less_unsigned)

        # ---- which encodings are legal ----------------------------------------------------------------
        shift_ok = Mux(funct3 == 1, funct7 == 0, Mux(funct3 == 5, (funct7 == 0) | (funct7 == 0x20), 1))
        op_ok = (funct7 == 0) | ((funct7 == 0x20) & ((funct3 == 0) | (funct3 == 5)))
        load_ok = (funct3 == 0) | (funct3 == 1) | (funct3 == 2) | (funct3 == 4) | (funct3 == 5)
        legal = Signal()
        m.d.comb += legal.eq(is_lui | is_auipc | is_jal | (is_jalr & (funct3 == 0)) | (is_branch & (funct3 != 2) & (funct3 != 3)) | (is_load & load_ok)
                             | (is_store & (funct3 <= 2)) | (is_opimm & shift_ok) | (is_op & op_ok) | is_fence)
        is_halt = is_system & ((insn == 0x00000073) | (insn == 0x00100073))

        # ---- memory access ----------------------------------------------------------------------------
        addr = Signal(32)
        m.d.comb += addr.eq(a + Mux(is_store, imm_s, imm_i).as_unsigned())
        size = Signal(3)                  # 1, 2 or 4 bytes
        m.d.comb += size.eq(Mux(funct3[0:2] == 0, 1, Mux(funct3[0:2] == 1, 2, 4)))
        misaligned = ((size == 2) & addr[0]) | ((size == 4) & (addr[0:2] != 0))
        out_of_range = addr > (MEM_SIZE - size)

        # ---- jumps ------------------------------------------------------------------------------------
        jalr_target = Signal(32)
        m.d.comb += jalr_target.eq((a + imm_i.as_unsigned()) if bug == "jalr_keep_bit0" else ((a + imm_i.as_unsigned()) & 0xFFFFFFFE))
        target = Signal(32)
        m.d.comb += target.eq(Mux(is_jal, pc + imm_j.as_unsigned(), Mux(is_jalr, jalr_target, pc + imm_b.as_unsigned())))
        jumps = is_jal | is_jalr | (is_branch & taken)

        def write_register(value):
            if bug == "x0_writable":
                m.d.sync += regs[rd].eq(value)
                m.d.comb += [self.retire_rd.eq(rd), self.retire_rd_value.eq(value)]
            else:
                with m.If(rd != 0):
                    m.d.sync += regs[rd].eq(value)
                    m.d.comb += [self.retire_rd.eq(rd), self.retire_rd_value.eq(value)]

        def stop(cause):
            m.d.sync += self.cause.eq(cause)
            m.next = "HALT"

        m.d.comb += [rport.addr.eq(pc[2:16]), rport.en.eq(1), insn.eq(rport.data), self.retire_pc.eq(pc), self.retire_insn.eq(insn)]

        with m.FSM():
            with m.State("FETCH"):
                with m.If(pc > MEM_SIZE - 4):
                    stop(4)
                with m.Else():
                    m.next = "EXEC"

            with m.State("EXEC"):
                m.d.sync += insn_latch.eq(insn)
                with m.If(is_halt):
                    stop(0)
                with m.Elif(~legal):
                    stop(1)
                with m.Elif(jumps & (target[0:2] != 0)):
                    stop(3)
                with m.Elif((is_load | is_store) & misaligned):
                    stop(2)
                with m.Elif((is_load | is_store) & out_of_range):
                    stop(4)
                with m.Elif(is_load):
                    m.d.comb += rport.addr.eq(addr[2:16])
                    m.d.sync += load_addr.eq(addr)
                    m.next = "LOAD"
                with m.Else():
                    m.d.comb += self.retire_valid.eq(1)
                    m.d.sync += pc.eq(Mux(jumps, target, pc + 4))
                    m.next = "FETCH"
                    with m.If(is_store):
                        lane = addr[0:2]
                        if bug == "sh_wrong_lane":
                            lane = Mux(size == 2, 0, addr[0:2])
                        mask = Mux(size == 1, 0b0001, Mux(size == 2, 0b0011, 0b1111))
                        if bug == "sb_writes_word":
                            mask = Mux(size == 1, 0b1111, mask)
                        stored = Mux(size == 1, b[0:8], Mux(size == 2, b[0:16], b))
                        m.d.comb += [wport.addr.eq(addr[2:16]), wport.data.eq(b << (lane * 8)), wport.en.eq(mask << lane),
                                     self.retire_store_size.eq(size), self.retire_store_addr.eq(addr), self.retire_store_data.eq(stored)]
                    with m.Elif(is_lui):
                        write_register(imm_u)
                    with m.Elif(is_auipc):
                        write_register(imm_u if bug == "auipc_as_lui" else pc + imm_u)
                    with m.Elif(is_jal):
                        write_register(pc if bug == "jal_link_pc" else pc + 4)
                    with m.Elif(is_jalr):
                        write_register(pc + 4)
                    with m.Elif(is_opimm | is_op):
                        write_register(alu)

            with m.State("LOAD"):
                m.d.comb += [insn.eq(insn_latch), rport.addr.eq(load_addr[2:16])]
                shifted = Signal(32)
                m.d.comb += shifted.eq(rport.data >> (load_addr[0:2] * 8))
                value = Signal(32)
                with m.Switch(funct3):
                    with m.Case(0):
                        m.d.comb += value.eq(shifted[0:8] if bug == "lb_no_sign" else shifted[0:8].as_signed())
                    with m.Case(1):
                        m.d.comb += value.eq(shifted[0:16] if bug == "lh_no_sign" else shifted[0:16].as_signed())
                    with m.Case(4):
                        m.d.comb += value.eq(shifted[0:8])
                    with m.Case(5):
                        m.d.comb += value.eq(shifted[0:16])
                    with m.Default():
                        m.d.comb += value.eq(shifted)
                m.d.comb += self.retire_valid.eq(1)
                write_register(value)
                m.d.sync += pc.eq(pc + 4)
                m.next = "FETCH"

            with m.State("HALT"):
                m.d.comb += self.halted.eq(1)
        return m
