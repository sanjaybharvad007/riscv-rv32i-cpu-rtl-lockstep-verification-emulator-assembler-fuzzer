# What is implemented

All 37 computational instructions of RV32I, plus `ecall`, `ebreak` and `fence`.

| Group | Instructions |
|---|---|
| Upper immediates | `lui`, `auipc` |
| Jumps | `jal`, `jalr` |
| Branches | `beq`, `bne`, `blt`, `bge`, `bltu`, `bgeu` |
| Loads | `lb`, `lh`, `lw`, `lbu`, `lhu` |
| Stores | `sb`, `sh`, `sw` |
| Register-immediate | `addi`, `slti`, `sltiu`, `xori`, `ori`, `andi`, `slli`, `srli`, `srai` |
| Register-register | `add`, `sub`, `sll`, `slt`, `sltu`, `xor`, `srl`, `sra`, `or`, `and` |
| Other | `fence` (does nothing), `ecall` and `ebreak` (stop the machine) |

## Where this machine differs from a full RISC-V system

* There are no control and status registers and no privileged instructions; every `SYSTEM` encoding other
  than `ecall` and `ebreak` is an illegal instruction.
* Exceptions stop the machine instead of jumping to a handler.
* Misaligned loads and stores trap (the specification allows this or allows emulating them).
* Memory is 64 KiB with no devices.

## Assembler syntax

```
label:  mnemonic operand, operand, operand   # comment
```

Registers: `x0` to `x31`, or `zero ra sp gp tp t0-t6 s0-s11 a0-a7 fp`. Numbers: decimal, `0x` hex, `0b`
binary, with an optional minus sign. Memory operands: `offset(register)`.

| Pseudo-instruction | Becomes |
|---|---|
| `nop` | `addi x0, x0, 0` |
| `li rd, value` | `addi` if the value fits in 12 signed bits, else `lui` + `addi` |
| `la rd, label` | `lui` + `addi` (always two instructions) |
| `mv rd, rs` | `addi rd, rs, 0` |
| `not rd, rs` | `xori rd, rs, -1` |
| `neg rd, rs` | `sub rd, x0, rs` |
| `seqz rd, rs` / `snez rd, rs` | `sltiu rd, rs, 1` / `sltu rd, x0, rs` |
| `beqz rs, target` / `bnez rs, target` | `beq rs, x0, target` / `bne rs, x0, target` |
| `bgt`, `ble`, `bgtu`, `bleu` | `blt`, `bge`, `bltu`, `bgeu` with the operands swapped |
| `j target` / `jr rs` / `ret` | `jal x0, target` / `jalr x0, 0(rs)` / `jalr x0, 0(x1)` |
| `call target` | `jal x1, target` |

Directives: `.word v, ...` (32-bit values or labels), `.space n` (n zero bytes), `.align n` (pad with zeros
to a multiple of n, a power of two).
