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
