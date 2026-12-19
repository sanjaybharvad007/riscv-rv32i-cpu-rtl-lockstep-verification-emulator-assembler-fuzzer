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
