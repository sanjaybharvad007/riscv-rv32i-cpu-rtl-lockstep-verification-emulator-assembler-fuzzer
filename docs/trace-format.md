# Trace format

Printed by `rvemu -t` and by `rvcore.sim.run`, identically.

## One line per retired instruction

```
00000008 10202023 00 00000000 4 00000100 00000002
```

| Field | Format | Meaning |
|---|---|---|
| 1 | 8 hex digits | address of the instruction |
| 2 | 8 hex digits | the instruction word |
| 3 | 2 decimal digits | register written, `00` if none (a write to `x0` counts as none) |
| 4 | 8 hex digits | value written, `00000000` if none |
| 5 | 1 decimal digit | bytes stored to memory: 0, 1, 2 or 4 |
| 6 | 8 hex digits | store address, `00000000` if none |
| 7 | 8 hex digits | value stored, truncated to the size |

Loads appear as register writes. Branches and jumps show their effect in the address of the next line.
