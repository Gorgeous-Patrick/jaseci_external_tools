"""Create a new, portable addendum. Old six-arm observations remain byte-identical."""
from review import *
from statistics import mean
from collections import defaultdict
import shutil
out=Y/'deliverable'
base=D/'checked-inputs'
name='dbridge_manual_reproduction'
def readcsv(p):
    with p.open()as f:return list(csv.DictReader(f))
def dump(p,rows):
    with (out/p).open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def meta(a,r):return dict(app=a,arm=name,repeat=r)
def addon(a,dim,point,rep,db,sha,reuse,time,pg,ex):
    return dict(app=a,dimension=dim,point=point,arm=name,repeat=rep,actual_bytes=db,protocol_union_ms=time,server_ms=pg,exchanges=ex,source=reuse,archive_sha256=sha)
def emit():
    assert len(list((Y/'jobs').glob('*/done.json')))==74
    assert len(list((Y/'supplement/closed').glob('*.json')))==27
    cats=audit()
    dt=[];ex=[];auditrows=[];supp=[];windows=[];probes=[]
    kinds='id payload combined control write'.split()
    for v,q in main_inputs():
        app=v['app'];rep=v['rep'];e=v['phases']['evaluation'];z=e['mean_per_workflow']
        assert e['workflows']==8 and e['server_processing_complete'] and not any(z[k]for k in ('sql_error','sql_skipped','server_missing_execute_durations'))
        r=readback(q);assert v['pid']==r['pid']
        key=meta(app,rep)
        c=Counter()
        for sql,n in r['shapes'].items():c[cats[app,sql][0]]+=n
        assert set(c)<=set(kinds) and sum(c.values())==8*z['exchanges']==8*z['sql_completed']
        dt.append(dict(key,protocol_union_ms=z['all_protocol_union_ms'],server_ms=z['server_processing_sum_ms'],missing_durations=0,after_ms=z['protocol_after_response_ms'],**{k:z[k]for k in ('foreground_exchanges','background_exchanges','protocol_overlap_ms','prefetch_wait_ms','drain_control_ms','sql_completed','sql_error','sql_skipped')}))
        assert (not c['write']) or (app.endswith('_rw') and all(sql.startswith('UPDATE ') for sql in r['shapes'] if cats[app,sql][0]=='write'))
        ex.append(dict(key,**{k:c[k]/8 for k in kinds},ready_messages=z['exchanges'],sql_statements_sent=z['sql_sent'],sql_error=0,sql_skipped=0,write_update_statements=c['write']/8,write_insert_statements=0,write_delete_statements=0))
        auditrows.append(dict(key,decision=v['decision'],observations=8,pid=v['pid'],db_bytes=v['db_bytes'],program=lock[app]['files']['business.js'],binding_sha256=v['version']['sha256'],archive_sha256=q['archive_sha'],tag=v['tag']))
        for j,w in enumerate(r['windows']):
            windows.append(dict(key,ordinal=j,phase=w['phase'],protocol_union_ms=w['all_protocol_union_ms'],server_ms=w['server_processing_sum_ms'],exchanges=w['exchanges'],sql_sent=w['sql_sent']))
        if app=='openmrs_concept_set':
            supp.append(addon(app,'database_total',6500000000,rep,v['db_bytes'],q['archive_sha'],'main_first_three_evaluations',*[mean(w[k] for w in r['windows'][3:6]) for k in ['all_protocol_union_ms','server_processing_sum_ms','exchanges']]))
    assert len(dt)==63 and len({(r['app'],r['repeat']) for r in dt})==63 and len(windows)==693
    for v,q in supp_inputs():
        c=v['cell'];r=readback(q);e=v['metric']['evaluation'];z=e['mean_per_workflow']
        assert e['workflows']==3 and e['server_processing_complete'] and not any(z[k]for k in ('sql_error','sql_skipped','server_missing_execute_durations'))
        tag='-'.join([c['app'],c['dimension'],str(c['point']),'main'])
        img=js(ARCHIVED/tag/'binding.json')['image']
        supp.append(addon(c['app'],c['dimension'],c['point'],c['repeat'],img['restored_bytes'],q['archive_sha'],'fresh_dbridge',z['all_protocol_union_ms'],z['server_processing_sum_ms'],z['exchanges']))
        if c['dimension']=='rtt':
            assert v['route']['passed'] and v['route']['roles']['foreground']>0
            probes.append(dict(app=c['app'],point=c['point'],repeat=c['repeat'],before_ms=prev.median(r['before']),after_ms=prev.median(r['after'])))
    assert len(probes)==9 and len(supp)==27
    parent=readcsv(base/'supplemental/process.csv')
    for p in parent:
        if p['arm']=='sequelize_original' and p['app'] in ['jdrive','openfga_check']:
            assert lock[p['app']]['decision']==lock['jdrive']['decision']
            assert (X/'ports'/p['app']/'business.js').read_bytes()==(W/'VisitWeave/baselines'/p['app']/'sequelize'/'business.js').read_bytes()
            supp.append(addon(p['app'],p['dimension'],int(p['point']),int(p['repeat']),int(p['actual_bytes']),p['archive_sha256'],'alias_unchanged_sequelize',*[float(p[k]) for k in ('protocol_union_ms','server_ms','exchanges')]))
    locs=lambda x:(x['app'],x['dimension'],int(x['point']),int(x['repeat']))
    assert len(supp)==81 and {locs(x)for x in supp}=={locs(x) for x in parent}
    assert len({x['archive_sha256']for x in supp})==81
    assert {locs(x):int(x['actual_bytes'])for x in supp}=={locs(x):int(x['actual_bytes'])for x in parent}
    out.mkdir()
    for path,rows in [('dbtime-process.csv',dt),('exchanges-process.csv',ex),('supplemental-process.csv',supp),('probes.csv',probes),('audit.csv',auditrows),('workflows.csv',windows)]:dump(path,rows)
    save(out/'shapes.json',[dict(app=a,sql=s,category=c,rule=why)for (a,s),(c,why) in sorted(cats.items())])
    save(out/'parents.json',{str(f.relative_to(base)):ref(f)['sha256'] for f in [base/'results/dbtime-process.csv',base/'results/exchanges-process.csv',base/'supplemental/process.csv']})
    shutil.copyfile(X/'lock.json',out/'programs.json')
    for f in ['RULES-zh.md','sites.csv']:shutil.copyfile(W/'VisitWeave/experiments/dbridge/frozen-v1'/f,out/f)
    shutil.copyfile(X/'combine.py',out/'combine.py')
    subprocess.run([sys.executable,'-B',str(out/'combine.py'),str(base)],check=True)
ARCHIVED=D/'supplement'
if __name__=='__main__':emit()
