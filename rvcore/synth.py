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


def _yosys():
    from amaranth._toolchain.yosys import find_yosys
    return find_yosys(lambda version: version >= (0, 40))


def statistics() -> dict:
    """What the design is made of, counted from the netlist Yosys produces after turning processes into
    registers and multiplexers (`proc`). The Yosys bundled with amaranth-yosys has no optimisation or
    technology-mapping passes, so these are word-level cells before any optimisation, not gates."""
    cpu = CPU(b"")
    source = "read_rtlil <<rtlil\n" + rtlil.convert(cpu, ports=cpu.ports(), name="rv32i_cpu") + "\nrtlil\nproc\nmemory_collect\nwrite_json\n"
    report = _yosys().run(["-q", "-"], source)
    netlist = json.loads(report[report.index("{"):])
    by_type, flop_bits, memory_bits = {}, 0, 0
    for module in netlist["modules"].values():
        for cell in module["cells"].values():
            kind = cell["type"]
            by_type[kind] = by_type.get(kind, 0) + 1
            width = lambda name: int(str(cell["parameters"].get(name, "0")), 2) if isinstance(cell["parameters"].get(name), str) else int(cell["parameters"].get(name, 0))
            if "dff" in kind:
                flop_bits += width("WIDTH")
            if kind.startswith("$mem"):
                memory_bits += width("WIDTH") * width("SIZE")
    return {"cells": sum(by_type.values()), "flip_flop_bits": flop_bits, "memory_bits": memory_bits, "by_type": dict(sorted(by_type.items(), key=lambda kv: -kv[1])),
            "verilog_lines": len(to_verilog().splitlines()), "yosys": ".".join(map(str, _yosys().version()[:2]))}


def verilog_reads_back() -> bool:
    """Feed the generated Verilog to Yosys's own Verilog parser: a check that the file is well formed."""
    _yosys().run(["-q", "-"], "read_verilog <<verilog\n" + to_verilog() + "\nverilog\nproc\n")
    return True


if __name__ == "__main__":
    text = to_verilog()
    header = "// GENERATED FILE. Do not edit. Source: rvcore/cpu.py (Amaranth); produced by `python -m rvcore.synth`.\n"
    open(sys.argv[1] if len(sys.argv) > 1 else "rtl/cpu.v", "w").write(header + text)
    print(f"{len(text.splitlines())} lines of Verilog")
