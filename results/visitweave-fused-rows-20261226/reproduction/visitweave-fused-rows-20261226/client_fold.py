"""Disjoint attribution. Count protocol once, then owner activity, then finer nested segments."""
from collections import defaultdict,Counter
import csv,sys,gzip,json
from pathlib import Path
D=Path(__file__).resolve().parent
H=D.parents[1]/'project-notes/measurements'/D.name/sys.argv[1]
def one(arm):
    p=H/arm
    by=defaultdict(list)
    for r in map(json.loads,gzip.open(p/'cpu.jsonl.gz')):
        by[r[0]].append(r[1:])
    rows=[]
    for w in json.load(open(p/'index.json'))['workflows']:
        if w['phase']!='evaluation': continue
        for q in w['operations']:
            rid=q['rid'];events=by[rid]
            t=Counter(http=q['http_ms'])
            changes=defaultdict(Counter)
            def interval(k,a,b):
                changes[a][k]+=1;changes[b][k]-=1
            wires=[]
            for role,k,a,b,*info in events:
                interval(k,a,b)
                t['events_'+k]+=1
                if k=='api':
                    e,=info
                    assert a<=e['s']<e['e']<=b
                    wires.append((e['s'],e['e']))
                    biz=e['data']>=0
                    interval('business_protocol' if biz else 'other_protocol',*wires[-1])
                    if biz:
                        t['business_sql']+=1
                        for f in ['tx','rx','d','rows']:t['business_'+f]+=e[f]
                        interval('pre_api',a,e['s']);interval('post_api',e['e'],b)
                    for f in ['tx','rx']:t[f]+=e[f]
            wires.sort()
            assert len(wires)==q['fg']+q['bg'],(len(wires),q['fg'],q['bg'])
            assert all(x[1]<=y[0] for x,y in zip(wires,wires[1:]))
            t['exchanges']=len(wires)
            active=Counter()
            segments=Counter()
            prev=min(changes)
            for ts in sorted(changes):
                if ts>prev:
                    for k in ('business_protocol','other_protocol','enqueue','wait','native_store','sql_pairs'):
                        if active[k]:
                            label=k
                            if k in ('wait','native_store'):
                                for inner in ('scan','pre_api','post_api','validate','proof_keys','unpack','native_decode','worker'):
                                    if active[inner]:
                                        label=k+'_'+inner
                                        break
                            segments[label]+=ts-prev
                            break
                active.update(changes[ts])
                prev=ts
            assert not any(active.values())
            t.update({k:n/1e6 for k,n in segments.items()})
            t['residual']=t['http']-sum(segments.values())/1e6
            t['cpt']=t['business_protocol']+t['other_protocol']
            assert t['residual']>0
            rows.append((rid,t))
    assert len(rows)==24
    total=sum((v for _,v in rows),Counter())
    print(arm,{k:round(v/8,3)for k,v in total.items()})
    with (p/'partition.csv').open('w')as f:
        wr=csv.DictWriter(f,['req',*sorted(total)])
        wr.writeheader()
        for rid,v in rows:wr.writerow(dict(v,req=rid))
    return total
for arm in sys.argv[2:] or ['off','base']:one(arm)
