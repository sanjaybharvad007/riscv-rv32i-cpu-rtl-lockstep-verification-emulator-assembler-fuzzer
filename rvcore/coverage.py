"""Load retire traces into DuckDB and ask sql/coverage.sql what a set of tests exercised."""
import pathlib

import duckdb

ALL = ["lui", "auipc", "jal", "jalr", "beq", "bne", "blt", "bge", "bltu", "bgeu", "lb", "lh", "lw", "lbu", "lhu", "sb", "sh", "sw", "addi", "slti", "sltiu",
       "xori", "ori", "andi", "slli", "srli", "srai", "add", "sub", "sll", "slt", "sltu", "xor", "srl", "sra", "or", "and"]
BRANCHES = ["beq", "bne", "blt", "bge", "bltu", "bgeu"]
SQL = (pathlib.Path(__file__).resolve().parents[1] / "sql" / "coverage.sql").read_text()


def measure(traces: dict) -> dict:
    """traces: {program name: [trace lines]}. Returns {"instructions": {mnemonic: {...}}, "missing": [...],
    "branch_directions_missing": [...], "backward_branches": n, "executed": n}."""
    con = duckdb.connect()
    con.execute("CREATE TABLE trace(program VARCHAR, seq BIGINT, pc BIGINT, insn BIGINT, rd INTEGER, rd_value BIGINT, store_size INTEGER)")
    rows = []
    for name, lines in traces.items():
        for seq, line in enumerate(lines):
            f = line.split()
            rows.append((name, seq, int(f[0], 16), int(f[1], 16), int(f[2]), int(f[3], 16), int(f[4])))
    if rows:
        con.executemany("INSERT INTO trace VALUES (?,?,?,?,?,?,?)", rows)
    con.execute(SQL)
    table = {r[0]: {"executed": r[1], "taken": r[2], "not_taken": r[3], "taken_backward": r[4], "registers_written": r[5]}
             for r in con.execute("SELECT * FROM coverage").fetchall()}
    con.close()
    half = [f"{b} {direction}" for b in BRANCHES for direction in ("taken", "not_taken") if table.get(b, {}).get(direction, 0) == 0]
    return {"instructions": table, "executed": len(rows), "missing": [m for m in ALL if m not in table], "branch_directions_missing": half,
            "backward_branches": sum(v["taken_backward"] for v in table.values())}
