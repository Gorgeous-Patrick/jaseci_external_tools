"""Render the 17-case dynamic Access/group-count comparison from a frozen CSV.

This is presentation-only. It reads the supplied per-workflow count export; it
does not inspect Jac, SQL, performance summaries, templates, or job counts.
Unknown and uncovered values remain visible and are never replaced by static
catalog counts. Import matplotlib only when the renderer is explicitly run.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


REQUIRED = (
    "case_id", "app", "scale", "native_accesses", "intra_groups",
    "intra_uncovered_accesses", "dynamic_sqlblocks",
    "dynamic_uncovered_accesses", "evidence_status",
)
METRICS = (
    ("native_accesses", "Access", "#4c78a8"),
    ("intra_groups", "Strict intra groups", "#f2a541"),
    ("dynamic_sqlblocks", "Certified block/member units", "#54a27b"),
)
OPTIONAL_COUNTS = ("intra_unknown_accesses", "dynamic_unknown_accesses")


def _count(value: str | None, field: str, row_number: int) -> int | None:
    if value is None or value.strip().lower() in {"", "unknown", "null", "none", "na"}:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"row {row_number}: {field} must be a nonnegative integer or unknown") from exc
    if number < 0:
        raise ValueError(f"row {row_number}: {field} cannot be negative")
    return number


def read_rows(csv_path: Path) -> list[dict]:
    with csv_path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        missing = [field for field in REQUIRED if field not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("CSV is missing required columns: " + ", ".join(missing))
        rows = []
        optional = set(OPTIONAL_COUNTS).intersection(reader.fieldnames or [])
        seen = set()
        for row_number, raw in enumerate(reader, 2):
            case_id = (raw.get("case_id") or "").strip()
            if not case_id:
                raise ValueError(f"row {row_number}: empty case_id")
            if case_id in seen:
                raise ValueError(f"row {row_number}: duplicate case_id {case_id!r}")
            seen.add(case_id)
            item = {key: (raw.get(key) or "").strip() for key in REQUIRED}
            item.update({key: (raw.get(key) or "").strip() for key in optional})
            item["case_id"] = case_id
            item["evidence_status"] = item["evidence_status"] or "unknown"
            for field in REQUIRED[3:8]:
                item[field] = _count(raw.get(field), field, row_number)
            for field in optional:
                item[field] = _count(raw.get(field), field, row_number)
            rows.append(item)
    if len(rows) != 17:
        raise ValueError(f"Expected the frozen 17-case inventory; found {len(rows)} rows")
    candidates = [r for r in rows if r["case_id"].startswith("conditional-business/")]
    if len(candidates) != 3:
        raise ValueError(f"Expected 14 suitable cases and 3 conditional candidates; found {17-len(candidates)} and {len(candidates)}")
    if sum("jdrive" in (r["case_id"] + " " + r["app"]).lower()
           and "255" in (r["case_id"] + " " + r["app"] + " " + r["scale"])
           for r in rows) != 1:
        raise ValueError("Expected exactly one JDrive 255-node larger case")
    if sum("daytrader" in (r["case_id"] + " " + r["app"]).lower()
           and "100" in (r["case_id"] + " " + r["app"] + " " + r["scale"])
           and "50" in (r["case_id"] + " " + r["app"] + " " + r["scale"])
           for r in rows) != 1:
        raise ValueError("Expected exactly one DayTrader 100-holding/50-symbol larger case")
    # Deep inputs in this inventory must be the larger scale; JDrive and
    # DayTrader are the two explicitly selected non-Deep large workloads.
    wrong_deep = [r["case_id"] for r in rows
                  if r["case_id"].startswith("deep/") and "larger" not in r["scale"].lower()]
    if wrong_deep:
        raise ValueError("Only larger Deep cases belong in this figure: " + ", ".join(wrong_deep))
    return rows


def _display_case(row: dict) -> str:
    label = row["case_id"].replace("deep/", "").replace("conditional-business/", "")
    label = label.replace("_", " ").replace("/larger", " (larger)")
    if row["scale"] and row["scale"].lower() not in label.lower():
        label += f" · {row['scale']}"
    if row["case_id"].startswith("conditional-business/"):
        label += " [candidate]"
    status = row["evidence_status"].strip()
    if status.lower() not in {"complete", "complete_workflow", "accepted_complete"}:
        label += f" [{status or 'evidence status unknown'}]"
    return label


def render(rows: list[dict], output_prefix: Path) -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    labels = [_display_case(row) for row in rows]
    height = max(9.0, 0.36 * len(rows) + 2.8)
    fig, axes = plt.subplots(1, 3, figsize=(15.5, height), sharey=True)
    y_positions = list(range(len(rows)))

    for metric_index, (field, title, color) in enumerate(METRICS):
        ax = axes[metric_index]
        component_rows = []
        for row in rows:
            if field == "native_accesses":
                component_rows.append((row[field], 0, 0, 0))
            else:
                fallback_field = ("intra_uncovered_accesses" if field == "intra_groups"
                                  else "dynamic_uncovered_accesses")
                unknown_field = ("intra_unknown_accesses" if field == "intra_groups"
                                 else "dynamic_unknown_accesses")
                fallback = row[fallback_field]
                unknown = row.get(unknown_field)
                if unknown is None and row["evidence_status"].lower() in {
                        "complete", "complete_workflow", "accepted_complete"}:
                    unknown = 0
                component_rows.append((row[field], fallback, unknown, 0))
        known_totals = []
        for first, second, _, _ in component_rows:
            if type(first) is int and type(second) is int:
                known_totals.append(first + second)
            elif type(first) is int:
                known_totals.append(first)
            elif type(second) is int:
                known_totals.append(second)
        xmax = max(known_totals, default=1)
        ax.set_xlim(0, max(1, xmax * 1.62))
        for y, row in zip(y_positions, rows):
            first, fallback, unknown, _ = component_rows[y]
            if field == "native_accesses":
                if first is None:
                    ax.barh(y, max(1, xmax * 0.035), height=0.58, facecolor="white",
                            edgecolor=color, hatch="////", linewidth=0.8)
                    ax.text(max(1, xmax * 0.055), y, "unknown", va="center", fontsize=7,
                            color="#555555")
                elif first == 0:
                    ax.plot([0], [y], marker="|", markersize=8, color=color, markeredgewidth=1.5)
                    ax.text(max(1, xmax * 0.025), y, "0", va="center", fontsize=7, color=color)
                else:
                    ax.barh(y, first, height=0.58, color=color, alpha=0.92)
                    ax.text(first + max(0.5, xmax * 0.018), y, f"{first:,}", va="center", fontsize=7)
            else:
                cursor = 0
                components_known = type(first) is int and type(fallback) is int
                if components_known:
                    if first > 0:
                        ax.barh(y, first, left=cursor, height=0.58, color=color, alpha=0.92)
                        cursor += first
                    if fallback > 0:
                        ax.barh(y, fallback, left=cursor, height=0.58, facecolor="white",
                                edgecolor=color, hatch="////", linewidth=0.8)
                        cursor += fallback
                elif type(first) is int:
                    cursor = first
                    if first > 0:
                        ax.barh(y, first, height=0.58, color=color, alpha=0.92)
                elif type(fallback) is int:
                    cursor = fallback
                    if fallback > 0:
                        ax.barh(y, fallback, height=0.58, facecolor="white",
                                edgecolor=color, hatch="////", linewidth=0.8)
                total_known = components_known and unknown == 0
                if total_known and cursor == 0:
                    ax.plot([0], [y], marker="|", markersize=8, color=color, markeredgewidth=1.5)
                if unknown is None or (type(unknown) is int and unknown > 0) or not components_known:
                    ax.plot([cursor], [y], marker="|", markersize=10, color="#222222", markeredgewidth=1.2)
                    ax.text(cursor + max(0.5, xmax * 0.018), y,
                            f"{first if first is not None else '?'} + "
                            f"{fallback if fallback is not None else '?'}"
                            + (f" + ?({unknown})" if type(unknown) is int and unknown > 0 else " + ?"),
                            va="center", fontsize=6.5, color="#333333")
                else:
                    ax.text(cursor + max(0.5, xmax * 0.018), y,
                            f"{first:,} + {fallback:,} = {cursor:,}",
                            va="center", fontsize=6.5, color="#333333")

        shown_title = title if metric_index == 0 else f"{title}: effective read units"
        ax.set_title(shown_title, fontsize=10, pad=10)
        ax.set_xlabel("count per complete workflow")
        if metric_index == 0:
            ax.set_yticks(y_positions, labels)
        else:
            ax.tick_params(axis="y", labelleft=False)
        ax.invert_yaxis()
        ax.grid(axis="x", color="#d9d9d9", linewidth=0.5, alpha=0.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0, labelsize=7)

    fig.suptitle("Dynamic native Accesses and grouped coverage", fontsize=14, y=0.985)
    fig.text(0.5, 0.032,
             "Solid = certified group; hatched = remaining native Access singleton. "
             "Labels preserve group + singleton = effective units; ? stays unknown. "
             "Same complete workflow; static templates/jobs are never substituted.\n"
             "Tree = bound runtime instance; finite = exact member-proved Access execution, "
             "which need not launch a worker or SQL statement.",
             ha="center", fontsize=8)
    fig.legend(handles=[
        Patch(facecolor=METRICS[0][2], label="Native Accesses"),
        Patch(facecolor=METRICS[1][2], label="Certified intra groups"),
        Patch(facecolor=METRICS[2][2], label="Certified block/member units"),
        Patch(facecolor="white", edgecolor="#555555", hatch="////", label="Native singleton fallback"),
        Patch(facecolor="white", edgecolor="#222222", hatch="", label="Unknown / unresolved"),
    ], loc="upper center", bbox_to_anchor=(0.5, 0.955), ncol=5, frameon=False, fontsize=7.5)
    fig.subplots_adjust(left=0.27, right=0.985, bottom=0.12, top=0.88, wspace=0.23)

    output_prefix.parent.mkdir(parents=True, exist_ok=True)
    outputs = [output_prefix.with_suffix(".png"), output_prefix.with_suffix(".pdf")]
    for path in outputs:
        fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("counts_csv", type=Path, help="Frozen per-case dynamic count CSV")
    parser.add_argument("output_prefix", type=Path, help="Output path without extension")
    args = parser.parse_args()
    rows = read_rows(args.counts_csv)
    outputs = render(rows, args.output_prefix)
    receipt = {
        "source_csv": str(args.counts_csv.resolve()),
        "source_sha256": __import__("hashlib").sha256(args.counts_csv.read_bytes()).hexdigest(),
        "rows": len(rows),
        "case_ids": [r["case_id"] for r in rows],
        "outputs": [str(p.resolve()) for p in outputs],
        "metric_semantics": {
            "native_accesses": "actual native Access count in the selected complete workflow",
            "intra_groups": "actual strict intra grouping count; separate uncovered Access count annotation",
            "dynamic_sqlblocks": "certified block/member execution units: tree entries are bound instances; finite entries require exact Access/member proof; fallbacks remain separate",
            "unknown": "retained as unknown; no static template/job substitution",
        },
    }
    args.output_prefix.with_name(args.output_prefix.name + "-receipt.json").write_text(
        json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
