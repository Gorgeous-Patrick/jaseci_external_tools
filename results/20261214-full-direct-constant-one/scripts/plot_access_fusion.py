"""Draw the access-fusion census in the same application order as the E2E figure."""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
CENSUS = ROOT / "evidence/2026-12-06-core12/access-fusion-counts.csv"
LABELS = ROOT / "evidence/access-fusion-labels.csv"
SERIES = [
    ("native_accesses_per_request_reconstructed", "Native accesses (reconstructed)", "#48677e"),
    ("intra_local_groups_per_request_ideal", "Within-call groups (ideal)", "#78a89a"),
    ("inter_SQLBlock_templates", "Cross-call SQL block templates", "#bd602f"),
]


def read_rows(path):
    with path.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def plot(source, label_source, output):
    rows = read_rows(source)
    census = {row["case"]: row for row in rows}
    labels = read_rows(label_source)
    order = [row["case"] for row in labels]
    if not census or len(census) != len(rows) or len(set(order)) != len(order) or set(order) != census.keys():
        raise ValueError("The census and E2E tables must contain the same distinct cases")

    plt.rcParams.update({"font.size": 8.5, "pdf.fonttype": 42, "svg.fonttype": "none"})
    fig, ax = plt.subplots(figsize=(8.1, 3.6), layout="constrained")
    for index, (column, name, color) in enumerate(SERIES):
        values = [float(census[case][column]) for case in order]
        positions = [i + (index - 1) * 0.315 for i in range(len(order))]
        bars = ax.bar(positions, values, width=0.30, color=color, label=name)
        labels_on_bars = ax.bar_label(bars, fmt="%g", padding=2, fontsize=7)
        # Leave a small gap between adjacent labels on equally tall bars.
        for label in labels_on_bars:
            label.set_position(((-1.5, 1.5, 0)[index], 2))

    ax.set_xticks(range(len(order)), [row["label"] for row in labels],
                  rotation=37, ha="right", rotation_mode="anchor")
    ax.set_xlim(-0.6, len(order) - 0.4)
    ax.margins(y=0.16)
    ax.set_ylim(bottom=0)
    ax.set_ylabel("Count")
    ax.tick_params(axis="x", length=0)
    ax.grid(axis="y", linewidth=0.5, color="#d6dce0")
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncol=3, frameon=False,
              columnspacing=1.1, fontsize=8, borderaxespad=0)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=CENSUS)
    parser.add_argument("--labels", type=Path, default=LABELS)
    parser.add_argument("--output", type=Path, default=ROOT / "figures/access-fusion.pdf")
    args = parser.parse_args()
    plot(args.input, args.labels, args.output)
