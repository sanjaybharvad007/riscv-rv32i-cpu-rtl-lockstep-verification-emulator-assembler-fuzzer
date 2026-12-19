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
