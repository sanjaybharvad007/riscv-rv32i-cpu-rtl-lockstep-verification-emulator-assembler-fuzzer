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
