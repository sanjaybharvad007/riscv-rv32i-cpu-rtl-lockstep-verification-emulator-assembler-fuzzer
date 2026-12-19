"""Lockstep verification: run the same program on the hardware description and on the reference model and
compare what every single instruction did.

Comparing only final results would miss a mistake whose effect is later overwritten, and would say nothing
about where a failing run went wrong. Comparing the retire stream finds the first instruction that differs.
"""
from . import sim, tools


def compare(program: bytes, max_instructions: int = 100_000, bug: str = None) -> dict:
    """{"match": bool, "instructions": n, "cycles": n, "first_difference": None or {...}}"""
    reference = tools.emulate(program, max_instructions)
    # A broken design may never stop. It is enough to run it one instruction past where the reference stopped:
    # by then the traces have either matched to the end or differed.
    budget = max_instructions if reference["end"].startswith("limit") else len(reference["trace"]) + 1
    hardware = sim.run(program, budget, bug)
    expected, got = reference["trace"] + [reference["end"]], hardware["trace"] + [hardware["end"]]
    out = {"match": expected == got, "instructions": len(hardware["trace"]), "cycles": hardware["cycles"], "end": hardware["end"], "first_difference": None}
    if not out["match"]:
        for i, (e, g) in enumerate(zip(expected, got)):
            if e != g:
                out["first_difference"] = {"index": i, "expected": e, "got": g}
                break
        else:
            i = min(len(expected), len(got))
            out["first_difference"] = {"index": i, "expected": expected[i] if i < len(expected) else None, "got": got[i] if i < len(got) else None}
    return out


def describe(difference: dict) -> str:
    """A difference as a sentence a person can act on."""
    names = ("pc", "instruction", "register", "value", "store size", "store address", "store data")
    e, g = difference["expected"], difference["got"]
    if e is None or g is None:
        return f"instruction {difference['index']}: one side ended early (reference: {e}, hardware: {g})"
    ef, gf = e.split(), g.split()
    if len(ef) == 7 and len(gf) == 7:
        wrong = [f"{n}: reference {a}, hardware {b}" for n, a, b in zip(names, ef, gf) if a != b]
        return f"instruction {difference['index']} at pc {ef[0]} ({ef[1]}): " + "; ".join(wrong)
    return f"instruction {difference['index']}: reference '{e}', hardware '{g}'"
