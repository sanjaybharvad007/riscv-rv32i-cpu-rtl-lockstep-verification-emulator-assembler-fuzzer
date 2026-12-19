/* rvemu: a reference model of the RV32I base integer instruction set.
 *
 * This is the "golden model": small enough to check against the specification by reading it, and the thing
 * the hardware design is compared with, instruction by instruction.
 *
 *   rvemu program.bin [-t] [-n max_instructions] [-r]
 *     -t  print one line per retired instruction (the trace format is described in docs/trace-format.md)
 *     -n  stop after this many instructions (default 1,000,000)
 *     -r  print the 32 registers at the end
 *
 * Machine: 64 KiB of memory at address 0, program loaded at 0, execution starts at 0, all registers 0.
 * ecall and ebreak stop the machine (cause 0). Anything the machine cannot do is a trap that stops it:
 *   1 illegal instruction   2 misaligned load or store   3 jump or taken branch to a misaligned address
 *   4 access outside memory (data or instruction fetch)
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MEM_SIZE 0x10000u

typedef struct {
    uint32_t x[32];
    uint32_t pc;
    uint8_t mem[MEM_SIZE];
} Machine;

typedef struct {
    int halted;          /* 1 once the machine has stopped */
    int cause;           /* 0 ecall/ebreak, 1..4 trap */
    uint32_t insn;
    int rd;              /* 0 if the instruction writes no register (or writes x0) */
    uint32_t rd_value;
    int store_size;      /* 0, 1, 2 or 4 */
    uint32_t store_addr, store_data;
} Step;

static uint32_t load32(const Machine *m, uint32_t a) {
    return (uint32_t)m->mem[a] | (uint32_t)m->mem[a + 1] << 8 | (uint32_t)m->mem[a + 2] << 16 | (uint32_t)m->mem[a + 3] << 24;
}

static int32_t sext(uint32_t value, int bits) { return (int32_t)(value << (32 - bits)) >> (32 - bits); }

static Step trap(int cause) {
    Step s;
    memset(&s, 0, sizeof s);
    s.halted = 1;
    s.cause = cause;
    return s;
}

/* Execute one instruction. On a trap the machine state is left unchanged. */
static Step step(Machine *m) {
    Step s;
    memset(&s, 0, sizeof s);
    if (m->pc > MEM_SIZE - 4) return trap(4);
    uint32_t insn = load32(m, m->pc);
    s.insn = insn;
    uint32_t opcode = insn & 0x7f, rd = (insn >> 7) & 31, funct3 = (insn >> 12) & 7, rs1 = (insn >> 15) & 31, rs2 = (insn >> 20) & 31, funct7 = insn >> 25;
    uint32_t a = m->x[rs1], b = m->x[rs2];
    int32_t imm_i = sext(insn >> 20, 12);
    int32_t imm_s = sext((insn >> 25) << 5 | ((insn >> 7) & 31), 12);
    int32_t imm_b = sext((insn >> 31) << 12 | ((insn >> 7) & 1) << 11 | ((insn >> 25) & 63) << 5 | ((insn >> 8) & 15) << 1, 13);
    int32_t imm_j = sext((insn >> 31) << 20 | ((insn >> 12) & 255) << 12 | ((insn >> 20) & 1) << 11 | ((insn >> 21) & 1023) << 1, 21);
    uint32_t imm_u = insn & 0xfffff000u;
    uint32_t next = m->pc + 4, result = 0;
    int writes = 0;

    switch (opcode) {
    case 0x37: result = imm_u; writes = 1; break;                                   /* lui */
    case 0x17: result = m->pc + imm_u; writes = 1; break;                           /* auipc */
    case 0x6f:                                                                      /* jal */
        next = m->pc + (uint32_t)imm_j;
        if (next & 3) return trap(3);
        result = m->pc + 4; writes = 1;
        break;
    case 0x67:                                                                      /* jalr */
        if (funct3 != 0) return trap(1);
        next = (a + (uint32_t)imm_i) & ~1u;
        if (next & 3) return trap(3);
        result = m->pc + 4; writes = 1;
        break;
    case 0x63: {                                                                    /* branches */
        int taken;
        switch (funct3) {
        case 0: taken = a == b; break;
        case 1: taken = a != b; break;
        case 4: taken = (int32_t)a < (int32_t)b; break;
        case 5: taken = (int32_t)a >= (int32_t)b; break;
        case 6: taken = a < b; break;
        case 7: taken = a >= b; break;
        default: return trap(1);
        }
        if (taken) {
            next = m->pc + (uint32_t)imm_b;
            if (next & 3) return trap(3);
        }
        break;
    }
    case 0x03: {                                                                    /* loads */
        uint32_t addr = a + (uint32_t)imm_i;
        uint32_t size = funct3 == 0 || funct3 == 4 ? 1 : funct3 == 1 || funct3 == 5 ? 2 : funct3 == 2 ? 4 : 0;
        if (size == 0) return trap(1);
        if (addr & (size - 1)) return trap(2);
        if (addr > MEM_SIZE - size) return trap(4);
        uint32_t raw = (uint32_t)m->mem[addr];
        if (size >= 2) raw |= (uint32_t)m->mem[addr + 1] << 8;
        if (size == 4) raw |= (uint32_t)m->mem[addr + 2] << 16 | (uint32_t)m->mem[addr + 3] << 24;
        result = funct3 == 0 ? (uint32_t)sext(raw, 8) : funct3 == 1 ? (uint32_t)sext(raw, 16) : raw;
        writes = 1;
        break;
    }
    case 0x23: {                                                                    /* stores */
        uint32_t addr = a + (uint32_t)imm_s;
        uint32_t size = funct3 == 0 ? 1 : funct3 == 1 ? 2 : funct3 == 2 ? 4 : 0;
        if (size == 0) return trap(1);
        if (addr & (size - 1)) return trap(2);
        if (addr > MEM_SIZE - size) return trap(4);
        for (uint32_t i = 0; i < size; i++) m->mem[addr + i] = (uint8_t)(b >> (8 * i));
        s.store_size = (int)size;
        s.store_addr = addr;
        s.store_data = size == 4 ? b : b & ((1u << (8 * size)) - 1);
        break;
    }
    case 0x13: {                                                                    /* register-immediate */
        uint32_t shamt = rs2;
        switch (funct3) {
        case 0: result = a + (uint32_t)imm_i; break;
        case 2: result = (int32_t)a < imm_i; break;
        case 3: result = a < (uint32_t)imm_i; break;
        case 4: result = a ^ (uint32_t)imm_i; break;
        case 6: result = a | (uint32_t)imm_i; break;
        case 7: result = a & (uint32_t)imm_i; break;
        case 1:
            if (funct7 != 0) return trap(1);
            result = a << shamt;
            break;
        default: /* 5 */
            if (funct7 == 0) result = a >> shamt;
            else if (funct7 == 0x20) result = (uint32_t)((int32_t)a >> shamt);
            else return trap(1);
        }
        writes = 1;
        break;
    }
    case 0x33: {                                                                    /* register-register */
        uint32_t shamt = b & 31;
        if (funct7 == 0) {
            switch (funct3) {
            case 0: result = a + b; break;
            case 1: result = a << shamt; break;
            case 2: result = (int32_t)a < (int32_t)b; break;
            case 3: result = a < b; break;
            case 4: result = a ^ b; break;
            case 5: result = a >> shamt; break;
            case 6: result = a | b; break;
            default: result = a & b;
            }
        } else if (funct7 == 0x20 && funct3 == 0) result = a - b;
        else if (funct7 == 0x20 && funct3 == 5) result = (uint32_t)((int32_t)a >> shamt);
        else return trap(1);
        writes = 1;
        break;
    }
    case 0x0f: break;                                                               /* fence: nothing to do on one core */
    case 0x73:                                                                      /* ecall, ebreak */
        if (insn == 0x00000073u || insn == 0x00100073u) {
            s.halted = 1;
            s.cause = 0;
            return s;
        }
        return trap(1);
    default: return trap(1);
    }
    if (writes && rd != 0) {
        m->x[rd] = result;
        s.rd = (int)rd;
        s.rd_value = result;
    }
    m->pc = next;
    return s;
}

int main(int argc, char **argv) {
    const char *path = NULL;
    int trace = 0, dump = 0;
    long limit = 1000000;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-t")) trace = 1;
        else if (!strcmp(argv[i], "-r")) dump = 1;
        else if (!strcmp(argv[i], "-n") && i + 1 < argc) limit = atol(argv[++i]);
        else if (argv[i][0] != '-' && !path) path = argv[i];
        else {
            fprintf(stderr, "usage: rvemu program.bin [-t] [-n max_instructions] [-r]\n");
            return 2;
        }
    }
    if (!path) {
        fprintf(stderr, "usage: rvemu program.bin [-t] [-n max_instructions] [-r]\n");
        return 2;
    }
    static Machine m;
    FILE *f = fopen(path, "rb");
    if (!f) {
        fprintf(stderr, "rvemu: cannot open %s\n", path);
        return 2;
    }
    size_t n = fread(m.mem, 1, MEM_SIZE, f);
    int too_big = fgetc(f) != EOF;
    fclose(f);
    if (too_big) {
        fprintf(stderr, "rvemu: %s is larger than the %u bytes of memory\n", path, MEM_SIZE);
        return 2;
    }
    (void)n;
    static char buffer[1 << 16];
    setvbuf(stdout, buffer, _IOFBF, sizeof buffer);
    long executed = 0;
    for (;;) {
        if (executed >= limit) {
            printf("limit %08x %ld\n", m.pc, executed);
            break;
        }
        uint32_t pc = m.pc;
        Step s = step(&m);
        if (s.halted) {
            printf("halt %d %08x %ld\n", s.cause, pc, executed);
            break;
        }
        executed++;
        if (trace) printf("%08x %08x %02d %08x %d %08x %08x\n", pc, s.insn, s.rd, s.rd_value, s.store_size, s.store_addr, s.store_data);
    }
    if (dump)
        for (int i = 0; i < 32; i++) printf("x%d %08x\n", i, m.x[i]);
    return 0;
}
