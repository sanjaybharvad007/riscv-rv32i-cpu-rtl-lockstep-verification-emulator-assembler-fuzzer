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
