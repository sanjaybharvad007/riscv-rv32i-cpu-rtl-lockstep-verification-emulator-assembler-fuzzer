"""The hardware description against the reference model."""
import pytest

from rvcore import lockstep, sim, tools
from rvcore.cpu import BUGS, CPU
from tests.conftest import EXPECTED


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_programs_match_instruction_for_instruction(programs, name):
    result = lockstep.compare(programs[name])
    assert result["match"], lockstep.describe(result["first_difference"])
    assert result["end"].startswith("halt 0 ")


@pytest.mark.parametrize("seed", range(1, 13))
def test_random_programs_match(seed):
    result = lockstep.compare(tools.generate(seed, 500))
    assert result["match"], lockstep.describe(result["first_difference"])
    assert result["instructions"] > 300


@pytest.mark.parametrize("seed", range(100, 112))
def test_random_programs_with_traps_match(seed):
    """Programs that deliberately break a rule: both sides must stop at the same instruction for the same reason."""
    result = lockstep.compare(tools.generate(seed, 800, traps=0.01))
    assert result["match"], lockstep.describe(result["first_difference"])


@pytest.mark.parametrize("source", [
    ".word 0xffffffff", "nop\n.word 0x0200d093", "lw x1, 2(x0)", "sh x1, 1(x0)", "li x1, 0x10000\nlw x2, 0(x1)", "li x1, 0xfffe\nlh x2, 0(x1)\nlw x3, -2(x1)\nlb x4, 2(x1)",
    "li x1, 2\njr x1", "beq x0, x0, 6", "jal x0, 2", "li x1, 0x20000\njr x1", "li x5, 21\njalr x2, 1(x5)", "li x1, 0x00700113\nsw x1, 16(x0)\nnop\nnop\nnop",
    "addi x0, x0, 5\nlui x0, 0xfffff\nmv x2, x0", "li x1, 1\nli x3, 33\nsll x2, x1, x3\nsra x4, x1, x3", "ebreak", "fence\nli x1, 3",
])
def test_corner_cases_match(source):
    result = lockstep.compare(tools.assemble(source + "\necall"))
    assert result["match"], lockstep.describe(result["first_difference"])


def test_instruction_limit_matches():
    result = lockstep.compare(tools.assemble("loop: addi x1, x1, 1\nlw x2, 0(x0)\nj loop"), max_instructions=100)
    assert result["match"] and result["end"] == "limit 00000004 100"


def test_cycles_per_instruction():
    """Two cycles for everything except loads, which take three; one more cycle to notice the halt."""
    out = sim.run(tools.assemble("nop\nnop\nlw x1, 0(x0)\nsw x1, 64(x0)\nbeq x0, x0, 20\necall"))
    assert len(out["trace"]) == 5 and out["cycles"] == 2 * 4 + 3 + 2 + 1


def test_unknown_bug_and_oversized_program_are_refused():
    with pytest.raises(ValueError):
        CPU(b"", bug="no_such_bug")
    with pytest.raises(ValueError):
        CPU(b"\x00" * 70000)


def suite(programs):
    return list(programs.values())


@pytest.mark.parametrize("bug", sorted(BUGS))
def test_every_planted_bug_is_caught_by_something(bug, programs):
    """Mutation testing of the verification itself: a checker that passes a broken design is worthless."""
    directed = any(not lockstep.compare(p, bug=bug)["match"] for p in suite(programs))
    random = any(not lockstep.compare(tools.generate(seed, 500), bug=bug)["match"] for seed in range(1, 9)) if not directed else True
    assert directed or random, f"{bug} ({BUGS[bug]}) went unnoticed"


def test_random_programs_cannot_see_the_backward_branch_bug():
    """The generator only branches forward, so it is blind to a bug in backward branches. A loop finds it at once."""
    assert all(lockstep.compare(tools.generate(seed, 500), bug="branch_imm_unsigned")["match"] for seed in range(1, 5))
    result = lockstep.compare(tools.assemble("li x1, 3\nloop: addi x1, x1, -1\nbnez x1, loop\necall"), bug="branch_imm_unsigned")
    assert not result["match"]


def test_a_difference_is_described_in_words():
    result = lockstep.compare(tools.assemble("li x1, -64\nsrai x2, x1, 3\necall"), bug="sra_logical")
    text = lockstep.describe(result["first_difference"])
    assert result["first_difference"]["index"] == 1 and "pc 00000004" in text and "value: reference fffffff8, hardware 1ffffff8" in text
    ended = lockstep.describe({"index": 3, "expected": "halt 0 0000000c 3", "got": None})
    assert "ended early" in ended
