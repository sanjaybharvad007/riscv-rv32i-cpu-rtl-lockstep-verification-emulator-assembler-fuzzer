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


@pytest.fixture(scope="session")
def programs():
    from rvcore import tools
    return {name: tools.assemble((ROOT / "programs" / f"{name}.s").read_text()) for name in EXPECTED}


@pytest.fixture(scope="session")
def node():
    binary = shutil.which("node")
    if binary is None:
        pytest.skip("node is not installed")
    version = subprocess.run([binary, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v").split(".")
    if (int(version[0]), int(version[1])) < (22, 18):
        pytest.skip("node 22.18+ is needed to run .ts files directly")
    return binary
