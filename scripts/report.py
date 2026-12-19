"""Turn results/*.json into the figures and the summary table used in the README."""
import json
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = pathlib.Path(__file__).resolve().parents[1]
RESULTS, FIGURES = ROOT / "results", ROOT / "results" / "figures"
BLUE, ORANGE, INK, MUTED, GRID, REF = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6", "#9a9a9a"

plt.rcParams.update({"font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "axes.axisbelow": True, "figure.dpi": 130, "savefig.bbox": "tight"})


def load(name):
    return json.loads((RESULTS / f"{name}.json").read_text())


def finish(fig, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / f"{name}.png")
    plt.close(fig)
    print("wrote", f"results/figures/{name}.png")


def mutation():
    bugs = sorted(load("mutation")["bugs"], key=lambda b: b["random_median_instructions"] if b["random_median_instructions"] is not None else 1e9)
    fig, ax = plt.subplots(figsize=(8.5, 5))
    for i, b in enumerate(bugs):
        found = [t for t in b["random_instructions_until_caught"] if t is not None]
        label = b["bug"] + ("" if b["directed_programs_that_catch_it"] else "  (missed by hand-written tests)")
        if found:
            ax.plot([min(found), max(found)], [i, i], color=REF, lw=2, zorder=1)
            ax.scatter(found, [i] * len(found), color=BLUE, s=16, zorder=2)
            ax.scatter([b["random_median_instructions"]], [i], color=INK, s=40, marker="|", zorder=3)
        else:
            ax.text(12, i, "never caught by random programs", va="center", color=ORANGE)
        ax.text(0.99, i, label, transform=ax.get_yaxis_transform(), ha="right", va="center", fontsize=8, color=ORANGE if not b["directed_programs_that_catch_it"] else MUTED,
                bbox=dict(facecolor="white", edgecolor="none", pad=1))
    ax.set_yticks([]); ax.set_xscale("log"); ax.set_xlim(10, 3e6); ax.grid(axis="y", visible=False)
    ax.set_xlabel("Random instructions executed before the bug was caught (five campaigns each; bar: median)")
    ax.set_ylim(-0.8, len(bugs) - 0.2)
    ax.set_title("Sixteen planted hardware bugs", loc="left", pad=14)
    finish(fig, "mutation")


def coverage():
    c = load("coverage")
    names = sorted(c["both"]["per_instruction"], key=lambda n: -c["random"]["per_instruction"].get(n, 0))
    names = [n for n in names if n not in ("other", "fence")]
    fig, ax = plt.subplots(figsize=(10, 3.8))
    x = range(len(names))
    w = 0.4
    ax.bar([i - w / 2 for i in x], [c["directed"]["per_instruction"].get(n, 0) for n in names], width=w, color=ORANGE, label=f"Hand-written programs ({c['directed']['programs']})")
    ax.bar([i + w / 2 for i in x], [c["random"]["per_instruction"].get(n, 0) for n in names], width=w, color=BLUE, label=f"Random programs ({c['random']['programs']})")
    ax.set_yscale("symlog", linthresh=1); ax.set_ylim(0, None); ax.set_xticks(list(x), names, rotation=60, ha="right", fontsize=8); ax.grid(axis="x", visible=False)
    ax.set_ylabel("Times executed"); ax.set_title("What each kind of test exercises", loc="left"); ax.legend(frameon=False)
    finish(fig, "coverage")


def summary():
    c, m, v, r, d = load("campaign"), load("mutation"), load("coverage"), load("roundtrip"), load("design")
    lines = ["| Measurement | Value |", "|---|---|"]
    for label, row in c["random"].items():
        lines.append(f"| Lockstep, random programs ({label}) | {row['programs']} programs, {row['instructions_compared']:,} instructions, {row['mismatching_programs']} mismatches |")
    lines.append(f"| Planted bugs caught: hand-written / random / either | {m['caught_by_directed']} / {m['caught_by_random']} / {m['caught_by_either']} of {len(m['bugs'])} |")
    lines.append(f"| Instructions covered: hand-written / random | {v['directed']['instructions_covered']} / {v['random']['instructions_covered']} of 37 |")
    lines.append(f"| Disassemble then assemble: identical programs | {r['identical']} of {r['programs']} ({r['words']:,} words) |")
    lines.append(f"| Reference model speed | {c['speed']['emulator_instructions_per_second'] / 1e6:.0f} million instructions/s |")
    lines.append(f"| Hardware simulation speed | {c['speed']['rtl_simulation_instructions_per_second']:,.0f} instructions/s |")
    lines.append(f"| Design | {d['flip_flop_bits']} flip-flop bits, {d['cells']} word-level cells, {d['memory_bits'] // 8192} KiB memory |")
    (RESULTS / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    for step in (mutation, coverage, summary):
        step()
