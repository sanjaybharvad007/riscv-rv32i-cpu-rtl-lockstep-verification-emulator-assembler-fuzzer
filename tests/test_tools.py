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


@settings(max_examples=40, deadline=None)
@given(st.integers(1, 10 ** 6))
def test_generated_programs_always_stop(seed):
    program = tools.generate(seed, 600)
    out = tools.emulate(program, max_instructions=5000, trace=False)
    assert out["end"].startswith("halt 0 "), out["end"]


def test_coverage_sql_on_a_known_trace():
    program = tools.assemble("li x1, 2\nloop: addi x1, x1, -1\nbnez x1, loop\nbeq x1, x0, skip\nnop\nskip: sw x1, 64(x0)\nlbu x2, 64(x0)\necall")
    report = coverage.measure({"p": tools.emulate(program)["trace"]})
    ins = report["instructions"]
    assert report["executed"] == 8 and ins["addi"]["executed"] == 3 and ins["sw"]["executed"] == 1 and ins["lbu"]["executed"] == 1
    assert ins["bne"] == {"executed": 2, "taken": 1, "not_taken": 1, "taken_backward": 1, "registers_written": 0}
    assert ins["beq"]["taken"] == 1 and ins["beq"]["not_taken"] == 0 and "beq not_taken" in report["branch_directions_missing"]
    assert report["backward_branches"] == 1 and "lw" in report["missing"] and "addi" not in report["missing"]
    assert ins["addi"]["registers_written"] == 1


def test_coverage_of_nothing():
    report = coverage.measure({})
    assert report["executed"] == 0 and len(report["missing"]) == 37


def test_design_statistics_and_verilog():
    stats = synth.statistics()
    # 31 writable registers plus x0's storage (32 x 32), program counter, instruction latch, load address, cause, 2 state bits
    assert stats["flip_flop_bits"] == 32 * 32 + 32 + 32 + 32 + 3 + 2
    assert stats["memory_bits"] == 65536 * 8 and stats["cells"] > 500
    assert stats["verilog_lines"] > 1000


def test_verilog_is_generated():
    """That the file parses back in Yosys is checked in experiments/run_all.py: it takes about a minute."""
    text = synth.to_verilog()
    assert "module rv32i_cpu" in text and "retire_valid" in text and "endmodule" in text
