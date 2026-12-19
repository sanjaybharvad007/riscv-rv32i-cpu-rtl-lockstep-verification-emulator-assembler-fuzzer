"""Run a program on the hardware description, cycle by cycle, and collect its retire trace."""
from amaranth.sim import Simulator

from .cpu import CPU


def format_retire(pc, insn, rd, rd_value, store_size, store_addr, store_data) -> str:
    """One trace line, in exactly the format rvemu -t prints."""
    return f"{pc:08x} {insn:08x} {rd:02d} {rd_value:08x} {store_size} {store_addr:08x} {store_data:08x}"
