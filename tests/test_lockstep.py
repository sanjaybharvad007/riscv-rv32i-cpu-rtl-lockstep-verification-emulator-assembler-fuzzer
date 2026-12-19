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
