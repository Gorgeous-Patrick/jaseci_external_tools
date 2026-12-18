"""Verify measured expansions against independent fixture replay and check E2E totals."""
import csv
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean
from replay import replay, root
from shapes import scales

study = root/'project-notes/measurements'/Path(__file__).resolve().parent.name
dest = study/sys.argv[1]
def readcsv(p):
    with p.open() as f:
        return list(csv.DictReader(f))
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

# Reconstruct the 5 full calls per workflow from audited original data.
rows = {}
for scale in scales:
    f = json.loads((study/'capture'/scale/'formal-fixture-app/dataset/fixture.json').read_bytes())
    for obs in replay(scale, f):
        key = (scale, obs['workflow'], obs['operation'])
        assert key not in rows
        rows[key] = obs
assert len(rows) == 150
prior = readcsv(Path(__file__).with_name('estimate.csv'))
assert len(prior)==90
for pre in prior:
    post = rows[pre['scale'],int(pre['workflow']),pre['operation']]
    assert {k:str(v) for k,v in post.items()}==pre
seen = set()
for x in readcsv(dest/'requests.csv'):
    k = (x['app'], int(x['workflow']), x['operation'])
    key = (*k, x['mode'], int(x['repeat']))
    assert key not in seen
    seen.add(key)
    obs = rows[k]
    assert obs['output'] == int(x['output_rows'])
    if x['mode'] == 'off':
        assert int(x['jobs'])==0
        continue
    assert int(x['jobs']) == int(x['regions']) == int(x['wait_ready']) == 1
    assert int(x['fallback']) == int(x['censored']) == 0
    prefix = {'adaptive':'adaptive','adaptive-one':'one'}[x['mode']]
    for a,b in [('paths',prefix+'_paths'), ('payloads',prefix+'_payload'),
                ('site_executions','native_sites'), ('activations','activations')]:
        assert int(x[a])==obs[b], (key,a,x[a],obs[b])
    if prefix=='adaptive':
        c = json.loads(x['coefficients'])[0]
        assert c['depth_means']==json.loads(obs['means'])
        assert c['depth_samples']==json.loads(obs['samples'])
assert len(seen)==1350

durations = defaultdict(list)
for line in (study/'events.jsonl').read_text().splitlines():
    e=json.loads(line)
    if 'accepted' not in e: continue
    s=json.loads(Path(e['summary']['path']).read_bytes())
    k=(s['cell']['app'],s['mode'])
    times=[w['total_http_ms']for w in s['workflows'] if w['phase']=='evaluation']
    assert len(times)==3
    durations[k].append(mean(times))
points = readcsv(dest/'means.csv')
ops = readcsv(dest/'operation-means.csv')
assert len(durations)==len(points)==15 and len(ops)==75
for item in points:
    k=item['app'],item['mode']
    assert len(durations[k])==3
    parts=[float(op['http_ms']) for op in ops if (op['app'],op['mode'])==k]
    assert len(parts)==5
    assert math.isclose(mean(durations[k]),float(item['http_ms']),abs_tol=1e-7)
    assert math.isclose(sum(parts),float(item['http_ms']),abs_tol=1e-7)
with (dest/'structural-replay.csv').open('x') as f:
    w=csv.DictWriter(f, fieldnames=list(next(iter(rows.values()))))
    w.writeheader()
    w.writerows(rows.values())
out=dict(plan_sha256=digest(study/'plan.json'), source_events_sha256=digest(study/'events.jsonl'),
         process_count=45, workflow_means_checked=15, http_requests=len(seen),
         original_scenarios_fixed_replay_rows=90, all_scenarios_replay_rows=150,
         verified_payload_path_activation_and_site_counts=900, verified_learned_depth_profiles=450,
         note="Demand overlaps reconstructed on trees. They are not cache hits or wire bytes.")
with (dest/'audit.json').open('x') as f: json.dump(out,f,indent=2)
print(out)
