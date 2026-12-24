"""Validate the December 23 tables using only the Python standard library."""
import csv
import hashlib
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "results"
LARGE = DATA / "current-large-db"
MAIN = LARGE / "results"
SUPP = LARGE / "supplemental"


def check(value, detail):
    if not value:
        raise ValueError(detail)


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def key(row, fields):
    return tuple(row[field] for field in fields.split())


def rollup(rows, aggregates, fields, measures, n, repeats=3, index="repeat"):
    groups = defaultdict(dict)
    for row in rows:
        k = key(row, fields)
        idx = int(row[index])
        check(idx not in groups[k], ("duplicate", k, idx))
        groups[k][idx] = row
    check(len(aggregates) == len(groups) == n, (fields, n, len(aggregates), len(groups)))
    for row in aggregates:
        k = key(row, fields)
        g = groups.pop(k)
        check(len(g) == repeats, (k, len(g)))
        if index == "repeat":
            check(set(g) == {0, 1, 2}, k)
        for field, target in measures.items():
            value = statistics.mean(float(r[field]) for r in g.values())
            check(math.isclose(value, float(row[target]), rel_tol=1e-8, abs_tol=1e-8),
                  (k, field, value, row[target]))


def verify():
    lines = (DATA / "SHA256SUMS").read_text().splitlines()
    for line in lines:
        digest, path = line.split("  ", 1)
        check(hashlib.sha256((DATA / path).read_bytes()).hexdigest() == digest, path)
    status = json.loads((LARGE / "audit/validation.json").read_text())
    check(status["passed"] and status["fresh"] == 1610 and status["exit"] == 0, status)
    sizes = read(LARGE / "workload-sizes/workloads.csv")
    apps = {r["app"] for r in sizes}
    check(len(apps) == 21 and len({r["database_id"] for r in sizes}) == 19, "workloads")
    counts = read(LARGE / "graph-counts/graph-counts.csv")
    check({r["app"] for r in counts} == apps, "graph coverage")
    totals = [sum(int(r[k]) for r in counts) for k in
              ("accesses", "within_call", "sqlblocks", "sqlregions", "one_block_regions")]
    check(totals == [22784, 19124, 8488, 414, 381], totals)
    wf = read(MAIN / "workflows.csv")
    check(len(wf) == 2772, "E2E phases")
    rollup([r for r in wf if r["phase"] == "evaluation"], read(MAIN / "e2e-process.csv"),
           "app mode repeat", {"http_ms": "e2e_ms"}, 252, 8, "workflow")
    for name, dimensions, metrics, n in (
        ("e2e", "app mode", ["e2e_ms"], 84),
        ("prediction", "app", ["count_mse", "constant1_mse"], 5),
        ("dbtime", "app arm", ["protocol_union_ms", "server_ms"], 126),
        ("exchanges", "app arm", ["ready_messages", "sql_statements_sent"], 126),
    ):
        group = read(MAIN / (name + ".csv"))
        if name != "prediction":
            check({r["app"] for r in group} == apps, name)
        rollup(read(MAIN / (name + "-process.csv")), group, dimensions, {m: m for m in metrics}, n)
    deep = DATA / "2026-12-23-deep-dbtime/all21"
    for name in ("dbtime", "dbtime-process", "exchanges", "exchanges-process"):
        p = name + ".csv"
        check((deep / p).read_bytes() == (MAIN / p).read_bytes(), p)
    usage = read(MAIN / "usage-eval-workflows.csv")
    check(len(usage) == 4032, "usage")
    for r in usage:
        p, d, u, both = (int(r[k]) for k in ("P", "D", "U", "intersection"))
        check(0 <= u <= both <= min(p, d) and p-u == int(r["P_minus_U"]), r)
    proc = read(SUPP / "process.csv")
    check(sum(int(r["reused"]) for r in proc) == 45, "supplement reuse")
    dims = "app dimension point arm"
    rollup([r for r in read(SUPP / "workflows.csv") if r["phase"] == "evaluation"], proc,
           dims + " repeat", {"all_protocol_union_ms": "protocol_union_ms"}, 405, 3, "workflow_index")
    rollup(proc, read(SUPP / "aggregate.csv"), dims, {"protocol_union_ms": "protocol_union_ms"}, 135)
    print(f"Verified {len(lines)} hashes, 21 workloads, 84 E2E, 126 protocol, 135 sensitivity groups.")


if __name__ == "__main__":
    verify()
