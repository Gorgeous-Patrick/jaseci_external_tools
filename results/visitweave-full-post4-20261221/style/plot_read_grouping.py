"""Figure 4: read grouping per workflow."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
ABBREVIATIONS = {
    "daytrader": "DT",
    "jdrive": "JD",
    "assembly_bom": "BOM",
    "clinical_rounds": "CR",
    "curriculum_modules": "CM",
    "energy_distribution": "ED",
    "escalation_org": "EO",
    "incident_causality": "IC",
    "legal_evidence": "LE",
    "network_faults": "NF",
    "supply_provenance": "SP",
    "watershed_reaches": "WR",
    "openmrs_concept_set": "MRS",
    "keycloak_attribute_inheritance": "KC",
    "erpnext_cost_rollup": "ERP",
    "openfga_check": "FGA",
    "atlas_lineage": "ATL",
    "typo3_menu": "T3",
    "contao_navigation": "CT",
    "jdrive_rw": "JD-RW",
    "openfga_rw": "FGA-RW",
}
SERIES = (
    ("Native reads", "#48677e"),
    ("Within-call groups", "#78a89a"),
    ("Base block starts", "#bd602f"),
    ("Adaptive region starts", "#8064a2"),
)


def execution_counts(evidence, *, demand=False):
    cases = [r for r in json.loads((evidence / "current-e2e-performance.json").read_text())
             if r["mode"] == "off"]
    with (evidence / "current-access-fusion.csv").open(newline="") as source:
        groups = list(csv.DictReader(source))
    by_case = {r["case"]: r for r in groups}
    if len(cases) != len(groups) or len(cases) != len(by_case) or {r["case_id"] for r in cases} != by_case.keys():
        raise ValueError("The access counts and E2E inputs must cover the same distinct workloads")

    with (evidence / "current-large-db/regions/region-counts.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    regions = {(x["case_id"], x["mode"]): x for x in rows}
    if len(regions) != len(rows) or set(regions) != {
        (c, m) for c in by_case for m in ("off", "base", "adaptive", "adaptive-one")
    }:
        raise ValueError("Incomplete or duplicate region counts")
    records = []
    for case in cases:
        row = by_case[case["case_id"]]
        raw, within, across = (int(row[key]) for key in
                               ("native_accesses", "intra_effective_units", "dynamic_effective_units"))
        if (row["mode"] != "base-wait" or int(row["n_workflows_per_mode"]) != 1
                or int(row["intra_unknown_accesses"]) or int(row["dynamic_unknown_accesses"])
                or within != int(row["intra_groups"]) + int(row["intra_singleton_accesses"])
                or across != int(row["dynamic_sqlblocks"]) + int(row["dynamic_singleton_accesses"])):
            raise ValueError(f"Invalid grouping counts for {case['case_id']}")
        label = ABBREVIATIONS[case["app"]]
        base, adaptive = (regions[case["case_id"], m] for m in ("base", "adaptive"))
        blocks = int(row["dynamic_sqlblocks"])
        for r in (base, adaptive):
            if (r["app"] != case["app"] or int(r["reference_blocks"]) != blocks
                    or not 0 <= float(r["dynamic_regions"]) <= blocks
                    or abs(float(r["inclusive_region_starts"]) - float(r["tagged_region_starts"])
                           - float(r["block_only_starts"])) > 1e-8):
                raise ValueError(f"Invalid region counts for {label}")
        if demand:
            records.append((label, raw, within, blocks, float(adaptive["dynamic_regions"])))
        else:
            records.append((label, raw, within, float(base["inclusive_region_starts"]),
                            float(adaptive["inclusive_region_starts"])))
    return records


def read_counts(evidence):
    with (evidence / "current-large-db/graph-counts/graph-counts.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    cases = [(r["app"], r["case_id"]) for r in json.loads(
        (evidence / "current-e2e-performance.json").read_text()) if r["mode"] == "off"]
    if len(rows) != len(ABBREVIATIONS) or [(r["app"], r["case_id"]) for r in rows] != cases:
        raise ValueError("Graph counts must match the ordered E2E workloads")
    records = []
    for row in rows:
        raw, within, blocks, regions = (int(row[k]) for k in
                                         ("accesses", "within_call", "sqlblocks", "sqlregions"))
        if not raw >= within >= blocks >= regions > 0:
            raise ValueError(row["case_id"])
        records.append((ABBREVIATIONS[row["app"]], raw, within, blocks, regions))
    return records


def plot(evidence, output, *, log_scale=True, demand=False, starts=False):
    if starts and demand:
        raise ValueError("Choose only one runtime diagnostic")
    series = list(SERIES)
    if starts or demand:
        records = execution_counts(evidence, demand=demand)
        stem = "access-fusion-demand" if demand else "access-fusion-starts"
        if demand:
            series[2] = ("Demanded SQL blocks", SERIES[2][1])
            series[3] = ("Adaptive demand regions", SERIES[3][1])
    else:
        records = read_counts(evidence)
        series[2] = ("SQL blocks", SERIES[2][1])
        series[3] = ("SQL regions", SERIES[3][1])
        stem = "access-fusion"
    plt.rcParams.update({"font.size": 8.5, "pdf.fonttype": 42, "svg.fonttype": "none"})
    height = 3.6 if starts or demand else 2.15
    fig, ax = plt.subplots(figsize=(8.1, height), layout="constrained")
    for index, (name, color) in enumerate(series):
        values = [record[index + 1] for record in records]
        positions = [i + (index - 1.5) * .225 for i in range(len(records))]
        ax.bar(positions, values, width=.217, color=color, label=name)
        for pos, v in zip(positions, values):
            if v == 0:
                ax.annotate("0", (pos, 0), xytext=(0, 1), textcoords="offset points",
                            ha="center", va="bottom", color=color, fontsize=7)
    ax.set_xticks(range(len(records)), [row[0] for row in records], rotation=30,
                  ha="right", rotation_mode="anchor")
    ax.set_xlim(-.6, len(records) - .4)
    ax.margins(y=.16)
    if log_scale and not (starts or demand):
        ax.set_yscale("log")
        ax.set_ylim(bottom=.5, top=1.2 * max(4000, max(max(r[1:]) for r in records)))
        ax.set_yticks([1, 10, 100, 1000, 4000], ["1", "10", "100", "1,000", "4,000"])
        ax.set_ylabel("Count (log scale)")
    elif log_scale:
        ax.set_yscale("symlog", linthresh=1)
        ax.set_ylim(bottom=0)
        ticks = [0, 1, 10, 100, 1000, 4000]
        ax.set_yticks(ticks, [f"{value:,}" for value in ticks])
        ax.set_ylabel("Count (linear to 1, then log scale)")
    else:
        ax.set_ylim(bottom=0)
        ax.set_ylabel("Count")
    ax.tick_params(axis="x", length=0)
    ax.grid(axis="y", linewidth=.5, color="#d6dce0")
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncol=4, frameon=False,
              columnspacing=.9, fontsize=8, borderaxespad=0)

    output.mkdir(parents=True, exist_ok=True)
    for extension in ("pdf", "svg", "png"):
        fig.savefig(output / f"{stem}.{extension}")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "figures")
    parser.add_argument("--log-scale", action=argparse.BooleanOptionalAction, default=True, help="Use a logarithmic count axis (runtime diagnostics retain zero).")
    args = parser.parse_args()
    for options in ({}, {"starts": True}, {"demand": True}):
        plot(ROOT / "evidence", args.output_dir, log_scale=args.log_scale, **options)
