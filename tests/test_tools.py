"""The tools around the core, and the places where two of them must agree."""
import subprocess

import pytest
from hypothesis import given, settings, strategies as st

from rvcore import coverage, synth, tools
from tests.conftest import ROOT


@settings(max_examples=25, deadline=None)
@given(st.integers(1, 10 ** 6), st.sampled_from([0.0, 0.02]))
def test_disassemble_then_assemble_gives_back_the_same_bytes(node, seed, traps):
    """TypeScript disassembler, Rust assembler: two independent readings of the instruction formats."""
    program = tools.generate(seed, 300, traps)
    assert tools.assemble("\n".join(tools.disassemble(program))) == program


def test_hand_written_programs_round_trip_too(node, programs):
    for name, program in programs.items():
        padded = program + b"\x00" * (-len(program) % 4)
        assert tools.assemble("\n".join(tools.disassemble(program))) == padded, name


def test_typescript_tests(node):
    out = subprocess.run([node, "--test", "test/disasm.test.ts"], cwd=ROOT / "disassembler", capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and "# pass 7" in out.stdout and "# fail 0" in out.stdout, out.stdout[-1500:]


def test_assembler_reports_errors_with_line_numbers():
    with pytest.raises(tools.ToolError, match=r"line 2: unknown instruction 'frob'"):
        tools.assemble("nop\nfrob x1")
    with pytest.raises(tools.ToolError, match="12 signed bits"):
        tools.assemble("addi x1, x0, 4096")


def test_generator_is_deterministic_and_reports_what_it_made():
    a, stats = tools.generate(5, 400, with_stats=True)
    assert a == tools.generate(5, 400) and a != tools.generate(6, 400)
    assert stats["ecall"] == 12 and sum(stats.values()) == len(a) // 4
