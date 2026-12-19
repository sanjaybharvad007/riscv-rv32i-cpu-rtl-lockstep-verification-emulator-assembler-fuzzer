#!/usr/bin/env bash
# Assemble a program, run it on the reference model and on the simulated hardware, compare them, then plant
# a bug in the hardware and watch the comparison find it.
set -euo pipefail
cd "$(dirname "$0")/.."
make build >/dev/null
echo "== programs/fib.s on the reference model (C)"
build/rvemu build/programs/fib.bin -r | grep -E "^halt|^x10 "
echo "== the same program disassembled (TypeScript), first five lines"
node disassembler/src/cli.ts build/programs/fib.bin | head -5
python - <<'PY'
import pathlib
from rvcore import lockstep, tools
program = pathlib.Path("build/programs/sort.bin").read_bytes()
good = lockstep.compare(program)
print(f"== programs/sort.s on the hardware description: {good['instructions']} instructions in {good['cycles']} clock cycles, match = {good['match']}")
bad = lockstep.compare(program, bug="bge_as_bgt")
print("== with the bug 'bge is not taken when the operands are equal' planted:")
print("  ", lockstep.describe(bad["first_difference"]))
random = lockstep.compare(tools.generate(1, 600))
print(f"== a random program from the generator (Go): {random['instructions']} instructions, match = {random['match']}")
PY
