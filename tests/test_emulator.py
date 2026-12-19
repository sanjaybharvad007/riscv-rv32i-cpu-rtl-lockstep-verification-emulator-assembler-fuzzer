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
