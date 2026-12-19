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


def mutation():
    """Plant each known bug in the hardware and see what finds it: the hand-written programs, or random programs
    (and after how many instructions). A bug nothing finds is a hole in the verification."""
    directed = directed_programs()
    out = {"bugs": []}
    for bug, description in BUGS.items():
        row = {"bug": bug, "description": description, "directed_programs_that_catch_it": [n for n, p in directed.items() if not lockstep.compare(p, bug=bug)["match"]]}
        trials = []
        for trial in range(5):                                   # five independent random campaigns per bug
            executed, found = 0, None
            for k in range(60):
                r = lockstep.compare(tools.generate(10_000 * (trial + 1) + k, 600), bug=bug)
                if not r["match"]:
                    found = executed + r["first_difference"]["index"] + 1
                    break
                executed += r["instructions"]
            trials.append(found)
        row["random_instructions_until_caught"] = trials
        row["random_caught_in_all_trials"] = all(t is not None for t in trials)
        row["random_median_instructions"] = statistics.median(t for t in trials if t is not None) if any(t is not None for t in trials) else None
        out["bugs"].append(row)
        print(bug, row["directed_programs_that_catch_it"], trials, flush=True)
    out["caught_by_directed"] = sum(bool(b["directed_programs_that_catch_it"]) for b in out["bugs"])
    out["caught_by_random"] = sum(b["random_caught_in_all_trials"] for b in out["bugs"])
    out["caught_by_either"] = sum(bool(b["directed_programs_that_catch_it"]) or b["random_caught_in_all_trials"] for b in out["bugs"])
    save("mutation", out)


def cover():
    """What each kind of test exercises, from the traces, in SQL."""
    directed = {name: tools.emulate(p)["trace"] for name, p in directed_programs().items()}
    random = {f"seed{seed}": tools.emulate(tools.generate(seed, 600))["trace"] for seed in range(1, 51)}
    out = {}
    for label, traces in (("directed", directed), ("random", random), ("both", {**directed, **random})):
        report = coverage.measure(traces)
        out[label] = {"programs": len(traces), "executed": report["executed"], "instructions_covered": 37 - len(report["missing"]), "missing": report["missing"],
                      "branch_directions_missing": report["branch_directions_missing"], "backward_branches_taken": report["backward_branches"],
                      "per_instruction": {k: v["executed"] for k, v in sorted(report["instructions"].items())}}
        print(label, {k: v for k, v in out[label].items() if k != "per_instruction"}, flush=True)
    save("coverage", out)


def design():
    """What the design is made of, and whether the generated Verilog is well formed."""
    out = synth.statistics()
    t0 = time.perf_counter()
    out["verilog_parses_in_yosys"] = synth.verilog_reads_back()
    out["verilog_parse_seconds"] = time.perf_counter() - t0
    out["verilog_bytes"] = len(synth.to_verilog())
    print({k: v for k, v in out.items() if k != "by_type"}, flush=True)
    save("design", out)


def roundtrip():
    """Disassemble (TypeScript) then assemble (Rust): are the bytes the same?"""
    out = {"programs": 0, "words": 0, "identical": 0, "data_words": 0}
    for seed in range(1, 201):
        program = tools.generate(seed, 600, 0.02 if seed % 2 else 0.0)
        text = tools.disassemble(program)
        out["programs"] += 1
        out["words"] += len(text)
        out["data_words"] += sum(line.startswith(".word") for line in text)
        out["identical"] += tools.assemble("\n".join(text)) == program
    print(out, flush=True)
    save("roundtrip", out)


EXPERIMENTS = {"campaign": campaign, "mutation": mutation, "cover": cover, "roundtrip": roundtrip, "design": design}

if __name__ == "__main__":
    for name in sys.argv[1:] or list(EXPERIMENTS):
        t0 = time.time()
        print(f"== {name}", flush=True)
        EXPERIMENTS[name]()
        print(f"   {time.time() - t0:.0f} s", flush=True)
