"""Use 3-process means only; do not combine timing probes with primary E2E."""
import csv,sys,gzip,json,statistics
from pathlib import Path
x=Path(__file__).resolve().parent
m=x.parents[1]/'project-notes/measurements'
day='20261226'
data=m/('visitweave-full-'+day)
e2e=m/('visitweave-e2e-native-'+day)
target=m/x.name/'primary-vs-protocol.csv'
results=[]
for arm in ('jac-off','jac-base-wait','jac-adaptive-wait'):
    work=[]
    for r in range(3):
        path=data/'other-v2'/f'external-openmrs_concept_set-main-{r}-{arm}.json.gz'
        cell=json.load(gzip.open(path));assert cell['passed']
        t=cell['times']['evaluation']['totals']
        assert not any(t[k] for k in ('sql_error','sql_skipped','prefetch_capacity_rejections','handled_snapshot_cancellations'))
        work.append(t)
    row,=[r for r in csv.DictReader((e2e/'results/e2e.csv').open()) if r['app']=='openmrs_concept_set' and r['arm']==arm]
    d=dict(arm=arm,e2e_ms=float(row['e2e_ms']))
    for k in 'http_ms exchanges background_exchanges all_protocol_union_ms server_processing_sum_ms background_protocol_ms prefetch_wait_ms prefetch_join_union_ms'.split():
        d[k]=statistics.mean(t[k]/8 for t in work)
    d['http_minus_protocol_ms']=d['http_ms']-d['all_protocol_union_ms']
    results.append(d)
    print({k:round(v,2) if isinstance(v,float) else v for k,v in d.items()})
if not target.exists():
    with target.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=results[0].keys());w.writeheader();w.writerows(results)
