"""Draws results/chart.png and chart.svg: how accurate the accepted answers are, against how many are held back."""
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from evaluate import load
from checker import contradicted_total
from pipeline import load_settings

ROOT = Path(__file__).parent
INK, SOFT, GRID = "#191919", "#666666", "#e6e6e6"


def curve(strength, right):
    """Accept the surest answers first. Returns (share held back, accuracy of accepted) at every possible cutoff."""
    order = np.argsort(-strength, kind="stable")
    order = order[np.isfinite(strength[order])]
    good, n = np.cumsum(right[order]), np.arange(1, len(order) + 1)
    s = strength[order]
    ends_a_tie = np.append(s[1:] != s[:-1], True)
    return 100 * (1 - n / len(strength))[ends_a_tie], 100 * (good / n)[ends_a_tie]


def main():
    rows = [r for r in load() if r["part"] == "final"]
    voter = load_settings()[1]
    never = -np.inf
    sure, agree, ours, first_right, ours_right = [], [], [], [], []
    for r in rows:
        head = r["first"][0] if r["first"] else None
        s = never if head is None else head["json_sure_same"] if head["json_same"] else head["list_sure_same"]
        sure.append(s)
        agree.append(s if head and head["json_same"] and head["list_same"] else never)
        first_right.append(bool(head) and head["result"] == "correct")
        record, p = voter.best(r["both"])
        ours.append(p if record and not contradicted_total(record) else never)
        ours_right.append(bool(record) and record["result"] == "correct")
    sure, agree, ours, first_right, ours_right = map(np.array, (sure, agree, ours, first_right, ours_right))

    plt.rcParams.update({"font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 10, "svg.fonttype": "path", "svg.hashsalt": "patram"})
    fig, ax = plt.subplots(figsize=(7.2, 3.1), dpi=200)
    lines = [("Patram's confidence only", sure, first_right, "#f47230"), ("Two readings agree, plus confidence", agree, first_right, "#00b894"),
             ("Our checker", ours, ours_right, "#257de0")]
    for name, strength, right, color in lines:
        x, y = curve(strength, right)
        keep = x <= 61
        ax.plot(x[keep], y[keep], color=color, lw=2, label=name, solid_capstyle="round", zorder=3)
    n = ours >= voter.accept_at
    x, y = 100 * (1 - n.mean()), 100 * ours_right[n].mean()
    ax.plot(x, y, "o", ms=9, color="#257de0", mec="white", mew=2, zorder=5)
    ax.annotate(f"Our setting, chosen on practice pages:\n{y:.1f}% right, {x:.1f}% held back", (x, y), (x + 3.5, 96.2), color=INK, fontsize=9.5,
                va="top", arrowprops={"arrowstyle": "-", "color": SOFT, "lw": .8, "shrinkB": 6})
    has = np.isfinite(sure)
    x0, y0 = 100 * (1 - has.mean()), 100 * first_right[has].mean()
    ax.plot(x0, y0, "o", ms=9, color=INK, mec="white", mew=2, zorder=5)
    ax.annotate(f"Accept everything: {y0:.1f}% right", (x0, y0), (x0 + 2.2, y0), color=INK, fontsize=9.5, va="center")
    ax.set(xlim=(0, 60), ylim=(85, 100.3), xlabel="Fields held back: sent to a person or not reported (%)", ylabel="Accepted answers that are right (%)")
    ax.xaxis.label.set_color(SOFT), ax.yaxis.label.set_color(SOFT)
    ax.grid(axis="y", color=GRID, lw=.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=SOFT)
    for side in ax.spines:
        ax.spines[side].set_visible(side == "bottom")
    ax.spines["bottom"].set_color("#bbbbbb")
    handles, names = ax.get_legend_handles_labels()
    ax.legend(handles[::-1], names[::-1], loc="lower right", frameon=False, labelcolor=INK, fontsize=9.5)
    fig.tight_layout()
    fig.savefig(ROOT / "results/chart.png", facecolor="white")
    fig.savefig(ROOT / "results/chart.svg", facecolor="white", metadata={"Date": None})
    print("results/chart.png written")


if __name__ == "__main__":
    main()
