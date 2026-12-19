# RISC-V RV32I Processor at Register-Transfer Level with Lockstep Verification: C Reference Emulator, Rust Assembler, Go Program Fuzzer, Mutation-Tested

A small processor designed as hardware, and the toolchain needed to trust it. The processor is the easy
part. The project is about the question that takes most of the effort in real chip design: **how do you
know the hardware is right, and how do you know your tests would have noticed if it were wrong?**

The answer here has three parts, each measured:

1. A **reference model** in C, simple enough to check against the specification by reading it.
2. **Lockstep comparison**: every instruction the hardware completes is compared with what the reference
   model did, on hand-written programs and on random programs from a generator.
3. **Mutation testing of the verification itself**: sixteen realistic bugs are planted in the hardware, one
   at a time, to see which tests catch each one.

| Part | Language | What it is |
|---|---|---|
| Processor | Python with Amaranth (hardware description) | RV32I, multi-cycle, with a retire port; emits Verilog |
| Reference model | C | instruction-set emulator with tracing |
| Assembler | Rust | two-pass, labels, pseudo-instructions, data directives |
| Program generator | Go | random programs that are guaranteed to stop |
| Disassembler | TypeScript | output the assembler turns back into the same bytes |
| Test programs | RISC-V assembly | sort, recursion, sieve and five more, each with a known answer |
| Coverage | SQL (DuckDB) | decodes traces with bit operations and reports what was exercised |
| Build | Make, Bash | one entry point |

Every number below was measured by running the code in this repository. What could **not** be run where
this was built is listed under [What was not run](#what-was-not-run): no Verilog simulator, no synthesis
to gates, no FPGA.

## Results in one table

| Question | Measured answer |
|---|---|
| Does the hardware match the reference model? | On all 8 hand-written programs and 500 random programs: 196,776 random instructions compared one by one, 0 differences. |
| Does it match when things go wrong on purpose? | Yes. 220 of 250 trap-seeded programs ended in a trap (112 illegal instruction, 108 misaligned access); both sides stopped at the same instruction for the same reason every time. |
| Would the tests notice a broken design? | All 16 planted bugs are caught. The hand-written programs catch 11, random programs catch 15, and each catches something the other misses. |
| What do random programs miss? | A bug in backward branches, in all five campaigns: the generator only branches forward so that programs always stop. One hand-written loop finds it. |
| What do hand-written programs miss? | Five bugs (unsigned branch, `auipc`, `jalr` bit 0, `andi` sign extension, half-word store lane). They never execute 7 of the 37 instructions. |
| How quickly do random programs find a bug? | Median 86 to 502 instructions for the eleven easy ones; 2,400 to 6,400 for four that need a specific byte or half-word pattern in memory. |
| Do two independent tools agree on the instruction encoding? | 200 random programs (137,603 words) disassembled in TypeScript and re-assembled in Rust: 200 identical. |
| Did building the tools find bugs in the tools? | Yes, in the generator: its first version produced programs that looped forever, and the fix produced a jump that targeted itself. |
| How fast are the two models? | Reference model 227 million instructions per second; simulated hardware 4,500. A factor of 50,000. |
| How big is the design? | 1,125 flip-flop bits and 1,595 word-level cells before optimisation, plus 64 KiB of memory; 2.09 clock cycles per instruction. |
