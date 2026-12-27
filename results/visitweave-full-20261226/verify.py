"""Offline checks for this E2E checkpoint and the separate OpenMRS timing runs."""
import csv
import hashlib
import json
import math
import shutil
import statistics
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

if not __debug__:
    raise RuntimeError("Assertions required")
root = Path(__file__).resolve().parent
e = root / "e2e"


def rows(name):
    with (e / name).open() as f:
        return list(csv.DictReader(f))


for line in (e / "SHA256SUMS").read_text().splitlines():
    digest, filename = line.split(maxsplit=1)
    assert hashlib.sha256((e / filename).read_bytes()).hexdigest() == digest
config = json.loads((e / "e2e-config.json").read_bytes())
for name, digest in config["overlay_sha256"].items():
    module = root / "reproduction/visitweave-e2e-native-20261226" / (name + ".py")
    assert hashlib.sha256(module.read_bytes()).hexdigest() == digest
receipts = rows("e2e-receipts.csv")
assert len({r["archive_sha256"] for r in receipts}) == 336
assert Counter(r["stage"] for r in receipts) == {"main": 252, "pilot": 84}
ops = defaultdict(float)
for r in rows("results/operations.csv"):
    if r["phase"] == "evaluation":
        ops[r["app"], r["arm"], r["repeat"], r["wf"]] += float(r["http_ms"])
assert len(ops) == 252 * 8
means = defaultdict(dict)
for r in rows("results/e2e-process.csv"):
    key = r["app"], r["arm"], r["repeat"]
    values = [v for k, v in ops.items() if k[:3] == key]
    assert len(values) == 8 and math.isclose(statistics.mean(values), float(r["e2e_ms"]))
    means[key[:2]][key[2]] = statistics.mean(values)
assert len(means) == 84
for r in rows("results/e2e.csv"):
    group = means.pop((r["app"], r["arm"]))
    assert len(group) == 3 and math.isclose(statistics.mean(group.values()), float(r["e2e_ms"]))
assert not means
name = "visitweave-openmrs-overhead-20261226"
with tempfile.TemporaryDirectory() as tmp:
    scripts = Path(tmp) / "reproduction" / name
    results = Path(tmp) / "project-notes/measurements" / name
    shutil.copytree(root / "reproduction" / name, scripts)
    shutil.copytree(root / "openmrs", results)
    outputs = ["timing1/requests.csv", "timing1/breakdown.csv", "timing2/base/detail.csv",
               "timing2/base/statement-forms.json"]
    for f in outputs:
        (results / f).unlink()
    for filename, run in [("phases.py", "timing1"), ("details.py", "timing2")]:
        subprocess.run([sys.executable, "-B", str(scripts / filename), run], check=True,
                       stdout=subprocess.DEVNULL)
    for f in outputs:
        assert (results / f).read_bytes() == (root / "openmrs" / f).read_bytes(), f
print("Verified 336 receipts, 252 E2E processes, 84 group means and both OpenMRS timing breakdowns.")
