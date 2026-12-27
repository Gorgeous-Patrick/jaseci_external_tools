"""Compare wait-mode rankings on common inputs. Reuse a control only if no SQL was changed."""
import csv,json,sys,statistics,hashlib
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
D=Path(__file__).resolve().parent
M=D.parents[1]/'project-notes/measurements'
H=M/D.name
A=M/'visitweave-fused-rows-20261226'
Y=M/'visitweave-e2e-native-20261226'
APPS={'openmrs_concept_set':'OpenMRS','contao_navigation':'Contao','typo3_menu':'TYPO3','erpnext_cost_rollup':'ERPNext','keycloak_attribute_inheritance':'Keycloak','openfga_check':'OpenFGA','openfga_rw':'OpenFGA RW'}
MODES={'off':'Off','base':'Base','adaptive':'Adaptive','adaptive-one':'One'}
def read(p):return json.loads(p.read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(r):
    p=Path(r['path'])
    assert digest(p)==r['sha256'],p
    return p
def rows(p):
    with p.open() as f: return list(csv.DictReader(f))
def export(p,data):
    with p.open('w') as f:
        w=csv.DictWriter(f,list(data[0]));w.writeheader();w.writerows(data)
def fold(final):
    native={(r['app'],r['mode'],r['rid']):r for r in rows(Y/'results/operations.csv') if r['repeat']=='0'}
    scope={(r['app'],r['mode']):int(r['visit'])+int(r['helper']) for r in rows(A/'scope.csv') if r['repeat']=='0'}
    old=defaultdict(list)
    for r in rows(A/'protocol-requests.csv'):old[r['process']].append(r)
    checks=Counter();errors=Counter();mismatch=Counter()
    points=[];matrix={};rank=[];flips=[];idx=defaultdict(list)
    for app,label in APPS.items():
        study=A if label in ('Contao','TYPO3','OpenMRS') else H
        for mode,m in MODES.items():
            expected=scope[app,mode]
            for arm in ['stock','fast']:
                name=arm+'-'+app+'-'+mode
                if arm=='stock' and not expected:continue
                f=study/'accepted'/(name+'.json')
                if not f.exists():continue
                cap=read(f);pt=cap['point']
                assert cap['passed'] and pt['repeat']==0 and pt['app']==app and pt['mode']==mode
                assert len(cap['workflows'])==11
                if study==H:
                    ar=read(check(cap['archive']))
                    assert ar['passed'] and ar['verified_members']>0
                    log=check(cap['details'])
                    src=rows(log)
                    if app=='openfga_rw':
                        assert read(log.parent/'commit-proof.json')['passed']
                        checks['RW commit proof']+=1
                else:src=old[name]
                byid={x['request']:x for x in src}
                assert len(byid)==len(src)
                total=Counter();wf=[]
                for j,w in enumerate(cap['workflows']):
                    assert w['phase']==('cold' if j==0 else 'warmup' if j<=2 else 'evaluation'),w['phase']
                    t=Counter()
                    for o in w['operations']:
                        a=byid.pop(o['rid'])
                        assert a['op']==o['operation'] and int(a['wf'])==j and a['phase']==w['phase']
                        ref=native[app,mode,o['rid']]
                        assert ref['operation']==o['operation'] and ref['phase']==w['phase']
                        checks['requests']+=1
                        for k in 'fg bg sent tagged block_only cancelled enqueued completed published_paths published_payloads snapshot_exports worker_errors tree_proofs tree_publications tree_declines queue_full stale block_wait_count block_wait_ready block_wait_fallback'.split():
                            v=o.get(k,o['counts'].get(k,0))
                            if v!=float(ref[k] or 0):mismatch[(name,k)]+=1
                            if k in ('worker_errors','queue_full','stale','cancelled','tree_declines','block_wait_fallback'):errors[k]+=v
                        checks['evaluation']+=int(j>=3)
                        t.update({k:float(a[k]) for k in ('http','cpt','fg','bg','direct','statements')})
                    if j>=3:wf.append(t);total.update(t)
                assert not byid and len(wf)==8
                direct=sum(int(a['direct']) for a in src)
                if arm=='fast':assert direct==cap['fast'][0]['layout']['direct']==expected,(name,direct,expected)
                else:assert direct==0
                for k,col in [('http','e2e_ms'),('fg','fg'),('bg','bg'),('statements','sent')]:
                    assert abs(total[k]/8-pt[col])<.00001
                ptrow=dict(app=label,mode=m,implementation=arm if expected else 'shared',process=name,
                    cpt=total['cpt']/8,e2e=total['http']/8,exchanges=pt['ready'],new_sql_per_workflow=total['direct']/8,
                    statement_count=pt['sent'],source=str(f.relative_to(M)),sha256=digest(f))
                points.append(ptrow)
                for version in (['stock','fast'] if not expected else [arm]):
                    matrix[label,version,m]=ptrow
                for z,t in enumerate(wf):idx[name].append(dict(process=name,eval=z,cpt=t['cpt'],e2e=t['http'],exchanges=t['fg']+t['bg']))
        if not all((label,v,m) in matrix for v in ['stock','fast'] for m in MODES.values()):continue
        for metric in ['cpt','e2e']:
            def val(v,m):return matrix[label,v,m][metric]
            def order(v):return sorted(MODES.values(),key=lambda m:val(v,m))
            prev,now=order('stock'),order('fast')
            rank.append(dict(app=label,metric=metric,old=' < '.join(prev),new=' < '.join(now),changed=prev!=now))
            print(label,metric,rank[-1]['old'],'=>',rank[-1]['new'],*[f"{val('stock',m):.2f}/{val('fast',m):.2f}" for m in MODES.values()])
            for x,y in combinations(prev,2):
                if val('fast',x)>val('fast',y):
                    flips.append(dict(app=label,metric=metric,x=x,y=y,old_x=val('stock',x),old_y=val('stock',y),new_x=val('fast',x),new_y=val('fast',y)))
    print(len(points),'processes',checks,errors,mismatch)
    if final:
        assert len(points)==44 and len(rank)==14
        export(H/'results.csv',points);export(H/'orders.csv',rank);export(H/'workflows.csv',[r for s in idx.values() for r in s])
        if flips:export(H/'crossings.csv',flips)
        (H/'audit.json').write_text(json.dumps(dict(processes=len(points),checks=checks,events=errors,differences={str(k):v for k,v in mismatch.items()}),indent=2))
if __name__=='__main__':fold('--save' in sys.argv)
