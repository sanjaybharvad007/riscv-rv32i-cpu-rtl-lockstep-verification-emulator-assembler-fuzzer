"""Run a program on the hardware description, cycle by cycle, and collect its retire trace."""
from amaranth.sim import Simulator

from .cpu import CPU


def format_retire(pc, insn, rd, rd_value, store_size, store_addr, store_data) -> str:
    """One trace line, in exactly the format rvemu -t prints."""
    return f"{pc:08x} {insn:08x} {rd:02d} {rd_value:08x} {store_size} {store_addr:08x} {store_data:08x}"


def run(program: bytes, max_instructions: int = 1_000_000, bug: str = None, max_cycles: int = None) -> dict:
    """Simulate until the core halts or the instruction limit is reached.
    Returns {"trace": [lines], "end": "halt <cause> <pc> <n>" or "limit <pc> <n>", "cycles": n}."""
    cpu = CPU(program, bug)
    sim = Simulator(cpu)
    sim.add_clock(1e-6)
    out = {"trace": [], "end": None, "cycles": 0}
    max_cycles = max_cycles or 3 * max_instructions + 16
    signals = (cpu.retire_valid, cpu.retire_pc, cpu.retire_insn, cpu.retire_rd, cpu.retire_rd_value, cpu.retire_store_size, cpu.retire_store_addr,
               cpu.retire_store_data, cpu.halted, cpu.cause, cpu.pc)

    async def bench(ctx):
        trace = out["trace"]
        # each sample is what the flip-flops see at a clock edge: the combinational outputs of the cycle just ending
        async for _clk, _rst, valid, pc, insn, rd, rd_value, s_size, s_addr, s_data, halted, cause, cur_pc in ctx.tick().sample(*signals):
            out["cycles"] += 1
            if halted:
                out["end"] = f"halt {cause} {cur_pc:08x} {len(trace)}"
                return
            if valid:
                trace.append(format_retire(pc, insn, rd, rd_value, s_size, s_addr, s_data))
                if len(trace) >= max_instructions:
                    out["end"] = None
                    out["limit_pending"] = True
            elif out.get("limit_pending"):
                # the cycle after the last allowed instruction: the program counter now holds the next address
                out["end"] = f"limit {cur_pc:08x} {len(trace)}"
                return
            if out["cycles"] >= max_cycles:
                out["end"] = f"timeout {cur_pc:08x} {len(trace)}"
                return

    sim.add_testbench(bench)
    sim.run()
    out.pop("limit_pending", None)
    return out
