"""Join accepted Contao department cells. Preserve all phases and repeats."""
import json,hashlib,csv,gzip,statistics,sys,math,collections
from pathlib import Path
T=Path(__file__).resolve().parent
D=T.parents[1]/'project-notes/measurements'/T.name
def read(p):return json.loads(p.read_bytes())
def checked(ref):
    b=Path(ref['path']).read_bytes()
    assert hashlib.sha256(b).hexdigest()==ref['sha256']
    return b
def write(name,rows):
    with (dest/(name+'.csv')).open('x') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)
def mean(a):return statistics.mean(a)
plan=read(D/'department-plan.json')
checked(plan['driver'])
parent=json.loads(checked(plan['parent']))
for f in parent['sources']:checked(f)
events=[json.loads(s)for s in (D/'events.jsonl').read_text().splitlines()]
start,=[i for i,e in enumerate(events)if e.get('launch',[''])[-1]=='main-dept1']
events=events[start:]
assert events[-1]['finished'] and events[-2]['stopped']['pg_status']==3 and not events[-2]['stopped']['pidfile_exists']
accepted=[e for e in events if 'accepted'in e]
assert len(accepted)==len(plan['schedule'])==12
case=D/'capture/departments'
rf=T/'analysis/v1/contao_navigation'
assert not read(rf/'manifest.json')['changed'] and not (rf/'generated.diff').read_bytes()
assert len((rf/'flows.csv').read_text().splitlines())==1
def js_reqs(f):
    s=read(f)
    assert s['passed'] and s['native_and_physical_oracles_passed'] and not s['cleanup_errors']
    return [(q['operation_id'],[e['sql'] for e in q['server_record']['queries']],json.loads(checked(q['raw_response'])))for w in s['workflows'] for q in w['business_requests']]
orig,gen=[js_reqs(case/('formal-cell-check1-2-0-'+m)/'summary.json')for m in ('sequelize_original','reformulator')]
assert orig==gen and len(orig)==10
fields='server_processing_sum_ms all_protocol_union_ms foreground_server_ms background_server_ms foreground_protocol_ms background_protocol_ms protocol_overlap_ms protocol_after_response_ms exchanges foreground_exchanges background_exchanges sql_executions native_block_wait_ms fig7_unknown_exchanges fig7_id fig7_payload fig7_combined fig7_control'.split()
procs=[];reqs=[];work=[];audit=[];pids=set()
for row,e in zip(plan['schedule'],accepted):
    assert e['accepted']==f"formal-cell-main-dept1-2-{row['r']}-{row['arm']}"
    a=json.loads(checked(e['analysis']));s=json.loads(checked(e['summary']))
    assert a['passed'] and a['server_processing_complete'] and a['requests']==30 and not a['sql_error'] and not a['sql_skipped']
    assert s['passed'] and s['native_and_physical_oracles_passed'] and not s['cleanup_errors'] and all(exit==0 for pid,exit in e['children'])
    pid=a['business_pid']
    assert pid==s['business_pid'] and pid not in pids and s['cell']==a['cell']
    pids.add(pid)
    if row['arm']=='reformulator':assert Path(s['app_directory'])==rf/'generated'
    def data(k):return [json.loads(l)for l in gzip.decompress(checked(a['outputs'][k])).splitlines()]
    req=data('requests');wf=data('workflows')
    assert len(req)==30 and [w['phase']for w in wf]==['cold']+['warmup']*2+['evaluation']*3
    assert all(w['operation_ids']==[r[0]for r in gen[:5]]for w in wf)
    base=dict(arm=row['arm'],repeat=row['r'],pid=pid)
    for r in req:reqs.append(dict(base,phase=r['phase'],workflow=r['workflow_index'],operation=r['operation_id'],**{k:r[k]for k in fields}))
    for w in wf:work.append(dict(base,phase=w['phase'],workflow=w['workflow_index'],**{k:w[k]for k in fields}))
    point={k:mean(w[k]for w in wf[3:]) for k in fields}
    assert all(math.isclose(point[k],a['phases']['evaluation']['mean_per_workflow'][k])for k in fields)
    procs.append(dict(base,**point))
    audit.append(dict(base,raw_sha=e['summary']['sha256'],analysis_sha=e['analysis']['sha256'],server_complete=True,requests=30,backend_count=len(a['business_backend_pids']),matched_sql=a['matched_sql_executions'],matched_exchanges=a['matched_protocol_exchanges']))
def table(rows,keys,n):
    groups=collections.defaultdict(list)
    for r in rows:groups[tuple(r[k]for k in keys)].append(r)
    for key,g in groups.items():
        assert len(g)==n
        yield dict(zip(keys,key),**{k:mean(r[k]for r in g)for k in fields})
means=list(table(procs,['arm'],3))
ops=list(table([r for r in reqs if r['phase']=='evaluation'],['arm','operation'],9))
dest=D/sys.argv[1];dest.mkdir()
for name,rows in [('requests',reqs),('workflows',work),('processes',procs),('means',means),('operations',ops),('verification',audit)]:write(name,rows)
for r in means:print(r['arm'],*[round(r[k],3)for k in fields])
print('OK',len(procs),'processes',len(reqs),'requests; preflight identical original/generated outputs and SQL',len(orig))
