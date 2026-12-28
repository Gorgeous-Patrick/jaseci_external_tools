"""Run from the frozen manual harness directory. All raw files under dedicated tmpfs."""
import os,sys,fcntl,time,shutil,gzip,hashlib
from pathlib import Path
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base.parent/'visitweave-manual-20261222'))
import cell
from cell import ph,bat,binding,isolate
from layout import *
os.umask(0o077)

stage=Path('/dev/shm')/base.name
dest=M/base.name
assert Path(binding.__file__).resolve()==A/'binding.py'
def patch_serial(m,app,arm):
    fn=m.run_one_cell
    def call(*args,**kwargs):
        folder=Path(kwargs['app_directory'])
        for f in (X/'original'/app).rglob('*.js'):
            assert (folder/f.relative_to(X/'original'/app)).read_bytes()==f.read_bytes()
        kwargs['app_directory']=base/'ports'/app/arm
        return fn(*args,**kwargs)
    m.run_one_cell=call

def one(tag,arm,rep,app):
    import adapter
    work=stage/tag
    job=dest/tag
    cell.STAGE=stage
    cell.setup(work)
    item=target(app,rep)
    files=[*binding.SOURCES,X/'layout.py',X/'restore.py',X/'cell.py',base/'adapter.py',base/'run.py',base/'deep23_evidence.py']
    if arm not in ph.runner.ARMS:
        files+=sorted((base/'ports'/app/arm).rglob('*.js'))
    extra=js(M/'visitweave-full-20261228/remaining-v5.json')['sources']+[ref(f) for f in files]
    ph.verify(extra)
    save(job/'start.json',dict(tag=tag,arm=arm,rep=rep,pid=os.getpid(),start=time.time(),binding=ref(A/'binding.py'),
        inputs=[ref(f) for f in files],flags=binding.profile.FLAGS,counts=ph.REPEAT))
    rec,im=adapter.specialized(item,work,extra,arm)
    rec.update(source_after_passed=True)
    proof=ph.write(work/'finish.json',rec)
    assert rec['passed'] and all(c['exit_code']==0 for c in rec['children'])
    assert rec['status']['pg_status']==3 and not rec['status']['pidfile_exists']
    assert int(sizes[app]['database_bytes'])==int(im['restored_bytes'])
    ph.verify(extra)
    s=ph.check(rec['summary'])
    d=ph.check(rec['diagnostic'])
    diag=d.get('business_phases',d.get('phases',d.get('business')))
    ev=diag['evaluation'];m=ev['mean_per_workflow']
    assert ev['workflows']==8 and ev['requests']==24 and ev['server_processing_complete']
    assert m['sql_error']==m['sql_skipped']==m['server_missing_execute_durations']==0
    checks=rec.get('selected_state',rec.get('verification'))
    assert len(checks)==2 and all(c['passed'] for c in checks)
    rows=[]
    if arm not in ph.runner.ARMS:
        assert Path(s['app_directory'])==base/'ports'/app/arm
        assert str(base/'ports'/app/arm/'business.js') in rec['loaded']['actual_paths']
        rows=cell.reduce_js(s,app)
        assert abs(m['all_protocol_union_ms']-sum(q['protocol_ms'] for q in rows if q['phase']=='evaluation')/8)<1e-5
    save(job/'measurement.json',dict(app=app,arm=arm,rep=rep,tag=tag,passed=True,source_after_passed=True,
        db_bytes=im['restored_bytes'],oracle_checks=checks,children=rec['children'],stopped=rec['status'],rows=rows,
        mode=s.get('mode'),estimator=s.get('estimator'),pid=s.get('business_pid'),phases=diag,finish=ref(work/'finish.json')))
    print(tag,arm,m['all_protocol_union_ms'],m['exchanges'],flush=True)

    from deep23_evidence import verify
    check=verify(job/'measurement.json')
    import re
    raw=js(work/'unmatched.json')
    labels={}
    for digest in check['unknown']:
        sql,=raw[digest] if len(raw[digest])==1 else ['']
        view=re.search(r' FROM "(vw_ext_[a-z0-9_]+)"',sql)
        if arm in ('helper','reformulator') and view and view[1].startswith('vw_ext_'+app+'_') and sql.startswith('SELECT '):
            labels[digest]=view[1]
        elif arm in ph.runner.ARMS:
            from shape import MAPSQL
            import extract_phases_v3
            if sql in {extract_phases_v3.canonical(pre+MAPSQL) for pre in ('SELECT ','SELECT pg_export_snapshot(), ')}:
                labels[digest]='control'
    check.update(labels=labels)
    save(job/'crosscheck.json',check)
    plan=ph.write(work/'archive-plan.json',dict(image=im,output=str(work),item=item,arm=arm))
    ph.write(work/'index-final.json',dict(passed=True,source_after_passed=True,app=im['app'],plan=plan,stopped=rec['status'],completed=[dict(receipt=proof)]))

def archive(tag):
    import tarfile
    work=stage/tag; job=dest/tag; out=stage/'archives'/tag
    receipt=bat.roll.archive(work/'index-final.json',out,release=True)
    assert receipt['passed'] and js(out/'result.json')['released']
    with tarfile.open(job/'proofs.tar.gz','x:gz') as tar:
        for f in sorted(out.iterdir()):
            assert f.is_file() and not f.is_symlink()
            tar.add(f,arcname=f.name)
    save(job/'done.json',dict(archive=receipt,measurement=ref(job/'measurement.json'),check=ref(job/'crosscheck.json'),proofs=ref(job/'proofs.tar.gz'),end=time.time()))

def launch(slug):
    lock=(Y/'serial.lock').open('rb');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    stage.mkdir(mode=0o700,exist_ok=True);dest.mkdir(exist_ok=True)
    binding.STAGE=bat.STAGE=stage;bat.H=stage
    arms=['off','base','adaptive','adaptive-one','helper','reformulator']
    apps=sorted(a.name for a in (base/'ports').iterdir())
    assert len(apps)==10 and slug.isalnum()
    sequence=[(app,r,arm) for j,app in enumerate(apps) for r in range(3) for k in range(6) for arm in [arms[(k+2*r+j)%6]]]
    inputs=[ref(p) for p in sorted(base.rglob('*')) if p.is_file() and p.suffix in ('.py','.js') and p.name in ('adapter.py','run.py','deep23_evidence.py','business.js','index.js','sequelize.js')]
    save(dest/('schedule-'+slug+'.json'),dict(sequence=sequence,pid=os.getpid(),start=time.time(),inputs=inputs,version=ref(A/'binding.py'),counts=ph.REPEAT))
    accepted=[]
    for i,(app,r,arm) in enumerate(sequence):
        prior=list(dest.glob('deep25*-'+str(i).zfill(3)+'/done.json'))
        if prior:
            assert len(prior)==1
            rec=js(prior[0])
            assert rec['archive']['passed']
            ph.verify([rec[k] for k in ('check','measurement','proofs')])
            row=js(rec['measurement']['path'])
            assert row['passed'] and (row['app'],row['rep'],row['arm'])==(app,r,arm)
            accepted.append(ref(prior[0]))
            continue
        hold=js(M/'visitweave-full-20261227b/user-hold-q27.json')
        stat=Path(f"/proc/{hold['controller']}/stat").read_text().split()
        assert stat[2]=='T' and stat[21]==hold['ticks']
        assert not (M/'visitweave-full-20261228/STOP').exists()
        ph.verify(inputs)
        assert shutil.disk_usage(base).free>125*2**20
        tag='deep25'+slug+'-'+str(i).zfill(3)
        job=dest/tag;job.mkdir()
        work=stage/tag;work.mkdir()
        print('START',tag,app,r,arm,time.ctime(),flush=True)
        bat.supervise(job,[sys.executable,'-Bu',str(base/'run.py'),tag,arm,str(r),app],work)
        archive(tag)
        accepted.append(ref(job/'done.json'))
        m=js(job/'measurement.json')['phases']['evaluation']['mean_per_workflow']
        print('PASS',len(accepted),app,arm,round(m['all_protocol_union_ms'],3),round(m['server_processing_sum_ms'],3),m['exchanges'],flush=True)
    ph.verify(inputs)
    save(dest/('final-'+slug+'.json'),dict(passed=True,accepted=accepted,end=time.time()))
if __name__=='__main__':
    if len(sys.argv)==2:launch(sys.argv[1])
    else:one(sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4])
