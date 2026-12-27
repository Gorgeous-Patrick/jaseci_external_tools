"""Verify the provisional ranking tables offline without importing the lab stack."""
import csv
import hashlib
import math
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

if not __debug__:
    raise RuntimeError("Run with assertions enabled")
root = Path(__file__).resolve().parent
rank = "visitweave-rank-20261226"
data = root / "project-notes/measurements" / rank
code = root / "reproduction"
for line in (root / "SHA256SUMS").read_text().splitlines():
    digest, path = line.split("  ", 1)
    assert hashlib.sha256((root / path).read_bytes()).hexdigest() == digest, path
subprocess.run([sys.executable, "-B", code / "visitweave-fused-rows-20261226/test_inline.py",
                "Tests.test_occurrences", "Tests.test_empty", "Tests.test_reject",
                "Tests.test_visit"], check=True)


def read(name):
    with (data / name).open(newline="") as f:
        return list(csv.DictReader(f))


def same(x, y):
    assert math.isclose(float(x), float(y), abs_tol=1e-8), (x, y)


requests = read("requests.csv")
assert len(requests) == 1782
evaluated = [r for r in requests if r["phase"] == "evaluation"]
assert len(evaluated) == 1296
groups = defaultdict(list)
for r in evaluated:
    groups[r["process"], int(r["wf"]) - 3].append(r)
wf = read("workflows.csv")
assert len(groups) == len(wf) == 44 * 8
means = defaultdict(lambda: defaultdict(list))
for row in wf:
    p = row["process"]
    batch = groups.pop((p, int(row["eval"])))
    for key, columns in {"cpt": ["cpt"], "e2e": ["http"], "exchanges": ["fg", "bg"],
                         "new_sql_per_workflow": ["direct"], "statement_count": ["statements"]}.items():
        total = sum(float(r[c]) for r in batch for c in columns)
        if key in row:
            same(total, row[key])
        means[p][key].append(total)
values = defaultdict(dict)
points = read("results.csv")
assert len(points) == len(means) == 44
for point in points:
    metrics = means.pop(point["process"])
    for key, samples in metrics.items():
        assert len(samples) == 8
        same(statistics.mean(samples), point[key])
    for version in ("stock", "fast"):
        if point["implementation"] in ("shared", version):
            for key in ("cpt", "e2e"):
                values[point["app"], key, version][point["mode"]] = float(point[key])
orders = read("orders.csv")
assert len(orders) == 14 and sum(o["changed"] == "True" for o in orders) == 3
for order in orders:
    for col, version in (("old", "stock"), ("new", "fast")):
        times = values.pop((order["app"], order["metric"], version))
        assert len(times) == 4
        assert " < ".join(sorted(times, key=times.get)) == order[col]
    assert str(order["old"] != order["new"]) == order["changed"]
assert not values
rendered = subprocess.check_output([sys.executable, "-B", code / rank / "tables.py"])
assert rendered == (data / "tables.md").read_bytes()
assert rendered.strip() in (data / "REPORT-zh.md").read_bytes()
print("Verified 44 short-test processes, 352 evaluation workflows and 14 rankings.")
