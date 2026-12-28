"""Offline crosscheck of fresh accepted evidence against original counts (no imported times)."""
from collections import Counter
from pathlib import Path
import json,csv,hashlib,tarfile,statistics,math,sys
here=Path(__file__).resolve().parent
E=here.parents[1]/'project-notes/measurements'/here.name
old=E.parent/'visitweave-atlas-post4-20261222/merged/results-s4/exchanges-process.csv'
helpers=here.parent/'visitweave-reformulator-helpers-20261223/summary.csv'
arms=dict(off='jac-off',base='jac-base-wait',adaptive='jac-adaptive-wait',helper='sequelize_original',reformulator='reformulator')
arms['adaptive-one']='jac-adaptive-one-wait'
order=['off','base','adaptive','adaptive-one','helper','reformulator']
previous={(r['app'],r['arm'],int(r['repeat'])):r for r in csv.DictReader(old.open())}
apps={r['app']:r for r in csv.DictReader(helpers.open())}
fields=dict(after='protocol_after_response_ms',drain='drain_control_ms',fg_cpt='foreground_protocol_ms',bg_cpt='background_protocol_ms',fg_pg='foreground_server_ms',bg_pg='background_server_ms',cpt='all_protocol_union_ms',pg='server_processing_sum_ms',exchanges='exchanges',fg='foreground_exchanges',bg='background_exchanges',sql='sql_executions',wait='native_block_wait_ms',http='http_ms',overlap='protocol_overlap_ms',cancel='handled_snapshot_cancellations',reject='prefetch_capacity_rejections')
stacks=['id','payload','combined','control','write','unresolved']
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):
    d=read(p)
    for key in ['measurement','check','proofs']:
        q=Path(d[key]['path'])
        assert q.parent==p.parent and sha(q)==d[key]['sha256']
    ar=d['archive']
    assert ar['passed']
    with tarfile.open(d['proofs']['path']) as t:
        v=json.load(t.extractfile('verified.json'))
        assert all(v[k]==val for k,val in ar.items())
        raw=t.extractfile('restore-map.json').read()
        assert hashlib.sha256(raw).hexdigest()==v['map_sha256']
        assert len(json.loads(raw)['files'])==ar['verified_members']
    m=read(Path(d['measurement']['path']))
    c=read(Path(d['check']['path']))
    a=m['app'];arm=m['arm'];rep=m['rep']
    assert m['tag']==c['tag']==p.parent.name and arm==c['arm'] and rep==c['rep']
    assert m['passed'] and m['source_after_passed'] and all(x['passed'] for x in m['oracle_checks'])
    assert m['stopped']['pg_status']==3 and not m['stopped']['pidfile_exists']
    assert all(x['exit_code']==0 for x in m['children'])
    assert m['pid']==c['pid'] and c['verified']==24
    if arm in order[:4]:
        assert m['mode']==arm and m['estimator']==('constant_one' if arm=='adaptive-one' else 'learned')
    w=c['workflows']
    assert [q['phase'] for q in w]==['cold']+['warmup']*2+['evaluation']*8 and all(q['requests']==3 for q in w)
    e=m['phases']['evaluation']
    assert e['workflows']==8 and e['requests']==24 and e['server_processing_complete']
    r=e['mean_per_workflow']
    f={k:r[v] for k,v in fields.items()}
    assert not r['sql_error'] and not r['sql_skipped']
    for key in ['cpt','pg','exchanges','http','sql']:
        assert math.isclose(f[key],statistics.mean(q[fields[key]] for q in w[3:]),abs_tol=.0001)
    sums=Counter()
    for role,cat,stmts,n in c['shapes']:
        sums[cat]+=n
    assert sums[None]==sum(c['unknown'].values())
    for key,n in c['unknown'].items():
        kind=c['labels'].get(key,'unresolved')
        if kind.startswith('vw_ext_'+a+'_'):
            ddl=(here.parent/'visitweave-manual-20261222/views'/(a+'.sql')).read_text()
            assert 'CREATE VIEW '+kind+' AS' in ddl and 'JOIN anchors n ON n.id=e.dst' in ddl
            kind='combined'
        assert kind in ('combined','control','unresolved')
        sums[kind]+=n
    f.update({k:sums[k]/8 for k in stacks})
    assert sum(f[k] for k in stacks)==f['exchanges']==f['fg']+f['bg']
    assert sum(q[2]*q[3] for q in c['shapes'])==8*f['sql']
    assert math.isclose(f['fg_cpt']+f['bg_cpt']-f['overlap'],f['cpt'],abs_tol=1e-5)
    assert math.isclose(f['fg_pg']+f['bg_pg'],f['pg'],abs_tol=1e-5)
    expected=previous.get((a,arms[arm],rep))
    diffs=[];historical=[]
    if expected:
        for key,oldkey in [(k,k) for k in stacks[:-1]]+[('exchanges','ready_messages'),('sql','sql_statements_sent')]:
            if f[key]!=float(expected[oldkey]):historical.append(key)
    cold_extra=None
    if arm in order[4:]:
        per=int(apps[a]['all-output' if arm=='reformulator' else 'all-input'])
        cold_extra=sum(q['exchanges']-per-2 for q in m['rows'] if q['phase']=='cold')
        if len(m['rows'])!=33 or any(q['exchanges']!=per+2 for q in m['rows'] if q['phase']=='evaluation') or f['combined']!=3*per:diffs.append('js_business_count')
    return dict(app=a,arm=arm,rep=rep,tag=m['tag'],pid=m['pid'],db_bytes=m['db_bytes'],**f,
        region_events=c['jobs'].get('with_region_id',0),estimate_events=c['jobs'].get('with_visit_means',0),
        bindings=c['estimator_bindings'],finished_jobs=c['jobs'].get('phases',{}).get('finished',0),
        js_cold_extra=cold_extra,old_protocol_changes='|'.join(historical),mismatch='|'.join(diffs)),w,m['rows'],ar

def write(name,rows):
    with (E/(name+'.csv')).open('x') as stream:
        wr=csv.DictWriter(stream,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
def fold(complete=False):
    procs=[];flows=[];pairs={};receipts=[]
    for p in sorted(E.glob('deep25*/done.json')):
        r,w,rows,ar=load(p)
        a=r['app'];arm=r['arm'];i=r['rep']
        assert (a,arm,i) not in pairs
        pairs[a,arm,i]=rows
        procs.append(r)
        flows.extend(dict(app=a,arm=arm,rep=i,**q) for q in w)
        receipts.append(dict(tag=r['tag'],**ar))
    mismatches=[(r['tag'],r['mismatch'],r['unresolved']) for r in procs if r['mismatch'] or r['unresolved']]
    print('closed',len(procs),'differences',len(mismatches),mismatches[:3])
    checks=0
    for a in apps:
        for i in range(3):
            x,y=[pairs.get((a,arm,i)) for arm in order[4:]]
            if x and y:
                assert len(x)==len(y)==33
                for u,v in zip(x,y):
                    assert all(u[k]==v[k] for k in ('phase','idx','op','canonical'))
                    checks+=1
    if not complete:return
    assert len(procs)==180==len(set(r['pid'] for r in procs))
    assert checks==990 and len(flows)==1980
    assert len({r['path'] for r in receipts})==180
    final,=E.glob('final-*.json')
    f=read(final)
    assert f['passed'] and len(f['accepted'])==180
    assert {x['sha256'] for x in f['accepted']}=={sha(p) for p in E.glob('deep25*/done.json')}
    summaries=[]
    for a in apps:
        for arm in order:
            samples=sorted((q for q in procs if q['app']==a and q['arm']==arm),key=lambda q:q['rep'])
            assert [r['rep'] for r in samples]==[0,1,2]
            t=[r['cpt'] for r in samples]
            summaries.append(dict(app=a,arm=arm,n=3,cpt_min=min(t),cpt_max=max(t),
               **{k:statistics.mean(q[k] for q in samples) for k in [*fields,*stacks]}))
    import json
    for flow in flows:flow['operation_ids']=json.dumps(flow['operation_ids'])
    write('processes',procs);write('summary',summaries);write('workflows',flows);write('archives',receipts)
    print('matched JS responses',checks)
if __name__=='__main__':fold('--write' in sys.argv)
