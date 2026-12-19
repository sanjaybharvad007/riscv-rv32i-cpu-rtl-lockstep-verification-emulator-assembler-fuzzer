"""The reference model on its own: it has to be right before anything is compared with it."""
import pytest

from rvcore import tools
from tests.conftest import EXPECTED


def run(source, **kwargs):
    return tools.emulate(tools.assemble(source), registers=True, **kwargs)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_programs_compute_the_right_answer(programs, name):
    out = tools.emulate(programs[name], registers=True)
    assert out["end"].startswith("halt 0 ") and out["registers"][10] == EXPECTED[name]


def test_x0_is_always_zero():
    out = run("addi x0, x0, 5\nadd x1, x0, x0\nlui x0, 0xfffff\nmv x2, x0\necall")
    assert out["registers"][0] == out["registers"][1] == out["registers"][2] == 0
    assert all(line.split()[2] == "00" for i, line in enumerate(out["trace"]) if i in (0, 2))       # a write to x0 is reported as no write


@pytest.mark.parametrize("source, expected", [
    ("li x1, -64\nsrai x2, x1, 3", 0xFFFFFFF8), ("li x1, -64\nsrli x2, x1, 28", 15), ("li x1, 1\nslli x2, x1, 31", 0x80000000),
    ("li x1, -1\nli x3, 1\nslt x2, x1, x3", 1), ("li x1, -1\nli x3, 1\nsltu x2, x1, x3", 0), ("sltiu x2, x0, -1", 1), ("slti x2, x0, -1", 0),
    ("li x1, 5\nli x3, 7\nsub x2, x1, x3", 0xFFFFFFFE), ("li x1, 0x7fffffff\naddi x2, x1, 1", 0x80000000),
    ("li x1, 1\nli x3, 33\nsll x2, x1, x3", 2),                                                     # only the low five bits of the shift amount count
    ("li x1, 0xff\nandi x2, x1, -16", 0xF0), ("li x1, 0xf0\nxori x2, x1, -1", 0xFFFFFF0F),
    ("auipc x2, 1", 0x1000), ("nop\nnop\nauipc x2, 0", 8), ("lui x2, 0xfffff", 0xFFFFF000),
])
def test_arithmetic_corner_cases(source, expected):
    assert run(source + "\necall")["registers"][2] == expected


def test_loads_extend_and_stores_truncate():
    out = run("li x1, 0x8000\nli x2, 0x1234abcd\nsw x2, 0(x1)\nlb x3, 0(x1)\nlbu x4, 0(x1)\nlh x5, 0(x1)\nlhu x6, 0(x1)\nlb x7, 3(x1)\n"
              "sb x0, 1(x1)\nlw x8, 0(x1)\nsh x2, 2(x1)\nlw x9, 0(x1)\necall")
    r = out["registers"]
    assert (r[3], r[4], r[5], r[6], r[7]) == (0xFFFFFFCD, 0xCD, 0xFFFFABCD, 0xABCD, 0x12)           # little-endian
    assert r[8] == 0x123400CD and r[9] == 0xABCD00CD
    assert out["trace"][4].split()[4:] == ["4", "00008000", "1234abcd"] and out["trace"][10].split()[4:] == ["1", "00008001", "00000000"]   # li takes two instructions each


def test_jumps_link_and_jalr_clears_bit_zero():
    out = run("jal x1, a\nnop\na: li x5, 21\njalr x2, 1(x5)\nnop\nnop\necall")                   # jumps to (21 + 1) & ~1 = 20... see below
    # layout: 0 jal, 4 nop, 8 li, 12 jalr -> target (21+1)&~1 = 22, which is misaligned: trap 3 at pc 12
    assert out["end"].startswith("halt 3 0000000c") and out["registers"][1] == 4 and out["registers"][2] == 0
    out = run("li x5, 15\njalr x2, 2(x5)\nnop\nnop\necall")                                      # (15 + 2) & ~1 = 16: the ecall
    assert out["end"].startswith("halt 0 00000010") and out["registers"][2] == 8


@pytest.mark.parametrize("source, cause, pc", [
    (".word 0xffffffff", 1, 0), (".word 0x02208033", 1, 0),                                          # mul: not in RV32I
    ("nop\n.word 0x0200d093", 1, 4),                                                                 # srli with a stray high bit
    (".word 0x30200073", 1, 0),                                                                      # mret: no privileged instructions here
    ("lw x1, 2(x0)", 2, 0), ("lh x1, 1(x0)", 2, 0), ("sw x1, 3(x0)", 2, 0), ("sh x1, 1(x0)", 2, 0),
    ("li x1, 0x10000\nlw x2, 0(x1)", 4, 8), ("li x1, 0xfffe\nlh x2, 0(x1)\nlw x3, -2(x1)\nlb x4, 2(x1)", 4, 16),
    ("li x1, 2\njr x1", 3, 4), ("beq x0, x0, 6", 3, 0), ("jal x0, 2", 3, 0),
    ("li x1, 0x20000\njr x1", 4, 0x20000),                                                           # the jump is legal; the fetch after it is not
])
def test_traps(source, cause, pc):
    assert run(source + "\necall")["end"].startswith(f"halt {cause} {pc:08x} ")


def test_a_branch_not_taken_to_a_misaligned_target_is_fine():
    assert run("li x1, 1\nbeq x1, x0, 6\necall")["end"].startswith("halt 0 ")


def test_a_trap_changes_nothing():
    out = run("li x1, 7\nlw x1, 1(x0)\necall")
    assert out["registers"][1] == 7 and len(out["trace"]) == 1


def test_instruction_limit():
    out = run("loop: addi x1, x1, 1\nj loop", max_instructions=1001)
    assert out["end"] == "limit 00000004 1001" and out["registers"][1] == 501


def test_self_modifying_code_is_executed():
    """Memory is one flat space: a program may write an instruction and then run it."""
    out = run("li x1, 0x00700113\nsw x1, 16(x0)\nnop\nnop\nnop\necall")                              # overwrites the third nop with addi x2, x0, 7
    assert out["registers"][2] == 7


def test_program_too_large_is_refused(tmp_path):
    with pytest.raises(tools.ToolError, match="larger than"):
        tools.emulate(b"\x00" * 70000)
