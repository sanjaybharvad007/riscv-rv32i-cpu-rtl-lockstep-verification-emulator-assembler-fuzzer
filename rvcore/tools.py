"""Thin wrappers around the command-line tools in build/ (C emulator, Rust assembler, Go generator) and the
TypeScript disassembler."""
import pathlib
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"


class ToolError(RuntimeError):
    pass


def _run(args, **kwargs):
    out = subprocess.run([str(a) for a in args], capture_output=True, text=True, **kwargs)
    if out.returncode != 0:
        raise ToolError(out.stderr.strip() or f"{args[0]} failed with status {out.returncode}")
    return out.stdout


def _tool(name: str) -> pathlib.Path:
    path = BUILD / name
    if not path.exists():
        raise ToolError(f"{path} not found: run `make build` first")
    return path


def assemble(source: str) -> bytes:
    """Assembly text -> flat binary, with the Rust assembler."""
    with tempfile.TemporaryDirectory() as tmp:
        src, out = pathlib.Path(tmp) / "p.s", pathlib.Path(tmp) / "p.bin"
        src.write_text(source)
        _run([_tool("rvasm"), src, "-o", out])
        return out.read_bytes()


def generate(seed: int, length: int = 500, traps: float = 0.0, with_stats: bool = False):
    """A random terminating program from the Go generator."""
    import json
    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp) / "p.bin"
        stats = _run([_tool("rvfuzz"), "-seed", seed, "-n", length, "-traps", traps, "-o", out] + (["-stats"] if with_stats else []))
        return (out.read_bytes(), json.loads(stats)) if with_stats else out.read_bytes()
