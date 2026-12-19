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
