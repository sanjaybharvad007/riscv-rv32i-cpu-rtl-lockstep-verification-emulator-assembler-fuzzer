"""Run every measurement reported in the README and write results/*.json.

    python experiments/run_all.py              # everything (about 6 minutes on two cores)
    python experiments/run_all.py mutation     # one experiment

Needs `make build` first, and Node 22.18+ for the round-trip experiment.
"""
import json
import pathlib
import statistics
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rvcore import coverage, lockstep, sim, synth, tools      # noqa: E402
from rvcore.cpu import BUGS                                     # noqa: E402

RESULTS = ROOT / "results"
DIRECTED = ["bits", "bytes", "fib", "gcd", "mul", "primes", "recursion", "sort"]


def save(name, obj):
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(obj, indent=1))
    print(f"wrote results/{name}.json", flush=True)


def directed_programs() -> dict:
    return {name: tools.assemble((ROOT / "programs" / f"{name}.s").read_text()) for name in DIRECTED}


def campaign():
    """Lockstep comparison at volume: hand-written programs, random programs, random programs with traps."""
    out = {"directed": [], "random": {}, "speed": {}}
    for name, program in directed_programs().items():
        r = lockstep.compare(program)
        out["directed"].append({"program": name, "match": r["match"], "instructions": r["instructions"], "cycles": r["cycles"], "cycles_per_instruction": r["cycles"] / r["instructions"]})
    for label, traps, seeds in (("plain", 0.0, range(1, 251)), ("with_traps", 0.005, range(1001, 1251))):
        t0, instructions, cycles, mismatches, ends = time.perf_counter(), 0, 0, 0, {}
        for seed in seeds:
            r = lockstep.compare(tools.generate(seed, 600, traps))
            instructions += r["instructions"]
            cycles += r["cycles"]
            mismatches += not r["match"]
            cause = r["end"].split()[1] if r["end"].startswith("halt") else "limit"
            ends[cause] = ends.get(cause, 0) + 1
        seconds = time.perf_counter() - t0
        out["random"][label] = {"programs": len(seeds), "instructions_compared": instructions, "cycles": cycles, "mismatching_programs": mismatches,
                                "ended_by_cause": ends, "seconds": seconds}
        print(label, out["random"][label], flush=True)
    # how fast each model runs: a counting loop on the reference model, a random program on the simulated hardware
    loop = tools.assemble("li t0, 20000000\nloop: addi t0, t0, -1\nbnez t0, loop\necall")
    t0 = time.perf_counter()
    end = tools.emulate(loop, max_instructions=100_000_000, trace=False)["end"]
    seconds = time.perf_counter() - t0
    out["speed"]["emulator_instructions_per_second"] = int(end.split()[3]) / seconds
    program = tools.generate(7, 3000)
    t0 = time.perf_counter()
    hw = sim.run(program)
    seconds = time.perf_counter() - t0
    out["speed"]["rtl_simulation_instructions_per_second"] = len(hw["trace"]) / seconds
    out["speed"]["rtl_simulation_cycles_per_second"] = hw["cycles"] / seconds
    print(out["speed"], flush=True)
    save("campaign", out)
