"""Isolated read-only E2E, identical 1+2+8 workflows to the accepted native run."""
from pathlib import Path
import os,sys,time,fcntl,json,shutil
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'visitweave-e2e-native-20261226'))
import run as h
from run import b,p,read,write,ref,check,results
del sys.modules["run"]  # The server harness imports a different module named run.
H=b.M/D.name
O=b.M/'visitweave-full-20261226'
T=Path('/dev/shm')/D.name
APPS=['openmrs_concept_set','contao_navigation','typo3_menu','jdrive']
def paused():
    s=read(O/'user-pause-a26-1/pause.json')
    a=Path('/proc/%d/stat'%s['dispatcher']).read_text().split()
    assert int(a[21])==s['start_ticks'] and a[2]=='T'
def sources():
    return [ref(x) for x in (D/'inline_rows.py',Path(__file__),h.PLAN,D.parent/'visitweave-full-20261226/fresh.py')]
def setup():
    seq=read(h.PLAN)
    assert ref(h.PLAN)['sha256']=='0d2efb5d41968f91f104ae5d97e8df33d2fdfeaa858774f33afe84ba0f2fd4a1'
    seq['sources']+=sources()
    h.STAGE=h.binding.STAGE=p.STAGE=b.STAGE=T
    p.verify(seq['sources'])
    # The previous E2E instance has since been used for writes. Use the
    # identical clean read-only restore, redirect the lifecycle journal.
    h.new=p.module(D.parent/'visitweave-full-20261226/fresh.py','clean_short')
    h.new.Y=H
    assert json.loads((O/'restore-jdrive.log').read_text().splitlines()[-1])['destination'].endswith(h.new.NAME)
    return seq
def cell(seq,i,arm,work):
    paused()
    r=seq['items'][i]
    assert r['stage']=='main' and r['app'] in APPS and arm in ['fast','stock']
    orig=h.adapt
    def adapt(v,mode):
        a=orig(v,mode)
        if arm=='fast':
            a['python_paths'].append(str(D))
            a['observer_installers'].append(dict(module='inline_rows'))
        return a
    h.adapt=adapt
    h.prepare(r,work)
    b.H=H
    if i<272:b.cell(seq,i,work)
    else:p.capture(seq,i,work)
    p.verify(seq['sources'])
    paused()
def schedule(seq):
    for app in APPS:
        for mode in ['base','off','adaptive','adaptive-one']:
            i,=[k for k,r in enumerate(seq['items']) if r['stage']=='main' and r['app']==app and
                 r['cell']['mode']==mode and r['cell']['repeat']==0]
            checks=app==APPS[0] and mode in ('base','adaptive')
            for arm in (['fast','stock'] if checks and mode=='base' else ['stock','fast'] if checks else ['fast']):
                yield i,arm
def run(seq,tag):
    assert tag.isalnum()
    lock=(H/'controller.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    paused()
    T.mkdir(mode=0o700,exist_ok=True)
    (H/'accepted').mkdir(exist_ok=True)
    for app in ['jdrive','openmrs_concept_set']:
        for file in (h.H/'accepted').glob(app+'-pilot-*.json'):
            dest=H/'accepted'/file.name
            if not dest.exists():shutil.copyfile(file,dest)
            assert dest.read_bytes()==file.read_bytes()
    shutil.copyfile(O/'restore-jdrive.log',H/'restore-jdrive.log')
    for i,arm in schedule(seq):
        paused()
        row=seq['items'][i];mode=row['cell']['mode']
        name=arm+'-'+row['app']+'-'+mode
        dest=H/'accepted'/(name+'.json')
        if dest.exists():
            old=read(dest)
            assert old['passed'] and old['item']==row and old['sources']==sources()
            continue
        work=T/(tag+'-'+name); d=H/'jobs'/work.name
        d.mkdir(parents=True);work.mkdir()
        print(time.ctime(),name,'start',flush=True)
        b.supervise(d,[sys.executable,'-B',str(D/'sanity.py'),'cell',str(i),arm,str(work)],work)
        metric=read(work/('metrics.json' if i<272 else 'compact.json'))
        index=read(work/'index-final.json')
        st=index['stopped']
        assert index['passed'] and index['source_after_passed'] and st['pg_status']==3 and not st['pidfile_exists']
        assert metric['item']==row
        proof=h.shortcut_proof(work,row)
        overlay=read(next(work.rglob('e2e-overlay.json')))
        assert overlay['keys'] and not overlay['shape']
        fast=[read(x) for x in work.rglob('fast-proof.json')]
        assert len(fast)==int(arm=='fast')
        if fast:assert fast[0]['source']==ref(D/'inline_rows.py')['sha256']
        rec=dict(**metric,passed=True,shortcut=proof,overlay=overlay,fast=fast,sources=sources(),index=ref(work/'index-final.json'))
        _,[point],_=results.e2e([rec])
        write(dest,dict(rec,point=point))
        print(time.ctime(),name,'ok',*[round(point[k],2) for k in ['e2e_ms','wait_ms','ready','wait_fallback']],fast and fast[0]['layout'],flush=True)
if __name__=='__main__':
    seq=setup()
    if sys.argv[1]=='cell':cell(seq,int(sys.argv[2]),sys.argv[3],Path(sys.argv[4]))
    elif sys.argv[1]=='run':run(seq,sys.argv[2])
    else:print(len(list(schedule(seq))),len(seq['sources']))
