"""Plot end-to-end workflow time for the three runtime modes and export the values used for the bars and whiskers."""

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter

ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "evidence/2026-12-06-recursive-prediction-current-runtime/process-vectors.csv"
CORE12 = {
    "daytrader/holdings100": "DayTrader (100)",
    "jdrive255": "JDrive",
    "deep/assembly_bom/larger": "Assembly BOM",
    "deep/clinical_rounds/larger": "Clinical rounds",
    "deep/curriculum_modules/larger": "Curriculum modules",
    "deep/energy_distribution/larger": "Energy distribution",
    "deep/escalation_org/larger": "Escalation org",
    "deep/incident_causality/larger": "Incident causality",
    "deep/legal_evidence/larger": "Legal evidence",
    "deep/network_faults/larger": "Network faults",
    "deep/supply_provenance/larger": "Supply provenance",
    "deep/watershed_reaches/larger": "Watershed reaches",
}
APPLICATIONS = {
    **CORE12,
    "openmrs-concept-set/moderate": "OpenMRS (381 nodes)",
    "openmrs-concept-set/larger": "OpenMRS (1,533 nodes)",
    "keycloak-attribute-inheritance/moderate": "Keycloak",
}
MODES = [
    ("off", "Off", "#48677e"),
    ("base", "TTG Base", "#c26b36"),
    ("adaptive", "TTG Adaptive", "#518879"),
]


def read_measurements(table):
    with table.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    cases = {r["case_id"]: r for r in rows}
    if len(cases) != len(rows) or cases.keys() != CORE12.keys():
        raise ValueError(f"{table} must contain one row for each core12 fixture")

    records = []
    for case, label in CORE12.items():
        row = cases[case]
        for key, mode, _ in MODES:
            points = json.loads(row[f"{key}_process_means_ms"])
            if len(points) != 3 or not all(math.isfinite(p) and p > 0 for p in points):
                raise ValueError(f"Expected three positive process means for {case}, {mode}")
            value = float(row[f"{key}_ms"])
            if not math.isclose(value, mean(points), rel_tol=1e-12):
                raise ValueError(f"Inconsistent process mean for {case}, {mode}")
            records.append(dict(case_id=case, application=label, mode=mode, mean_ms=value,
                                min_process_mean_ms=min(points), max_process_mean_ms=max(points)))
    return records


def read_workflows(table):
    """Aggregate evaluation workflows from each of the three fresh processes."""
    samples = defaultdict(dict)
    with table.open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            case = row["case"]
            if row["phase"] != "evaluation":
                continue
            key = (case, row["mode"], int(row["repeat"]))
            index = int(row["workflow_within_phase"])
            value = float(row["http_ms"])
            if index in samples[key] or not math.isfinite(value) or value <= 0:
                raise ValueError(f"Invalid or duplicate workflow {key}, {index}")
            samples[key][index] = value

    records = []
    for case, label in APPLICATIONS.items():
        for key, mode, _ in MODES:
            points = []
            for repeat in range(3):
                workflows = samples.pop((case, key, repeat), {})
                if workflows.keys() != {0, 1, 2}:
                    raise ValueError(f"Incomplete evaluation for {case}, {mode}, repeat {repeat}")
                points.append(mean(workflows.values()))
            records.append(dict(case_id=case, application=label, mode=mode, mean_ms=mean(points),
                                min_process_mean_ms=min(points), max_process_mean_ms=max(points)))
    if samples:
        raise ValueError(f"Unexpected evaluation cells: {list(samples)}")
    return records


def plot(records, output, modes=None):
    if modes is None:
        modes = MODES
    bar_spacing = .93 / len(modes)
    plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42})
    apps = list(dict.fromkeys(row["application"] for row in records))
    fig, ax = plt.subplots(figsize=(max(9.5, len(apps) * .77), 4.0), layout="constrained")
    labels = []
    for index, (_, mode, color) in enumerate(modes):
        rows = [row for row in records if row["mode"] == mode]
        means = [r["mean_ms"] for r in rows]
        errors = [[r["mean_ms"] - r["min_process_mean_ms"] for r in rows],
                  [r["max_process_mean_ms"] - r["mean_ms"] for r in rows]]
        bars = ax.bar([i + (index - (len(modes) - 1) / 2) * bar_spacing for i in range(len(rows))], means, width=bar_spacing - .01,
                      color=color, label=mode.removeprefix("TTG "), yerr=errors,
                      error_kw={"ecolor": "#262626", "elinewidth": .7, "capsize": 1.5})
        labels.extend(ax.bar_label(bars, fmt="%.1f", padding=2, fontsize=7))

    ax.set_ylabel("Mean workflow HTTP time (ms)")
    ax.set_ylim(bottom=0, top=max(r["max_process_mean_ms"] for r in records) * 1.12)
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set_xticks(range(len(apps)), apps,
                  rotation=37, ha="right", rotation_mode="anchor")
    ax.set_xlim(-.62, len(apps) - .38)
    ax.tick_params(axis="x", length=0)
    ax.grid(axis="y", linewidth=.5, color="#d6dce0")
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="upper left", ncol=len(modes), frameon=False)

    # Preserve horizontal numbers and their bar centers when adjacent means are close.
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    placed = []
    for label in sorted(labels, key=lambda item: item.xy[1]):
        bounds = label.get_window_extent(renderer).expanded(1.08, 1.18)
        for prior in sorted(placed, key=lambda box: box.y1):
            if bounds.overlaps(prior):
                shift = prior.y1 - bounds.y0 + 1
                label.set_y(label.get_position()[1] + shift * 72 / fig.dpi)
                bounds = bounds.translated(0, shift)
        placed.append(bounds)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--workflows", type=Path, default=VECTORS, help="Workflow-level timing CSV")
    sources.add_argument("--input", type=Path, help="Archived core12 summary CSV")
    parser.add_argument("--output", type=Path, default=ROOT / "figures/e2e-workflows.pdf")
    parser.add_argument("--csv", type=Path, default=ROOT / "evidence/e2e-workflows.csv")
    args = parser.parse_args()
    records = read_measurements(args.input) if args.input else read_workflows(args.workflows)
    plot(records, args.output)
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
