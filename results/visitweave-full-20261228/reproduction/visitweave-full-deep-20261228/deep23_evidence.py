"""Offline fold of accepted raw receipts. Keep compact workflow and SQL-shape evidence only."""
from collections import Counter
from pathlib import Path
import csv,gzip,hashlib,json,math,re,statistics
here=Path(__file__).resolve().parent
out=here.parents[1]/'project-notes/measurements'/here.name

def read(ref):
    p=Path(ref['path'])
    assert p.is_relative_to(Path('/dev/shm')/here.name)
    assert hashlib.sha256(p.read_bytes()).hexdigest()==ref['sha256']
    return p

def get(ref):
    return json.loads(read(ref).read_bytes())

def union(rows):
    total=last=0
    for a,b in sorted((r['send_ns'],r['ready_ns']) for r in rows):
        total+=max(0,b-max(a,last))
        last=max(last,b)
    return total/1e6

def load(ref):
    return [json.loads(l) for l in gzip.open(read(ref))]

def verify(path):
    records=[]
    for f in [path]:
        m=json.loads(f.read_text())
        receipt=get(m['finish'])
        s=get(receipt['summary'])
        assert s['native_and_physical_oracles_passed'] and s['passed']
        a=get(receipt['diagnostic'])
        assert a['passed'] and a['server_processing_complete']
        for key in ('server_missing_execute_durations','sql_error','sql_skipped','handled_snapshot_cancellations','prefetch_capacity_rejections'):
            assert not a[key], (key,m['tag'])
        workflows=load(a['outputs']['workflows'])
        requests=load(a['outputs']['requests'])
        assert len(workflows)==11 and len(requests)==33
        ev=[r for r in requests if r['phase']=='evaluation']
        assert len(ev)==24
        index={r['request_id']:[] for r in ev}
        shapes=Counter(); unknown=Counter()
        for r in load(a['outputs']['exchanges']):
            if r['request_id'] not in index:continue
            if not r['fig7_category']:unknown[r['fig7_classification_shape_sha256']]+=1
            index[r['request_id']].append(r)
            shapes[(r['role'],r['fig7_category'],r['statement_count'])]+=1
        for r in ev:
            batch=index[r['request_id']]
            assert len(batch)==r['exchanges']
            assert math.isclose(union(batch),r['all_protocol_union_ms'],abs_tol=1e-5)
            assert math.isclose(sum(x['server_processing_ms'] for x in batch),r['server_processing_sum_ms'],abs_tol=1e-5)
        means=m['phases']['evaluation']['mean_per_workflow']
        for key in ('all_protocol_union_ms','server_processing_sum_ms','exchanges','sql_executions','http_ms'):
            assert math.isclose(sum(r[key] for r in ev)/8,means[key],abs_tol=.0001)
        jobs={}
        if m['mode'] in ('adaptive','adaptive-one','base','off') and 'block_evidence' in s:
            evidence=get(s['block_evidence'])
            events=[e.get('native_event',e) for e in evidence['job_events']]
            jobs=dict(phases=dict(Counter(e.get('phase') for e in events)),
                with_region_id=sum(bool(e.get('sql_region_id')) for e in events),
                with_visit_means=sum(bool(e.get('visit_means')) or 'transition_mean' in e for e in events))
        records.append(dict(unknown=dict(unknown),jobs=jobs,tag=m['tag'],arm=m['arm'],rep=m['rep'],pid=s['business_pid'],
            verified=24,wait_rows=len(s.get('block_wait_evidence',[])),estimator_rows=len(s.get('estimator_evidence',[])),
            estimator_bindings=len(s.get('estimator_binding_evidence',[])),shapes=[list(k)+[v] for k,v in shapes.items()],
            workflows=[{k:w[k] for k in ['phase','workflow_index','requests','operation_ids','all_protocol_union_ms','server_processing_sum_ms','exchanges','http_ms','sql_executions']} for w in workflows]))
    return records[0]
