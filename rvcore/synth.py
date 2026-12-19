"""Turn the Amaranth description into Verilog, and count what it would take to build.

    python -m rvcore.synth rtl/cpu.v

The Verilog is produced by Yosys (bundled with the amaranth-yosys package). It is generated output: the
source of the design is rvcore/cpu.py. Yosys is also asked to synthesise the design to generic gates and
report how many flip-flops and logic cells that takes.
"""
import json
import sys

from amaranth.back import rtlil, verilog

from .cpu import CPU


def to_verilog(bug: str = None) -> str:
    cpu = CPU(b"", bug)
    return verilog.convert(cpu, ports=cpu.ports(), name="rv32i_cpu", strip_internal_attrs=True)
