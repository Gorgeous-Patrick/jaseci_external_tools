"""Pre-E2E 21 x 7 process report. No reuse of timing observations across studies."""
from pathlib import Path
import csv,statistics,json,gzip,hashlib,math,collections
F=Path(__file__).resolve().parents[1]; M=F.parents[1]/'project-notes/measurements'; H=M/F.name
deep=M/'visitweave-full-deep-20261228'
db=M/'visitweave-dbridge-round2-20261228'
def read(p):return json.loads(p.read_bytes())
def checked(r):
 p=Path(r['path'])
 assert hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256']
 return read(p)
apps=[r['app'] for r in csv.DictReader((H/'workloads.csv').open())]
arms=['sequelize_original','reformulator','dbridge','jac-off','jac-base-wait','jac-adaptive-wait','jac-adaptive-one-wait']
aliases=dict(zip(['off','base','adaptive','adaptive-one','helper'],arms[3:]+arms[:1]))
points={}
def add(a,k,i,m):
 k=aliases.get(k,k)
 assert a in apps and k in arms and i in range(3) and (a,k,i) not in points
 assert not any(m[x] for x in ('sql_error','sql_skipped','server_missing_execute_durations'))
 assert m['sql_sent']==m['sql_completed'] and m['exchanges']==m['foreground_exchanges']+m['background_exchanges'] and m['all_protocol_union_ms']>0
 assert math.isclose(m['foreground_protocol_ms']+m['background_protocol_ms']-m['protocol_overlap_ms'],m['all_protocol_union_ms'],abs_tol=1e-5)
 points[a,k,i]=dict(app=a,arm=k,rep=i,cpt=m['all_protocol_union_ms'],pg=m['server_processing_sum_ms'],exchanges=m['exchanges'],sql=m['sql_sent'],fg=m['foreground_exchanges'],bg=m['background_exchanges'])
for f in (H/'other-v2').glob('external-*-main-*.json.gz'):
 p=json.load(gzip.open(f))
 assert p['passed'] and checked(p['archive'])['passed']
 j=p['item'];ev=p['times']['evaluation'];assert ev['workflows']==8 and ev['server_processing_complete']
 add(j['app'],j['mode'],j['cell']['repeat'],{k:v/8 for k,v in ev['totals'].items() if type(v) in (float,int)})
for parent in [deep,db/'jobs']:
 for f in parent.glob('*/done.json'):
    r=read(f);p=checked(r['measurement'])
    assert (checked(r['verified']) if 'verified' in r else r['archive'])['passed']
    if p.get('stage')=='pilot':continue
    ev=p['phases']['evaluation'];assert ev['workflows']==8 and ev['server_processing_complete']
    add(p['app'],'dbridge' if parent!=deep else p['arm'],p['rep'],ev['mean_per_workflow'])
assert len(points)==441
def save(name,t):
 p=H/(name+'.csv')
 if p.exists():
    assert list(csv.DictReader(p.open()))==[{k:str(v) for k,v in r.items()} for r in t]
    return
 with p.open('x') as f:
    w=csv.DictWriter(f,fieldnames=list(t[0]));w.writeheader();w.writerows(t)
save('protocol-process',list(points.values()))
for metric in ['cpt','pg','exchanges','sql','fg','bg']:
 save('protocol-'+metric,[dict(app=a,**{k:statistics.mean(points[a,k,i][metric] for i in range(3)) for k in arms}) for a in apps])
print('Verified',len(points),'protocol records')
