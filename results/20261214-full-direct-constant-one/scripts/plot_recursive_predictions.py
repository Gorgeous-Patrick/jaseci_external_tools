"""Render the compact Figure 6: one aggregate Brier score per fixture.

Pool scored calls across operations within each process, then average process
scores equally. --details retains the original operation-level four-panel plot.
--archives DIR rebuilds the Keycloak CSV from the three verified archived runs.
Outputs a PDF, PNG, aggregate CSV and process CSV; no model/runtime execution.
"""

import argparse
import csv
import hashlib
import json
import math
import tarfile
from collections import defaultdict
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evidence/2026-12-06-recursive-prediction-current-runtime"
REQUESTS = ROOT / "evidence/keycloak-continuation-requests.csv"
KEYCLOAK = "keycloak-attribute-inheritance/moderate"
OPS = ("near", "distant", "absent", "aggregate")
ARCHIVES = {
    0: ("cell-33c8027a82cb4b0e85e72b6256c89df1.tar.xz", "e756625fe75cc9a47feca72064601fcc0a5af3122b59063e866eb318105be9b1"),
    1: ("cell-0a70e75238ea4e76b5e6e0117ab4f4d4.tar.xz", "03ef884b06ab7332d693f491cd5f5c4b27dd66717955e81b4a2b10ae07d51957"),
    2: ("cell-2b25ee58dc554182a5b0eb862796cf06.tar.xz", "3dab4536e84389f1c837357ceb8e43bb86bef10709f030b529582750d0b3370a"),
}


def checked_json(raw, digest):
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Unexpected contents for record {digest}")
    return json.loads(raw)


def collect_requests(path):
    runs = json.loads((DATA / "performance-analysis-v1/summary.json").read_text())["processes"]
    output = []
    for proc in runs:
        if proc["case"] != KEYCLOAK or proc["mode"] != "adaptive":
            continue
        repeat = proc["repeat"]
        name, digest = ARCHIVES[repeat]
        archive = path / name
        if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Archive hash mismatch for {name}")
        with tarfile.open(archive) as source:
            summary_hash = proc["summary"]["sha256"]
            summary = checked_json(source.extractfile("sample/summary.json").read(), summary_hash)
            block_hash = summary["block_evidence"]["sha256"]
            evidence = checked_json(source.extractfile("sample/block-evidence.json").read(), block_hash)
        assert summary["native_and_physical_oracles_passed"] and evidence["actual_mode"] == "adaptive"
        catalog_hash = proc["catalog"]["sha256"]
        catalog = checked_json((DATA / "records" / (catalog_hash + ".json")).read_bytes(), catalog_hash)
        regions = [r for w in catalog["walkers"] for r in w["regions"].values()
                   if r.get("forecast_target") == "continuation" and r.get("helper") == "group_values"]
        region, = regions
        forecasts = defaultdict(list)
        for job in evidence["job_events"]:
            if job["kind"] != "background_sql_job" or job["phase"] != "submitting":
                continue
            event = job["native_event"]
            if event.get("sql_region_id") != region["region_id"]:
                continue
            assert event["phase"] == "submitting" and event["sql_block_id"] == region["entry_block"]
            assert event["request_id"] == job["native_request_id"]
            forecasts[job["origin_request_id"]].append((event["transition_mean"], event["transition_samples"]))

        scopes = {scope["request_id"]: scope for scope in evidence["mechanism"]["scopes"]}
        assert len(scopes) == len(evidence["mechanism"]["scopes"])
        history = defaultdict(lambda: [0, 0])
        for workflow in summary["workflows"]:
            for req in workflow["business_requests"]:
                rid, op = req["request_id"], req["operation_id"]
                traces = scopes.pop(rid)["call_traces"]
                jobs = forecasts.pop(rid, [])
                n = y = 0
                p = samples = None
                if traces:
                    trace, = traces
                    n, y = trace["invocations"], trace["recursive_calls"]
                    assert trace["target"] == "continuation" and not trace["censored"]
                    assert trace["trained"] == n and 0 <= y <= n and n > 0
                    # Each invocation has at most one parent call. Its continuation is
                    # still unknown at the entry-block read, including for a root group.
                    (p, samples), = set(jobs)
                    seen, continued = history[op]
                    assert seen == samples and seen + n <= 4096
                    assert math.isclose(p, continued / seen if seen >= 16 else 1)
                    history[op] = [seen + n, continued + y]
                else:
                    assert op == "local" and not jobs
                output.append(dict(repeat=repeat, phase=workflow["phase"], workflow=workflow["index"],
                                   operation=op, request_id=rid, submissions=len(jobs), forecast=p,
                                   previous_samples=samples, invocations=n, continuations=y,
                                   summary_sha256=summary_hash, block_evidence_sha256=block_hash))
        assert not scopes and not forecasts
    assert len(output) == 90
    return output


def keycloak_points(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["phase"] == "evaluation" and int(row["invocations"]):
            groups[row["operation"], int(row["repeat"])].append(row)
    result = []
    for op in OPS:
        processes = []
        for repeat in range(3):
            requests = groups.pop((op, repeat))
            assert len(requests) == 3
            trials = sum(int(r["invocations"]) for r in requests)
            predicted = observed = squared_error = 0.0
            for r in requests:
                p, n, y = float(r["forecast"]), int(r["invocations"]), int(r["continuations"])
                predicted += n * p
                observed += y
                squared_error += y * (1-p)**2 + (n-y) * p**2
            processes.append((predicted/trials, observed/trials, squared_error/trials, (trials-observed)/trials))
        result.append((op, *map(mean, zip(*processes))))
    assert not groups
    return result


def openmrs_points():
    with (DATA / "prediction-figure-v1/all-strata.csv").open() as stream:
        rows = {(r["case"].split("/")[-1], r["operation"]): r for r in csv.DictReader(stream)
                if r["phase"] == "evaluation" and int(r["processes"]) > 0}
    result = []
    for size, nodes in (("moderate", "381"), ("larger", "1,533")):
        for op in ("root", "shared"):
            r = rows[size, "expand_" + op]
            result.append((f"{op}\n{nodes} nodes", *(float(r[k]) for k in
                           ("mean_prediction", "observed_frequency", "brier", "constant1"))))
    return result


def plot(keycloak, output):
    plt.rcParams.update({"font.size": 8, "pdf.fonttype": 42})
    fig, axes = plt.subplots(2, 2, figsize=(7, 3.25), sharex="col", layout="constrained")
    for col, (title, data) in enumerate([("OpenMRS · reaches first read", openmrs_points()),
                                         ("Keycloak · calls parent group", keycloak)]):
        names, forecasts, observed, scores, constant = zip(*data)
        x = range(len(data))
        top, bottom = axes[:, col]
        top.set_title(title, fontsize=9)
        top.scatter([i-.07 for i in x], [100*p for p in forecasts], s=23, label="Forecast", color="#275a82")
        top.scatter([i+.07 for i in x], [100*p for p in observed], marker="x", s=26, label="Observed", color="#b4592f")
        bottom.bar([i-.17 for i in x], scores, .34, label="Model", color="#275a82")
        bottom.bar([i+.17 for i in x], constant, .34, label="Always predict 1", color="#9ba7af")
        top.set_ylim((95,101) if col == 0 else (40,105))
        bottom.set_ylim(bottom=0)
        bottom.set_xticks(list(x), names)
        for ax in (top, bottom):
            ax.set_axisbelow(True)
            ax.grid(axis="y", linewidth=.5, color="#d9dfe2")
            ax.spines[["top","right"]].set_visible(False)
            ax.tick_params(axis="x", length=0)
    axes[0, 0].set_ylabel("Event frequency (%)")
    axes[1, 0].set_ylabel("Brier score")
    axes[0, 0].legend(loc="lower left", frameon=False, ncol=2, fontsize=7)
    axes[1, 1].legend(loc="upper right", frameon=False, fontsize=7)
    fig.savefig(output)
    plt.close(fig)



AGGREGATE_COLUMNS = ("case", "label", "processes", "scored_calls", "scored_requests",
                     "unscored_requests", "brier", "constant_one_brier",
                     "mean_forecast", "observed_frequency")


def aggregate_points(openmrs, keycloak):
    """Use call-weighted process scores, never an unweighted mean of operations."""
    groups = defaultdict(list)
    for r in openmrs:
        if r["phase"] != "evaluation":
            continue
        n = int(r["scored_trials"] or 0)
        if n:
            assert r["status"] == "scored"
        else:
            assert r["status"] != "scored"
        groups[r["case_id"], int(r["repeat"])].append(
            (n, int(r["successes"] or 0), float(r["forecast_probability"]) if n else None))
    for r in keycloak:
        if r["phase"] == "evaluation":
            n = int(r["invocations"])
            groups[KEYCLOAK, int(r["repeat"])].append(
                (n, int(r["continuations"]), float(r["forecast"]) if n else None))
    process_rows = []
    for (case, repeat), requests in sorted(groups.items()):
        trials = successes = scored = 0
        error = reference = forecast = 0.0
        for n, y, p in requests:
            assert n >= 0 and 0 <= y <= n
            if not n:
                continue
            assert p is not None and math.isfinite(p) and 0 <= p <= 1
            trials += n
            successes += y
            scored += 1
            forecast += n*p
            error += y*(1-p)**2 + (n-y)*p*p
            reference += n-y
        assert trials > 0, (case, repeat, "No scored calls; do not invent zero error")
        process_rows.append(dict(case=case, repeat=repeat, scored_calls=trials,
            scored_requests=scored, unscored_requests=len(requests)-scored,
            brier=error/trials, constant_one_brier=reference/trials,
            mean_forecast=forecast/trials, observed_frequency=successes/trials))
    labels = {"openmrs-concept-set/moderate": "OpenMRS\n381 nodes",
              "openmrs-concept-set/larger": "OpenMRS\n1,533 nodes",
              KEYCLOAK: "Keycloak\n83 nodes"}
    cases = [case for case in labels if any(r["case"] == case for r in process_rows)]
    cases += sorted({r["case"] for r in process_rows} - set(cases))
    rows = []
    for case in cases:
        processes = [r for r in process_rows if r["case"] == case]
        assert {r["repeat"] for r in processes} == {0, 1, 2}, (case, "Incomplete process set")
        row = dict(case=case, label=labels.get(case, case), processes=len(processes))
        for k in ("scored_calls", "scored_requests", "unscored_requests"):
            row[k] = sum(r[k] for r in processes)
        for k in ("brier", "constant_one_brier", "mean_forecast", "observed_frequency"):
            row[k] = mean(r[k] for r in processes)
        rows.append(row)
    assert rows
    return rows, process_rows


def plot_aggregate(rows, output):
    plt.rcParams.update({"font.size": 8, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(max(3.5, 1.12*len(rows)), 2.55), layout="constrained")
    x = range(len(rows))
    for key, offset, label, color in [
        ("brier", -.18, "Adaptive", "#275a82"),
        ("constant_one_brier", .18, "Always predict 1", "#9ba7af"),
    ]:
        bars = ax.bar([i+offset for i in x], [r[key] for r in rows], .34,
                      label=label, color=color)
        ax.bar_label(bars, labels=[f"{r[key]:.5f}" for r in rows],
                     padding=3 if key == "brier" else 12, fontsize=6.5)
    ax.set_xticks(list(x), [r["label"] for r in rows])
    ax.set_ylabel("Brier score (lower is better)")
    ax.set_ylim(0, max(r[k] for r in rows for k in ("brier", "constant_one_brier"))*1.35)
    ax.set_axisbelow(True)
    ax.grid(axis="y", linewidth=.5, color="#d9dfe2")
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="x", length=0)
    ax.legend(frameon=False, fontsize=7, loc="upper left")
    fig.savefig(output)
    fig.savefig(output.with_suffix(".png"), dpi=200)
    plt.close(fig)


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, help="Directory containing the three frozen Keycloak archives")
    parser.add_argument("--details", action="store_true", help="Render original operation-level panels to a separate file")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    output = args.output or ROOT / "figures" / (
        "recursive-call-prediction-details.pdf" if args.details else "recursive-call-prediction.pdf")
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.archives:
        requests = collect_requests(args.archives)
        write_csv(REQUESTS, requests, list(requests[0]))
    with REQUESTS.open() as source:
        keycloak = list(csv.DictReader(source))
    if args.details:
        plot(keycloak_points(keycloak), output)
    else:
        with (DATA / "activation-accuracy-v1/request_scores.csv").open() as source:
            rows, processes = aggregate_points(list(csv.DictReader(source)), keycloak)
        csv_path = args.csv or ROOT / "evidence/recursive-call-prediction-aggregate.csv"
        write_csv(csv_path, rows, AGGREGATE_COLUMNS)
        write_csv(csv_path.with_name(csv_path.stem + "-processes.csv"), processes, list(processes[0]))
        plot_aggregate(rows, output)
    print(output)
