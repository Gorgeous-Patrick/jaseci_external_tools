"""Join archived arms without modifying inputs. Run from anywhere."""
import csv, json, hashlib, sys, math
from pathlib import Path
from statistics import mean
from collections import defaultdict
here=Path(__file__).resolve().parent
base=Path(sys.argv[1]) if len(sys.argv)>1 else here.parents[1]/'visitweave-full-20261228/checked-inputs'
def rows(path):
    with path.open() as f:return list(csv.DictReader(f))
def emit(path,table):
    target=here/path
    if target.exists():
        assert rows(target)==[{k:str(v)for k,v in x.items()}for x in table],path
    else:
        with target.open('x',newline='')as f:
            w=csv.DictWriter(f,list(table[0]));w.writeheader();w.writerows(table)
for name,digest in json.loads((here/'parents.json').read_text()).items():
    assert hashlib.sha256((base/name).read_bytes()).hexdigest()==digest,name
def key(r):return r['app'],r['arm'],int(r['repeat'])
def load(metric):
    f=metric+'-process.csv';result=rows(base/'results'/f)+rows(here/f)
    d={key(r):r for r in result}
    assert len(result)==len(d)==441
    return d
dt=load('dbtime');ex=load('exchanges');assert dt.keys()==ex.keys()
code='dbridge_manual_reproduction'
def check_mean(data):
    assert sorted(int(r['repeat']) for r in data)==[0,1,2]
    ts=[float(r['protocol_union_ms'])for r in data]
    return dict(processes=3,protocol_union_ms=mean(ts),min_ms=min(ts),max_ms=max(ts),server_ms=mean(float(r['server_ms']) for r in data))
apps=list(dict.fromkeys(k[0]for k in dt))
assert len(apps)==21
result=[]
for app in apps:
    arms=list(dict.fromkeys(m for a,m,r in dt if a==app))
    assert len(arms)==7 and code in arms
    for arm in arms:
        keys=[(app,arm,i)for i in range(3)]
        for k in keys:
            t,x=dt[k],ex[k]
            assert float(x['ready_messages'])==sum(float(x[c]) for c in ('id','payload','combined','control','write'))==float(t['foreground_exchanges'])+float(t['background_exchanges'])
            assert float(x['sql_statements_sent'])==float(t['sql_completed']) and not any(float(t[c]) for c in ('sql_error','sql_skipped','missing_durations'))
        result.append(dict(app=app,arm=arm,**check_mean([dt[k] for k in keys]),**{c:mean(float(ex[k][c]) for k in keys)for c in ('ready_messages','sql_statements_sent','id','payload','combined','control','write')}))
emit('main-7.csv',result)
groups=defaultdict(list)
for r in rows(base/'supplemental/process.csv')+rows(here/'supplemental-process.csv'):
    groups[r['app'],r['dimension'],int(r['point']),r['arm']].append(r)
assert len(groups)==162
extension=[]
for (app,dim,p,arm),g in sorted(groups.items()):
    assert len({r['actual_bytes'] for r in g})==1
    extension.append(dict(app=app,dimension=dim,point=p,arm=arm,actual_bytes=g[0]['actual_bytes'],**check_mean(g),exchanges=mean(float(r['exchanges'])for r in g),source=g[0].get('source','existing_supplement')))
emit('supplemental-6.csv',extension)
print('Verified',len(result),'main and',len(extension),'supplemental groups')
