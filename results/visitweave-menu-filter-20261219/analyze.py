"""Aggregate all process repetitions. Input is the per-process checked exports."""
import csv
import json
from pathlib import Path
from statistics import mean
import sys

d, out = map(Path, sys.argv[1:])
plan = json.loads((d/'plan.json').read_text())
events = list(map(json.loads,(d/'events.jsonl').read_text().splitlines()))
schedule = [f'formal-cell-test-{i}-{rep}-{mode}' for i,rep,mode in plan['schedule']]
assert len(schedule) == len(set(schedule)) == 24
assert [e['accepted'] for e in events if 'accepted' in e] == schedule
assert events[-1].get('complete')
assert all(e['stopped']['pg_status']==3 and not e['stopped']['pidfile_exists'] for e in events if 'stopped' in e)
assert len([e for e in events if 'stopped' in e]) == 4
out.mkdir(exist_ok=False)
def save(name,rows):
    with (out/name).open('x') as file:
        w = csv.DictWriter(file,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def group(data, keys):
    groups={}
    for row in data:
        groups.setdefault(tuple(row[k] for k in keys.split()),[]).append(row)
    for key,rows in groups.items():
        yield dict(zip(keys.split(),key)),rows
cols='http_ms ready sql jobs regions wait_ms drain_ms activations site_executions paths payloads worker_errors fallback declines censored block_wait_count conditional_base_native'.split()
requests=[]
for cell in schedule:
    rows=json.loads((d/(cell+'.json')).read_text())
    assert len(rows)==55 and len({r['request'] for r in rows})==55
    assert len({r['pid'] for r in rows})==1
    for n,row in enumerate(rows):
        row['ordinal']=n//5+1
        row['evaluation_round']=max(0,n//5-2)
        assert row['phase']==('cold' if n<5 else 'warmup' if n<15 else 'evaluation')
        assert row['worker_errors']==0 and row['region_templates']==1
        assert row['regions']==int(row['mode'].startswith('adaptive'))
        assert row['operation']==rows[n%5]['operation']
        requests.append(row)
assert len({r['pid'] for r in requests}) == 24
save('requests.csv',requests)
flows=[]
for key,rows in group(requests,'app mode repeat pid phase ordinal evaluation_round'):
    assert len(rows)==len({r['operation'] for r in rows})==5
    flows.append(dict(key,**{k:sum(r[k] for r in rows) for k in cols}))
save('workflows.csv',flows)
def aggregate(rows,keys,n):
    for key,items in group(rows,keys):
        assert len(items)==n
        yield dict(key,**{k:mean(r[k] for r in items) for k in cols})
procs=[]; ops=[]; means=[]
for window,lo,hi in [('all8',1,8),('first3',1,3),('last5',4,8)]:
    n=hi-lo+1
    select=lambda rows:[r for r in rows if lo<=r['evaluation_round']<=hi]
    part=list(aggregate(select(flows),'app mode repeat pid',n))
    for r in part:r['window']=window
    procs.extend(part)
    per_op=list(aggregate(select(requests),'app mode repeat operation',n))
    for r in aggregate(per_op,'app mode operation',3):
        ops.append(dict(window=window,**r))
    for key,rs in group(part,'app mode'):
        assert len(rs)==3
        points=[x['http_ms'] for x in sorted(rs,key=lambda row:row['repeat'])]
        means.append(dict(key,window=window,**{k:mean(r[k] for r in rs) for k in cols},
                          low=min(points),high=max(points),process_means=json.dumps(points)))
for r in means:
    off=next(x for x in means if x['app']==r['app'] and x['window']==r['window'] and x['mode']=='off')
    r['Off_over_mode']=off['http_ms']/r['http_ms']
    r['pct_vs_off']=100*(r['http_ms']/off['http_ms']-1)
save('processes.csv',procs);save('means.csv',means);save('operations.csv',ops)
save('rounds.csv',list(aggregate(flows,'app mode phase ordinal evaluation_round',3)))
save('operation_rounds.csv',list(aggregate(requests,'app mode operation phase ordinal evaluation_round',3)))
for r in means:
    print(r['app'],r['mode'],r['window'],*(round(r[k],2) for k in ['http_ms','low','high','pct_vs_off','ready','wait_ms','payloads']))
coverage=[]
for case in plan['cases']:
    a=case['app']
    src=d/'current'/a/'formal-fixture-app'
    fixture=json.loads((src/'dataset/fixture.json').read_text())
    reports=json.loads((src/'expected.json').read_text())
    operations=json.loads((src.parent/'case.json').read_text())['operations']
    for op in operations:
        name=op['op_id']
        actual=reports[name]['rows']
        candidate=None
        if a=='contao_navigation':
            # Child lookups at root and at every visible, expandable page,
            # including the batch which probes the next frontier.
            parents={op['target_key']}
            limit=op['body']['max_level']
            parents.update(r['page'] for r in actual if not limit or r['level']<limit)
            keys={n['id'] for n in fixture['nodes'] if n['fields']['parent_id'] in parents
                  and n['fields']['published'] and not n['fields']['hidden']}
            assert keys.issuperset({r['page'] for r in actual})
            candidate=len(keys)
        for mode in ['adaptive','adaptive-one']:
            samples=[r for r in requests if r['app']==a and r['mode']==mode and r['operation']==name]
            assert len(samples)==33 and all(r['activations']==len(actual)+1 for r in samples)
            last=[r for r in samples if r['evaluation_round']>=4]
            coverage.append(dict(app=a,operation=name,mode=mode,reported_pages=len(actual),
                native_candidates_inferred=candidate,activations=samples[0]['activations'],
                last5_published=mean(r['payloads'] for r in last),
                last5_wait_ms=mean(r['wait_ms'] for r in last),last5_http_ms=mean(r['http_ms'] for r in last)))
save('page-diagnostics.csv',coverage)
