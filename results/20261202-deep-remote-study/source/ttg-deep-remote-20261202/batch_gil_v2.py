"""Preserve legacy SQL/GIL joins, extend with real batch worker boundaries."""
import json
from pathlib import Path
from accounting import validate_batches

def lines(directory,pattern):
    return [json.loads(line)for p in sorted(Path(directory).glob(pattern))for line in p.read_text().splitlines()if line]

def verify_gil_case(directory,cell):
    directory=Path(directory);files=sorted(directory.glob('gil-proof-*.jsonl'));assert files
    records=[r for p in files for r in (json.loads(l)for l in p.read_text().splitlines())]
    assert all(r['gil_enabled']is False and r['Py_GIL_DISABLED']==1 for r in records)
    calls=lines(directory,'server-*.calls.jsonl');batches=lines(directory,'server-*.batches.jsonl')
    statements=lines(directory,'server-*.batch-statements.jsonl')
    assert not lines(directory,'server-*.batch-errors.jsonl'),'Batch observer error; preserve case'
    validate_batches(batches,statements)
    observed={};expected={}
    for r in records:
        if r['kind']=='sql_boundary':
            k=(r['pid'],r['thread_id'],str(r['server_generation']),r['origin_request_id']);observed[k]=observed.get(k,0)+1
    for c in calls:
        k=(c['client_process_pid'],c['thread_id'],str(c['server_generation']),c.get('origin_request_id'));expected[k]=expected.get(k,0)+1
    assert expected and observed==expected,'Legacy SQL/GIL join changed'
    req=json.loads((directory/'requests.json').read_text());primary={(str(r['server_generation']),r['request'])for r in req if r['phase']=='workflow'}
    units=[u for u in calls+batches if (str(u['server_generation']),u.get('origin_request_id'))in primary and u.get('send_ns')is not None]
    fg=[u for u in units if u['role']=='foreground'];bg=[u for u in units if u['role']=='background_prefetch']
    parents={u['client_process_pid']for u in fg};assert len(parents)==1
    if cell=='off':assert not bg
    else:
        if not bg:
            outcomes=[e for e in lines(directory,'server-*.events.jsonl')if e.get('kind')=='dependency_outcome']
            assert all(e['summary']['submitted_count']==0 for e in outcomes),'Submitted work lacks actual background SQL evidence'
        peers_by_origin={}
        if bg:
            for f in fg:
                peers=peers_by_origin.setdefault(f['origin_request_id'],dict(count=0,threads=set(),backends=set()))
                peers['count']+=1;peers['threads'].add(f['thread_id']);peers['backends'].add(f['backend_pid'])
        for u in bg:
            assert u['actual_executor']=='thread' and u['client_process_pid']in parents
            peers=peers_by_origin.get(u['origin_request_id'])
            assert peers is not None and peers['count']>0 and u['thread_id']not in peers['threads']
            assert u['backend_pid']not in peers['backends']
    for p in files:
        rr=[json.loads(l)for l in p.read_text().splitlines()]
        assert rr[0]['kind']=='python_startup' and rr[-1]['kind']=='python_exit'
    value=dict(passed=True,cell=cell,legacy_SQL_assertions=len(calls),batch_send_ready_GIL_assertions=2*len(batches),
        literal_batch_statements=len(statements),parent_PIDs=sorted(parents),background_PIDs=sorted({u['client_process_pid']for u in bg}),
        actual_batch_backend_PIDs=sorted({b['backend_pid']for b in batches}),
        assertion='Legacy one-call SQL/GIL joins unchanged; actual batch send+ready GIL assertions and separate native worker/private-backend checks. No fictitious per-statement calls.')
    (directory/'gil-proof.json').write_text(json.dumps(value,indent=2)+'\n');return value
