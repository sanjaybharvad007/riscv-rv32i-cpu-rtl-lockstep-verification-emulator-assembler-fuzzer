import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if not all((ROOT / "build" / tool).exists() for tool in ("rvemu", "rvasm", "rvfuzz")):
    raise pytest.UsageError("the tools are not built: run `make build` first")

# what each program in programs/ must leave in register a0
EXPECTED = {"fib": 6765, "gcd": 21, "mul": 7006652, "sort": 463, "bytes": 32652, "recursion": 3628800, "primes": 46, "bits": 0xA5C3}
