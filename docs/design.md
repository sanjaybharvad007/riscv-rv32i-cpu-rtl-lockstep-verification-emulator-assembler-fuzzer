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
