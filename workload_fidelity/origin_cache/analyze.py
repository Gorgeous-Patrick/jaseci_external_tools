from pathlib import Path
import csv, json, statistics, os, hashlib, shutil
here=Path(__file__).resolve().parent
suite=here.parents[1]
label='visitweave-origin-cache-20261219'
root=Path('/dev/shm')/os.environ['VW_RUN_NAME']
assert root.parent==Path('/dev/shm') and root.name.startswith(label+'-')
dest=suite/'results'/label
plan=json.loads((root/'plan.json').read_text())
events=list(map(json.loads,(root/'events.jsonl').read_text().splitlines()))
assert events[-1].get('complete') and sum('accepted' in e for e in events)==10
assert events[-2]['stopped']['pg_status']==3 and not events[-2]['stopped']['pidfile_exists']
allrows=[]; ws=[]; points=[]; pids=set()
fields=['http_ms','ready','sql','jobs','regions','block_jobs','drain_ms','wait_ms','fallback','declines','worker_errors']
for i,stage,m in plan['schedule']:
    a=plan['cases'][i]['app']
    name=f'formal-cell-{stage}-{i}-0-{m}'
    rows=json.loads((root/f'formal-cell-{stage}-{i}-0-{m}.json').read_text())
    assert all(r['app']==a and r['mode']==m for r in rows)
    pid,={r['pid'] for r in rows};pids.add(pid)
    switch=int(stage=='test')
    p=root/'current'/a/name
    recorded,=[e for e in events if e.get('accepted')==name]
    assert hashlib.sha256((p/'summary.json').read_bytes()).hexdigest()==recorded['summary']['sha256']
    assert (p/'origin-switch.txt').read_text()==str(switch)
    for r in rows:r['origin_cache']=switch
    allrows+=rows
    current=[]
    for k in sorted({r['workflow'] for r in rows}):
        group=[r for r in rows if r['workflow']==k]
        assert len(group)==5
        phase,={r['phase'] for r in group}
        w=dict(app=a,mode=m,origin_cache=switch,pid=pid,phase=phase,workflow=k,**{key:sum(r[key] for r in group) for key in fields})
        ws.append(w)
        if phase=='evaluation': current.append(w)
    assert len(current)==3
    row=dict(app=a,mode=m,origin_cache=switch,pid=pid,**{key:statistics.mean(w[key] for w in current) for key in fields},
             blocks=rows[0]['block_templates'],region_templates=rows[0]['region_templates'],
             **{f'ms_{j+1}':w['http_ms'] for j,w in enumerate(current)})
    summary=json.loads((root/'current'/a/name/'summary.json').read_text())
    ids={r['request'] for r in rows if r['phase']=='evaluation'}
    for role in ('foreground','background_prefetch'):
        row[role+'_ready']=sum(q['counts'].get('Ready',0) for q in summary['request_role_counts']
             if q['role']==role and q['request_id'] in ids)/3
    assert abs(row['foreground_ready']+row['background_prefetch_ready']-row['ready'])<1e-6
    points.append(row)
assert len(pids)==10 and len(allrows)==300 and len(ws)==60
for row in points:
    off,=[r for r in points if r['app']==row['app'] and r['mode']=='off' and r['origin_cache']==1]
    row['off_ratio']=off['http_ms']/row['http_ms']
    print(row['app'], row['origin_cache'],row['mode'],*[round(row[k],2) for k in ('http_ms','off_ratio','ready','jobs','regions','blocks','region_templates','ms_1','ms_2','ms_3')])
dest.mkdir(exist_ok=False)
for name,data in [('requests',allrows),('workflows',ws),('means',points)]:
    with (dest/(name+'.csv')).open('x') as f:
        wt=csv.DictWriter(f,fieldnames=list(data[0]))
        wt.writeheader();wt.writerows(data)
smoke_root=suite.parent/'project-notes/measurements'/label/'pg-check-v1'
hits=[]
for app in ['contao_navigation','typo3_menu']:
    for switch in [0,1]:
        path=smoke_root/(app+str(switch))
        assert (path/'stop.log').is_file() and 'Graph verified' in (path/'verify.log').read_text()
        operations=list(map(json.loads,(path/'access.jsonl').read_text().splitlines()))
        for r in operations:
            b=r.pop('batches')
            hits.append(dict(app=app,origin_cache=switch,**r,expressions=len(b),origin_count=sum(len(t[2]) for t in b)))
        if not switch:old=operations
        else:
            assert [(r['op'],r['pair_sql']) for r in old]==[(r['op'],r['pair_sql']+r['alias_hits']) for r in operations]
with (dest/'local-smoke.csv').open('x') as f:
    w=csv.DictWriter(f,fieldnames=list(hits[0]))
    w.writeheader();w.writerows(hits)
shutil.copyfile(root/'events.jsonl',dest/'events.jsonl')
shutil.copyfile(root/'plan.json',dest/'plan.json')
