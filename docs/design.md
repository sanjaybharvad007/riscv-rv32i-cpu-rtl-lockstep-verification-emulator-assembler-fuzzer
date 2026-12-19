# Design notes

## Why multi-cycle

A single-cycle processor needs a memory that answers in the same cycle it is asked, which block memories
on FPGAs do not do. A pipeline is faster but adds hazards and forwarding, each a place for a subtle bug.
The multi-cycle design is the simplest one that uses a realistic synchronous memory, and its control is a
four-state machine that can be read in one screen.

## The retire port

Signals valid in the cycle an instruction completes:

| Signal | Meaning |
|---|---|
| `retire_valid` | an instruction completes this cycle |
| `retire_pc`, `retire_insn` | its address and instruction word |
| `retire_rd`, `retire_rd_value` | the register it writes and the value; both 0 if it writes none or writes `x0` |
| `retire_store_size`, `retire_store_addr`, `retire_store_data` | 0 if it stores nothing; else 1, 2 or 4 bytes, where, and the value truncated to the size |

An instruction that traps does not retire. The core goes to `HALT` with `cause` set and the program counter
still pointing at the instruction.

The port costs almost nothing in hardware (the signals exist anyway) and turns verification from "does the
final state look right" into "was every step right".

## Order of checks in the execute state

When several things are wrong with one instruction, both models must report the same one. The order, in
both `rvcore/cpu.py` and `emulator/rvemu.c`:

1. `ecall` / `ebreak`: halt with cause 0
2. not a legal encoding: cause 1
3. a jump, or a branch that is taken, to a target that is not a multiple of 4: cause 3
4. a load or store whose address is not aligned for its size: cause 2
5. a load or store that does not fit in memory: cause 4

and, before any of these, a program counter outside memory: cause 4. A branch that is not taken never
traps, whatever its target. The fetch check happens at the start of the *next* instruction, so a jump to a
valid-looking but out-of-range address retires normally and the trap is reported at the new address.
