"""Plot the fraction of prefetched units subsequently used by native reads."""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from plot_read_grouping import ABBREVIATIONS

ROOT = Path(__file__).resolve().parents[1]
MODES = {
    "base": ("Base", "#c26b36"),
    "adaptive": ("Adaptive (learned)", "#518879"),
    "adaptive-one": ("Assume One Execution per Call", "#8872a8"),
}
UNITS = {"relationship": "(a) Relationship results", "payload": "(b) Object payloads"}


def read_measurements(path):
    cells = {}
    with path.open(newline="") as source:
        for row in csv.DictReader(source):
            if row["mode"] not in MODES or row["phase"] != "evaluation":
                continue
            key = row["app"], row["mode"], row["unit"]
            if (key in cells or row["status"] != "complete" or int(row["observed_processes"]) != 3
                    or int(row["observed_full_workflows"]) != 24):
                raise ValueError(f"Incomplete or duplicate measurement: {key}")
            metric = json.loads(row["equal_process_metrics"])["prefetched_unit_consumption_fraction"]
            counts = json.loads(row["pooled_counts"])
            used, prefetched = counts["U"], counts["P"]
            if not 0 <= used <= prefetched:
                raise ValueError(f"Inconsistent unit counts: {key}")
            points = metric["process_values"]
            if len(points) != 3:
                raise ValueError(f"Expected three process means: {key}")
            if prefetched == 0:
                if points != [None] * 3 or metric["mean"] is not None:
                    raise ValueError(f"Defined fraction for an empty denominator: {key}")
                cells[key] = None
            else:
                if (metric["defined_processes"] != 3 or any(v is None or not 0 <= v <= 1 for v in points)
                        or not math.isclose(mean(points), metric["mean"])):
                    raise ValueError(f"Inconsistent process fractions: {key}")
                cells[key] = metric["mean"]
    expected = {(app, mode, unit) for app in ABBREVIATIONS for mode in MODES for unit in UNITS}
    if set(cells) != expected:
        raise ValueError("Unexpected coverage for the utilization comparison")
    return cells


def plot(source, output):
    cells = read_measurements(source)
    plt.rcParams.update({"font.size": 8.5, "pdf.fonttype": 42, "svg.fonttype": "none"})
    fig, axes = plt.subplots(2, 1, figsize=(8.4, 3.3), sharex=True, sharey=True, layout="constrained")
    for ax, (unit, title) in zip(axes, UNITS.items()):
        for index, (mode, (label, color)) in enumerate(MODES.items()):
            x, heights = [], []
            for i, app in enumerate(ABBREVIATIONS):
                pos = i + (index - 1) * .27
                fraction = cells[app, mode, unit]
                if fraction is None:
                    ax.text(pos, 3, "N/A", ha="center", va="bottom", rotation=90, fontsize=6.5)
                else:
                    x.append(pos)
                    heights.append(fraction * 100)
            ax.bar(x, heights, width=.25, color=color, label=label)
        ax.set_title(title, fontsize=9, loc="left", pad=3)
        ax.set_ylim(0, 106)
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        ax.set_axisbelow(True)
        ax.grid(axis="y", linewidth=.5, color="#d6dce0")
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(axis="x", length=0)
    axes[0].legend(loc="lower right", bbox_to_anchor=(1, 1), ncol=3, frameon=False, fontsize=8)
    axes[1].set_xticks(range(len(ABBREVIATIONS)), ABBREVIATIONS.values(), rotation=30, ha="right")
    axes[1].set_xlim(-.55, len(ABBREVIATIONS)-.45)
    fig.supylabel("Prefetched units consumed", fontsize=9)
    output.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "svg", "png"):
        fig.savefig(output / f"prefetch-utilization.{ext}", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "evidence/current-prefetch-utilization.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "figures")
    args = parser.parse_args()
    plot(args.input, args.output)
