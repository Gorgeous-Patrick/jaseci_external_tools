from pathlib import Path
import csv, json, statistics, os, hashlib, shutil
here=Path(__file__).resolve().parent
suite=here.parents[1]
label='visitweave-wait-cache-20261219'
root=Path('/dev/shm')/os.environ['VW_RUN_NAME']
assert root.parent==Path('/dev/shm') and root.name.startswith(label+'-')
dest=suite/'results'/label
plan=json.loads((root/'plan.json').read_text())
events=list(map(json.loads,(root/'events.jsonl').read_text().splitlines()))
assert events[-1].get('complete') and sum('accepted' in e for e in events)==8
assert events[-2]['stopped']['pg_status']==3 and not events[-2]['stopped']['pidfile_exists']
allrows=[]; ws=[]; points=[]; pids=set()
fields=['http_ms','ready','sql','jobs','regions','block_jobs','drain_ms','wait_ms','fallback','declines','worker_errors','finite_cache_skips','unbound_origin_skips','block_wait_count','wait_ready','paths','payloads']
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
    assert summary["passed"] and summary["native_and_physical_oracles_passed"] and not summary["cleanup_errors"]
    assert not row["worker_errors"]
    for key in ("block_evidence", "catalog"):
        rec=summary[key]
        assert hashlib.sha256(Path(rec["path"]).read_bytes()).hexdigest()==rec["sha256"]
    ids={r['request'] for r in rows if r['phase']=='evaluation'}
    for role in ('foreground','background_prefetch'):
        row[role+'_ready']=sum(q['counts'].get('Ready',0) for q in summary['request_role_counts']
             if q['role']==role and q['request_id'] in ids)/3
    assert abs(row['foreground_ready']+row['background_prefetch_ready']-row['ready'])<1e-6
    points.append(row)
assert len(pids)==8 and len(allrows)==240 and len(ws)==48
for row in points:
    off,=[r for r in points if r['app']==row['app'] and r['mode']=='off' and r['origin_cache']==1]
    row['off_ratio']=off['http_ms']/row['http_ms']
    print(row['app'], row['origin_cache'],row['mode'],*[round(row[k],2) for k in ('http_ms','off_ratio','ready','jobs','regions','blocks','region_templates','ms_1','ms_2','ms_3')])
before=dest.parent/'visitweave-origin-cache-20261219'
old=list(csv.DictReader((before/'means.csv').open()))
diffs=[]
for point in points:
    prior,=[x for x in old if x['origin_cache']=='1' and (x['app'],x['mode'])==(point['app'],point['mode'])]
    assert all(int(prior[k])==point[k] for k in ('blocks','region_templates'))
    output=dict(app=point['app'],mode=point['mode'])
    for k in ['http_ms','wait_ms','drain_ms','ready','jobs','regions','foreground_ready','background_prefetch_ready']:
        output['before_'+k]=float(prior[k])
        output['after_'+k]=point[k]
    output['http_pct']=100*(point['http_ms']/float(prior['http_ms'])-1)
    diffs.append(output)
dest.mkdir(exist_ok=False)
for name,data in [('requests',allrows),('workflows',ws),('means',points),('before-after',diffs)]:
    with (dest/(name+'.csv')).open('x') as f:
        wt=csv.DictWriter(f,fieldnames=list(data[0]))
        wt.writeheader()
        wt.writerows(data)
shutil.copyfile(root/'events.jsonl',dest/'events.jsonl')
shutil.copyfile(root/'plan.json',dest/'plan.json')
