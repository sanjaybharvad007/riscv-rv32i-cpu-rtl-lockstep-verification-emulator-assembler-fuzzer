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

## Contents

1. [The machine](#the-machine)
2. [Technologies](#technologies)
3. [Quick start](#quick-start)
4. [How it is verified](#how-it-is-verified)
5. [Findings](#findings)
6. [Results](#results)
7. [What did not work](#what-did-not-work)
8. [Limitations](#limitations)
9. [What was not run](#what-was-not-run)
10. [Reproducing](#reproducing)
11. [Repository layout](#repository-layout)
12. [Testing](#testing)
13. [References](#references)

## The machine

RV32I is the base integer instruction set of RISC-V: 37 instructions for arithmetic, logic, shifts,
comparisons, loads, stores, branches and jumps, plus `ecall`, `ebreak` and `fence`. The machine here has
32 registers of 32 bits (`x0` is always zero), 64 KiB of memory at address 0, and starts executing at 0.

`ecall` and `ebreak` stop the machine. Anything it cannot do also stops it, with a cause:

| Cause | Meaning |
|---|---|
| 0 | `ecall` or `ebreak` |
| 1 | illegal instruction |
| 2 | misaligned load or store |
| 3 | jump or taken branch to an address that is not a multiple of 4 |
| 4 | access outside memory, for data or for fetching an instruction |

The hardware (`rvcore/cpu.py`) is a multi-cycle design. Every instruction takes two clock cycles: one to
put the program counter on the memory's address lines, one to decode the instruction that comes back and
act on it. A load needs a third cycle for its data.

```
          ┌─────────┐   insn    ┌───────────────────────────┐
   pc ───►│ memory  ├──────────►│ decode · ALU · branch     │──► register file (32 x 32)
          │ 16K x 32│◄──────────┤ address · legality checks │──► next pc
          └─────────┘  store    └────────────┬──────────────┘
                                             ▼
                                        retire port: pc, instruction, register written, memory written
```

The **retire port** is what makes the design verifiable. In the cycle an instruction completes, the core
shows what that instruction did. This is the idea behind the RISC-V Formal Interface used by real cores.

## Technologies

Run and tested here:

| Technology | Role |
|---|---|
| Python 3 | hardware description, simulation harness, experiments |
| Amaranth | the hardware description language and its cycle-accurate simulator |
| Yosys (bundled with amaranth-yosys) | emits Verilog; parses it back; netlist for the design statistics |
| C (gcc) | reference emulator |
| Rust (cargo, standard library only) | assembler |
| Go (standard library only) | random program generator |
| TypeScript on Node.js 22 | disassembler; type-checked with `tsc` |
| RISC-V assembly | eight test programs |
| SQL on DuckDB | coverage from traces |
| pytest + Hypothesis | 124 Python tests, including property tests across tools |
| `cargo test`, `go test`, `node:test` | 9 + 6 + 7 tests |
| Make, Bash | build and demo |
| Matplotlib | figures |

Generated, parsed back, but never simulated: Verilog. Written but not run: GitHub Actions.

## Quick start

Needs gcc, Rust, Go, Python 3.10+ and (for the disassembler) Node 22.18+.

```bash
pip install -r requirements.txt
make build              # emulator, assembler, generator, and the test programs
make test               # all four test suites
bash scripts/demo.sh    # run a program on both models, then plant a bug and watch it get caught
```

By hand:

```bash
build/rvasm programs/fib.s -o fib.bin          # assemble (Rust)
build/rvemu fib.bin -t -r                      # run on the reference model with a trace (C)
node disassembler/src/cli.ts fib.bin           # disassemble (TypeScript)
build/rvfuzz -seed 1 -n 500 -o random.bin      # a random program (Go)
make verilog                                   # write rtl/cpu.v from the Amaranth source
```

```python
from rvcore import lockstep, tools
program = tools.assemble(open("programs/sort.s").read())
print(lockstep.compare(program))                              # hardware against reference model
bad = lockstep.compare(program, bug="bge_as_bgt")             # the same with a planted bug
print(lockstep.describe(bad["first_difference"]))
```

## How it is verified

### The reference model

`emulator/rvemu.c` is about 240 lines with one `switch` on the opcode. It is tested on its own first: every
program's known answer, 15 arithmetic corner cases, 14 trap cases, sign extension of loads, truncation of
stores, self-modifying code.

### Lockstep comparison

Both models print one line per completed instruction in the same format:

```
00000008 10202023 00 00000000 4 00000100 00000002
   pc      insn   rd  value   store size, address, data
```

and a final line saying how they stopped. The two outputs are compared as text. The first differing line is
the first instruction the hardware got wrong, and `lockstep.describe` turns it into a sentence:

```
instruction 1 at pc 00000004 (4030d113): value: reference fffffff8, hardware 1ffffff8
```

### Random programs that stop

A stream of random bits is a poor test: most words are illegal and the rest jump into nowhere.
`fuzzer/gen.go` generates programs that are random in what matters (instruction, registers, values) and
constrained so that they run to the end: branches and jumps go forward by at most 8 instructions, memory
accesses go through a base register pointing at a data area, and two registers are reserved. Registers
start from edge values (0, -1, 0x80000000, 0x7fffffff) as often as from random ones.

With `-traps`, a small fraction of instructions break a rule on purpose.

### Mutation testing

`CPU(program, bug="...")` builds the hardware with one named mistake. Each is a mistake that is easy to
make in a real design: comparing signed numbers as unsigned, forgetting a sign extension, an off-by-one in
a comparison, writing the wrong byte lanes. If the tests pass a mutated design, the tests have a hole.

### Two tools for one fact

The assembler (Rust) and the disassembler (TypeScript) each encode the instruction formats independently.
Disassembling a program and assembling the result must give back the same bytes. The generator (Go) and
the emulator (C) hold two more copies of the formats. Four implementations in four languages agreeing is
stronger evidence than any one of them passing its own tests.

## Findings

1. **The hardware matched the reference model on everything tried.** 5,962 instructions of hand-written
   programs and 196,776 of random programs, including 220 runs that end in a trap. This is evidence, not
   proof: see finding 3 for what the same tests cannot see.
2. **Random and hand-written tests are complementary, and the numbers say how.** Hand-written programs
   catch 11 of 16 planted bugs; random programs catch 15; only together do they catch all 16.
3. **A test generator's safety rule is also its blind spot.** Branches in generated programs only go
   forward, which is what guarantees they stop. A bug that breaks only backward branches survived all five
   random campaigns (about 30,000 instructions each). The hand-written sort program found it at its
   82nd instruction.
4. **Hand-written programs miss what their author did not think of.** The eight programs never execute
   `auipc`, `bgeu`, `ori`, `sll`, `srl`, `sra` or `and`, and they miss five planted bugs. They were written
   to compute things, not to cover the instruction set.
5. **Coverage does not predict detection.** The hand-written programs execute `bltu` (in gcd) and `andi`
   (in mul), yet miss the bugs planted in both, because the values involved never make the wrong and right
   answers differ. Executing an instruction is necessary for catching a bug in it, not sufficient.
6. **Some bugs need rare data, not rare instructions.** Eleven bugs are found within a few hundred random
   instructions (the first 75 of each program only set up registers). The four memory bugs take 2,400 to
   6,400: a missing sign extension on `lb` only shows when the loaded byte has its top bit set and the
   result is used, and a wrong byte lane on `sh` only when the overwritten bytes are later read.
7. **Building the test generator was the hardest part to get right.** Its first version let a branch land
   between an `auipc` and the `jalr` that depended on it, which made a program loop forever. The fix
   introduced a jump whose target was itself. Both were found by running the generated programs on the
   reference model with an instruction limit, not by inspection.
8. **Simulated hardware is 50,000 times slower than the reference model.** This is the practical reason
   for the split: the reference model can run a real workload, the hardware simulation can afford a few
   hundred thousand instructions, and the comparison is what connects them.

## Results

### Lockstep campaign

| Tests | Programs | Instructions compared | Differences | How they ended |
|---|---|---|---|---|
| Hand-written | 8 | 5,962 | 0 | 8 by `ecall` |
| Random | 250 | 130,535 | 0 | 250 by `ecall` |
| Random with traps (0.5% per instruction) | 250 | 66,241 | 0 | 30 by `ecall`, 112 illegal instruction, 108 misaligned access |

### Planted bugs

Random: five independent campaigns of up to 60 programs each; instructions executed until the first
difference.

| Bug | Caught by hand-written programs | Random: median instructions | Range |
|---|---|---|---|
| `sub` adds | gcd | 86 | 78 to 238 |
| `auipc` forgets the program counter | **none** | 88 | 78 to 118 |
| `sltu` compares signed | bits | 92 | 84 to 108 |
| writes to `x0` are kept | seven of eight | 93 | 91 to 312 |
| `jal` saves its own address | recursion | 101 | 79 to 115 |
| `slt` compares unsigned | bits | 109 | 78 to 125 |
| `bge` not taken on equal | primes, sort | 133 | 112 to 238 |
| `jalr` keeps bit 0 | **none** | 145 | 79 to 237 |
| `sra` shifts in zeros | bits | 177 | 155 to 1,165 |
| `andi` zero-extends its immediate | **none** | 331 | 81 to 404 |
| `bltu` compares signed | **none** | 502 | 356 to 1,278 |
| `sb` writes the whole word | primes | 2,420 | 1,339 to 3,642 |
| `sh` writes the wrong half | **none** | 2,602 | 491 to 9,381 |
| `lh` does not sign-extend | bytes | 3,136 | 418 to 15,717 |
| `lb` does not sign-extend | bytes | 6,414 | 500 to 11,963 |
| branch offsets not sign-extended | sort | **never** | all five campaigns |

![Planted bugs](results/figures/mutation.png)

### Coverage (from `sql/coverage.sql`)

| Tests | Instructions executed | Of the 37 instructions | Branch directions never seen | Backward branches taken |
|---|---|---|---|---|
| Hand-written (8 programs) | 5,962 | 30 | `bgeu` in both directions | 5 |
| Random (50 programs) | 26,105 | 37 | none | 0 |
| Both | 32,067 | 37 | none | 5 |

![Coverage](results/figures/coverage.png)

### Tool agreement

200 random programs, half of them with deliberately invalid words: 137,603 words disassembled, 608 of them
as `.word` data, and every program re-assembled to identical bytes.

### The design

| | |
|---|---|
| Clock cycles per instruction | 2.02 to 2.19 on the hand-written programs, 2.09 on random ones |
| Flip-flop bits | 1,125: 32 registers of 32 bits, program counter, instruction latch, load address, cause, state |
| Word-level cells before optimisation | 1,595 (947 multiplexers, 429 comparators, 37 registers, 13 adders, 1 memory) |
| Memory | 64 KiB, one read port, one write port with byte enables |
| Generated Verilog | 25,699 lines, 654 kB; parses back in Yosys (71 seconds) |

### Speed

| Model | Instructions per second |
|---|---|
| Reference emulator (C), a counting loop | 227 million |
| Hardware in Amaranth's Python simulator | 4,503 (9,455 clock cycles) |

## What did not work

* **The first generator produced programs that never stopped.** A `jalr` needs an address in a register,
  so it is generated as a pair: `auipc` then `jalr`. An earlier forward branch could land on the `jalr`
  alone, which then jumped through whatever the scratch register held from before, sometimes backward. The
  first random program tried ran into the instruction limit. The generator now remembers every landing
  point and does not place a `jalr` on one.
* **The fix for that had its own bug.** The jump distance was measured from the `auipc`, so a distance of
  one instruction made the `jalr` jump to itself. A new Go test that checks "nothing lands on a `jalr`"
  failed immediately, on the `jalr` landing on itself.
* **Mutation tests took three minutes.** A planted bug can turn a loop into an infinite one, and the
  simulator ran each to the 100,000-instruction limit. The hardware is now run only one instruction past
  where the reference model stopped, which is enough to see any difference.
* **Gate-level numbers are not available.** The Yosys bundled with Amaranth can convert and parse but has
  no optimisation or technology-mapping passes (`synth`, `opt`, `stat` are all absent). The design
  statistics are counted from the netlist directly and are word-level cells before optimisation, which
  overstates the multiplexers considerably.
* **The generated Verilog is 25,699 lines** and is not committed. Most of it is the 32-way register
  multiplexers written out case by case. `make verilog` regenerates it.
* **Two tests had wrong expectations**, not wrong code: the checksum in the comment of `sort.s` (507, really
  463) and trace positions that forgot `li` expands to two instructions.
* **The hardware had no bugs for the verification to find.** It matched from its first run. That is why
  the mutation experiment matters: without it there would be no evidence the comparison can fail.

## Limitations

* The Verilog was never run in a Verilog simulator, never synthesised to gates and never put on an FPGA.
  All simulation is of the Amaranth description, in Amaranth's own simulator. A mistake in the Verilog
  back end would not be seen.
* No timing: nothing here says how fast a clock the design would run at.
* The core is the simplest that works: no pipeline, no interrupts, no privileged mode, no CSRs, no
  multiply or divide, no compressed instructions. It does not boot an operating system.
* Lockstep testing compares against a model written by the same person from the same reading of the
  specification. A misunderstanding shared by both would pass. The official RISC-V compliance tests were
  not run (they need a cross-compiler that was not available).
* Sixteen planted bugs are a sample chosen by the author. They say the tests catch these, and suggest but
  do not prove that they catch others.
* The generator never branches backward and never accesses memory outside one 2 KiB window, so loops,
  self-modifying code and address-range errors are covered only by hand-written tests.
* Coverage is instruction coverage. There is no coverage of value ranges, of instruction pairs, or of the
  hardware description's own lines and branches.
* No formal verification. The retire port is the interface a formal tool would use, but none was run.
* The assembler links at address 0 only and has no macros, expressions or sections.

## What was not run

* Any Verilog simulator (Icarus, Verilator): not installed, and their build tools were missing too.
* Synthesis to gates, place and route, an FPGA.
* The official RISC-V architecture tests.
* `.github/workflows/ci.yml`: written, never executed.
* macOS: the Makefile uses nothing platform-specific, but nothing was built there.
* `npm install` in `disassembler/`. The type check used a TypeScript 7.0 compiler installed elsewhere and
  covers `src/disasm.ts`; the command-line wrapper needs Node's type package and was only run, not checked.

## Reproducing

```bash
make build
python experiments/run_all.py     # about 5 minutes on two cores; writes results/*.json
python scripts/report.py          # figures and results/summary.md
```

Single experiments: `python experiments/run_all.py campaign|mutation|cover|roundtrip|design`. Everything
except the two speed figures is deterministic given the seeds in the script.

## Repository layout

```
rvcore/
  cpu.py           the processor (Amaranth), with the planted bugs
  sim.py           clock-by-clock simulation, retire trace
  lockstep.py      comparison with the reference model, differences in words
  coverage.py      traces into DuckDB
  synth.py         Verilog, netlist statistics
  tools.py         wrappers for the command-line tools
emulator/rvemu.c   reference model (C)
assembler/         two-pass assembler (Rust) with tests
fuzzer/            random program generator (Go) with tests
disassembler/      disassembler (TypeScript) with tests
programs/          eight programs in RISC-V assembly
sql/coverage.sql   instruction decoding and coverage in SQL
tests/             Python tests
experiments/run_all.py, scripts/report.py, scripts/demo.sh
docs/              design notes, trace format, the instruction subset
results/           JSON results, figures, summary
```

## Testing

`make test` runs four suites, 146 tests, in about 30 seconds.

| Suite | Tests | What it covers |
|---|---|---|
| `assembler` (cargo) | 9 | encodings against the manual, label distances, ABI names, `li` in one or two instructions including the sign carry, pseudo-instructions, directives, twelve error messages |
| `fuzzer` (go test) | 6 | determinism; reserved registers never written; branch and memory offsets in range; nothing lands on a `jalr`; all 37 instructions appear; trap mode |
| `disassembler` (node:test) | 7 | known encodings, absolute targets, invalid words as data |
| `tests/test_emulator.py` | 45 | known answers of all programs, arithmetic corner cases, every trap cause, limits, self-modifying code |
| `tests/test_lockstep.py` | 69 | hardware against reference on programs, 24 random programs, 16 corner cases; every planted bug caught by something; the backward-branch blind spot; cycle counts |
| `tests/test_tools.py` | 10 | disassemble-assemble round trip (Hypothesis), generated programs always stop (Hypothesis), coverage SQL on a known trace, design statistics |

## References

* A. Waterman, K. Asanović (eds.), *The RISC-V Instruction Set Manual, Volume I: Unprivileged ISA*.
* C. Wolf, "RISC-V Formal Verification Framework" and the RVFI retire interface.
* D. Patterson, J. Hennessy, *Computer Organization and Design: RISC-V Edition*. The multi-cycle datapath.
* R. DeMillo, R. Lipton, F. Sayward, "Hints on Test Data Selection: Help for the Practicing Programmer",
  IEEE Computer 1978. Mutation testing.
* The Amaranth hardware description language, amaranth-lang.org.

## License

MIT
