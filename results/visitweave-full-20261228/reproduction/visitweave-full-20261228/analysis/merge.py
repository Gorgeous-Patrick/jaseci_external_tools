"""Reconstruct the 21-workload supplement from two immutable sources, or verify it."""
import csv, hashlib, json, math, statistics, sys
from pathlib import Path
X=Path(__file__).resolve().parents[1]
T=X.parents[1]/'project-notes/measurements'/X.name
P=T/'results-s4'
D=T.parent/'visitweave-full-deep-20261228'
assert __debug__
create=sys.argv[1:]==['--build']
def rows(file):return list(csv.DictReader(file.open(encoding='utf8')))
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def emit(name,table):
    f=T/'all21'/name
    if create:
        f.parent.mkdir(exist_ok=True)
        with f.open('x',newline='') as fp:
            w=csv.DictWriter(fp,fieldnames=list(table[0]))
            w.writeheader();w.writerows(table)
    assert rows(f)==[{k:str(v) for k,v in r.items()} for r in table],name
M=json.loads((P/'complete.json').read_text())
assert M['passed'] and (M['pilots'],M['main'])==(236,789)
sources={v['path']:v['sha256'] for v in M['results']}
for p,v in sources.items():assert Path(p).is_relative_to(P) and digest(Path(p))==v
ids=json.loads((T/'case-ids.json').read_text())
labels={r['app']:(ids[r['app']],r['label']) for r in rows(T/'workloads.csv')}
for p in [T/'case-ids.json',T/'workloads.csv',P/'complete.json',*(D.glob('*.csv'))]:
    sources[str(p)]=digest(p)
arms=['sequelize_original','reformulator','jac-off','jac-base-wait','jac-adaptive-wait','jac-adaptive-one-wait']
renames={'sequelize_helper':'sequelize_original','reformulator_helper':'reformulator'}
def key(r):return r['app'],renames.get(r['arm'],r['arm']),int(r['repeat'])
def group(rs):
    groups={key(r):r for r in rs}
    assert len(rs)==len(groups)
    return groups
new=group(rows(D/'dbtime-process.csv'))
deep={a for a,_,_ in new}
assert len(deep)==10 and len(labels)==21 and deep<set(labels)
def arm(a,m):return {'sequelize_original':'sequelize_helper','reformulator':'reformulator_helper'}.get(m,m) if a in deep else m
def merge(metric):
    fname=metric+'-process.csv'
    orig=group(rows(P/fname))
    curr=group(rows(D/fname))
    assert set(curr)==set(new) and len(curr)==180
    assert list(next(iter(curr.values())))==list(next(iter(orig.values())))
    if metric=='exchanges':
        assert len(orig)==348 and len(set(orig)&set(curr))==150
        for k in set(orig)&set(curr):
            for field in ('id','combined','payload','control','write','ready_messages','sql_statements_sent'):
                assert float(orig[k][field])==float(curr[k][field]),(k,field)
    else:assert len(orig)==198 and not set(orig)&set(curr)
    both={k:r for k,r in orig.items() if k[0] not in deep}
    both.update(curr)
    assert len(both)==378
    out=[];agg={}
    for a in labels:
        for m in arms:
            samples=[both[a,m,i] for i in range(3)]
            assert all(r['arm']==arm(a,m) for r in samples)
            out+=samples
            mean=dict(app=a,arm=arm(a,m))
            for col in list(samples[0])[3:]:
                mean[col]=statistics.mean(float(r[col]) for r in samples)
            if metric=='exchanges':mean['status']='measured'
            agg[a,m]=mean
    emit(fname,out);emit(metric+'.csv',list(agg.values()))
    return both,agg
db,dt=merge('dbtime');ex,et=merge('exchanges')
for k,t in db.items():
    r=ex[k]
    assert float(r['ready_messages'])==sum(float(r[z]) for z in ('id','combined','payload','write','control'))==float(t['foreground_exchanges'])+float(t['background_exchanges'])
    assert float(r['sql_statements_sent'])==float(t['sql_completed'])
    assert not any(float(t[z]) for z in ('sql_error','sql_skipped','missing_durations'))
    assert float(t['protocol_union_ms'])>0 and float(t['server_ms'])>0
summary=[]
for (a,m),r in dt.items():
    ts=[float(db[a,m,i]['protocol_union_ms']) for i in range(3)]
    summary.append(dict(app=a,case_id=labels[a][0],label=labels[a][1],arm=r['arm'],
       family={'sequelize_original':'sequelize'}.get(m,m),
       source=D.name if a in deep else T.name,
       js_input=('helper_all' if a in deep else 'original') if m in arms[:2] else '',
       processes=3,protocol_min_ms=min(ts),protocol_max_ms=max(ts),
       all_protocol_union_ms=r['protocol_union_ms'],server_processing_sum_ms=r['server_ms'],
       **{k:et[a,m][k] for k in ('ready_messages','id','payload','combined','control','write','sql_statements_sent')}))
emit('results.csv',summary)
assert len(summary)==126 and sum(row['js_input']=='helper_all' for row in summary)==20
flows=rows(D/'workflows.csv')
assert len(flows)==1980 and sum(int(q['requests']) for q in flows if q['phase']=='evaluation')==4320
for row in rows(D/'processes.csv'):
    q=[v for v in flows if v['app']==row['app'] and v['arm']==row['arm'] and v['rep']==row['rep'] and v['phase']=='evaluation']
    assert len(q)==8
    m={'off':arms[2],'base':arms[3],'adaptive':arms[4],'adaptive-one':arms[5],'helper':arms[0],'reformulator':arms[1]}[row['arm']]
    k=row['app'],m,int(row['rep'])
    for raw,col,col2,source in [('all_protocol_union_ms','cpt','protocol_union_ms',db),('server_processing_sum_ms','pg','server_ms',db),('exchanges','exchanges','ready_messages',ex)]:
        assert math.isclose(statistics.mean(float(v[raw]) for v in q),float(row[col]),abs_tol=.0001)
        assert float(row[col])==float(source[k][col2])
if create:(T/'base-inputs.json').write_text(json.dumps(sources,indent=2)+'\n')
assert sources==json.loads((T/'base-inputs.json').read_text())
print('Verified 21 x 6 = 126 groups, 378 paired process keys; Deep10 1440 evaluation workflows; 150 same-round exchange profiles confirmed.')

if '--plot' in sys.argv:
    sys.path.insert(0,str(X/'style'))
    import plot_protocol_comparison as plot
    plot.DATA=T/'all21'
    for exchanges in (True,False):
        plot.draw(T/'all21/figures',exchanges=exchanges)
