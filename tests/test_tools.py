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
