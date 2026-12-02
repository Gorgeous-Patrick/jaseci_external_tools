"""Generic request accounting using accepted batch/status/interval primitives."""
import gzip,json,sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[2]
BATCH=ROOT/'reproduction/ttg-background-batching-performance-20261117'
sys.path.insert(0,str(BATCH))
from accounting import totals,validate_batches,batch_key,purpose
from sql_reconciliation import fingerprint,sql_kind
from batch_gil_v2 import verify_gil_case
def load(directory,pattern):
    result=[]
    for p in sorted(Path(directory).glob(pattern)):
        with (gzip.open(p,'rt')if p.suffix=='.gz'else p.open())as f:result.extend(json.loads(l)for l in f if l.strip())
    return result
def summarize(directory,variant,database):
    directory=Path(directory);requests=json.loads((directory/'requests.json').read_text())
    gil=verify_gil_case(directory,'off'if variant=='off'else'restored')
    calls=load(directory,'server-*.calls.jsonl');batches=load(directory,'server-*.batches.jsonl');statements=load(directory,'server-*.batch-statements.jsonl')
    assert not load(directory,'server-*.batch-errors.jsonl');groups=validate_batches(batches,statements)
    events=load(directory,'server-*.events.jsonl');keys={(str(r['server_generation']),r['request']):r for r in requests}
    connections={(str(e['server_generation']),e['client_process_pid'],e['backend_pid']):e for e in events if e['kind']=='connection'}
    for e in events:
        assert e['kind']!='background_sql_export_failure','Snapshot exporter error'
        if e['kind']=='background_sql_job':assert e['phase']not in('failed','cleanup_failed'),'Native worker/cleanup error'
        if e['kind']=='dependency_outcome':assert not e['summary']['errors']and e['summary']['payload_error_count']==0
        if e['kind']=='background_sql_future_drain':assert all(j['status']!='error_returned'for j in e['jobs'])
    def assign(u):
        conn=connections[(str(u['server_generation']),u['client_process_pid'],u['backend_pid'])]
        assert conn['database']==u['database']==database and conn['application_name']==u['application_name']
        k=(str(u['server_generation']),u.get('origin_request_id'))
        if k not in keys:
            assert u.get('origin_request_id')is None,'Nonstartup wire record lacks exact HTTP origin'
            return None
        r=keys[k]
        if u['send_ns']is not None:
            assert r['start_ns']<=u['send_ns']<=u['ready_ns']<=r['post_response_drain']['end_ns']
            if u['role']=='foreground':assert u['ready_ns']<=r['end_ns']
        return r
    assigned={id(u):assign(u)for u in calls+batches}
    finished_by_job={};started_by_thread={}
    for event in events:
        if event['kind']!='background_sql_job':continue
        generation=str(event['server_generation'])
        if event['phase']=='finished':
            finished_by_job.setdefault((generation,event['job_id']),[]).append(event)
        elif event['phase']=='started':
            started_by_thread.setdefault((generation,event['origin_request_id'],event['observed_thread_id']),[]).append(event)
    for b in batches:
        matches=[]
        candidates=started_by_thread.get((str(b['server_generation']),b['origin_request_id'],b['thread_id']),[])
        for e in candidates:
            ends=finished_by_job.get((str(e['server_generation']),e['job_id']),[])
            if e['timestamp_ns']<=b['send_ns']and len(ends)==1 and b['ready_ns']<=ends[0]['timestamp_ns']:matches.append(e)
        assert len(matches)==1,'Batch lacks unique actual worker lifetime'
    rpc=[]
    for r in requests:
        single=[u for u in calls if assigned[id(u)]is r];bb=[u for u in batches if assigned[id(u)]is r]
        ss=[s for b in bb for s in groups[batch_key(b)]]
        rpc.append(dict(**{k:r[k]for k in('request','phase','path','server_generation','start_ns','end_ns','http_e2e_ms','drain_start_ns','drain_end_ns')},**totals(single,bb,ss)))
    primary=[r for r in rpc if r['phase']=='workflow'];assert primary
    single=[u for u in calls if assigned[id(u)]is not None and assigned[id(u)]['phase']=='workflow']
    bb=[u for u in batches if assigned[id(u)]is not None and assigned[id(u)]['phase']=='workflow'];ss=[s for b in bb for s in groups[batch_key(b)]]
    allsql=[u for u in single if u['send_ns']is not None]+ss;fps={}
    for s in allsql:
        k=(fingerprint(s['sql']),s['role']);r=fps.setdefault(k,dict(fingerprint=k[0],role=k[1],sql=s['sql'],kind=sql_kind(s['sql']),purpose=purpose(s['sql']),statements_sent=0));r['statements_sent']+=1
    wall=[r['http_e2e_ms']for r in primary]
    return dict(passed=True,primary=dict(**totals(single,bb,ss),HTTP_requests=len(primary),HTTP_ms=wall,HTTP_sum_ms=sum(wall),first_HTTP_ms=wall[0],later_HTTP_sum_ms=sum(wall[1:])if len(wall)>1 else None),
        request_metrics=rpc,GIL=gil,SQL_fingerprints=list(fps.values()),native_outcomes=[e for e in events if e['kind']=='dependency_outcome'],
        worker_jobs=[e for e in events if e['kind']=='background_sql_job'],definitions=dict(SQL='Statements SENT; status partition retained; SQL text and parameter names/counts, NOT Bind values.',
        protocol='Actual sendall/Sync/Ready cycles; one interval per wire exchange including decoding/observer callbacks, not TCP packets/CPU/pure RTT.',HTTP='Body fully read before post-response Future drain; first HTTP includes natural auth/session lookup; PG restarted, OS cache retained.'))
