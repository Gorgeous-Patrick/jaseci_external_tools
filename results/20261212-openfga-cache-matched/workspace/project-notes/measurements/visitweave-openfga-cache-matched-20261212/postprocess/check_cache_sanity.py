"""Post-stop, exact per-operation exchange matching and process-level HTTP means."""
import argparse
import collections
import csv
import hashlib
import json
import statistics
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('--classified', required=True, type=Path)
p.add_argument('--output', required=True, type=Path)
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=False)
rows = list(csv.DictReader((a.classified / 'requests.csv').open()))
by = {}
for r in rows:
    key = (r['arm'], int(r['repeat']), int(r['workflow']), r['operation_id'])
    assert key not in by
    by[key] = r
arms = ('sequelize', 'reformulator', 'jac-off', 'jac-adaptive-wait')
assert {r['arm'] for r in rows} == set(arms)
assert len(rows) == 4 * 3 * 8 * 4
relation = lambda r: int(r['id']) + int(r['combined'])
checks = []
for rep in range(3):
    for wf in range(3, 11):
        for op in ('direct', 'deep', 'deny', 'expired'):
            values = {arm: relation(by[(arm, rep, wf, op)]) for arm in arms[:3]}
            checks.append(dict(repeat=rep, workflow=wf, operation=op,
                               **values, passed=len(set(values.values())) == 1))
assert all(r['passed'] for r in checks), 'Preserve all data; relation-exchange parity failed'
performance = []
for arm in arms:
    points = []
    for rep in range(3):
        workflows = []
        for wf in range(3, 11):
            rr = [r for (ar, rp, w, op), r in by.items() if (ar, rp, w) == (arm, rep, wf)]
            assert len(rr) == 4
            workflows.append(dict(http_ms=sum(float(r['http_ms']) for r in rr),
                                  drain_control_ms=sum(float(r['drain_control_ms']) for r in rr)))
        points.append(dict(repeat=rep, **{k: statistics.mean(w[k] for w in workflows)
                                         for k in ('http_ms', 'drain_control_ms')}))
    performance.append(dict(arm=arm, n_processes=3, evaluation_workflows_per_process=8,
        http_operations_per_workflow=4, process_means=points,
        mean_http_ms=statistics.mean(r['http_ms'] for r in points),
        min_process_http_ms=min(r['http_ms'] for r in points),
        max_process_http_ms=max(r['http_ms'] for r in points),
        mean_drain_control_ms=statistics.mean(r['drain_control_ms'] for r in points)))
baseline = {r['arm']: r['mean_http_ms'] for r in performance}
for r in performance:
    parent = 'sequelize' if r['arm'] == 'reformulator' else 'jac-off' if r['arm'] == 'jac-adaptive-wait' else r['arm']
    r['relative_baseline'] = parent
    r['baseline_over_arm_speedup'] = baseline[parent] / r['mean_http_ms']
summary = dict(passed=True, matched_operation_pairs=len(checks),
    matched_workflows=24, matched_original_arms=['sequelize', 'jac-off'],
    generated_unchanged_arm_also_matches='reformulator',
    unit='Observed PostgreSQL ReadyForQuery exchanges; relationship-only plus combined relationship/attributes',
    total_exchange_equality_required=False,
    aggregation='Sum four operation HTTP latencies per workflow, mean eight evaluation workflows per process, equal mean three fresh processes',
    performance=performance,
    sources=[dict(path=str(a.classified / n), sha256=hashlib.sha256((a.classified / n).read_bytes()).hexdigest())
             for n in ('requests.csv', 'stacks.csv', 'summary.json')])
(a.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
with (a.output / 'relation-parity.csv').open('w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(checks[0])); w.writeheader(); w.writerows(checks)
print(json.dumps(summary, indent=2))
