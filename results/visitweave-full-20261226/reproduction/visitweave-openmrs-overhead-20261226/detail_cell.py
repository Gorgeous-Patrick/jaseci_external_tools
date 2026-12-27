"""Use the sealed read-only OpenMRS diagnostic path. All wrappers are process-local."""
from pathlib import Path
import os,sys,time,json,signal
X=Path(__file__).resolve().parent
F=X.parent/'visitweave-full-20261226'
sys.path.insert(0,str(F))
import phases_s2 as p
def run(tag,arm):
    assert __debug__ and tag.isalnum() and arm in ('base','adaptive')
    os.umask(0o077)
    seq=p.read(p.H/'remaining-v5.json')
    row,=[i for i in seq['items'] if i['key']==f'external-openmrs_concept_set-main-0-jac-{arm}-wait']
    parent=p.check(row['parent'])
    assert parent['counts']==dict(cold=1,warmup=2,evaluation=8)
    p.H=p.M/X.name/tag
    out=p.H/arm
    work=Path('/dev/shm')/(X.name+'-'+tag+'-'+arm)
    work.mkdir(mode=0o700)
    extra=seq['sources']+[p.ref(X/n)for n in ('openmrs_timing.py','detail_cell.py','profile_cell.py','detail_timing.py')]
    p.verify(extra)
    p.write(out/'start.json',dict(t=time.time(),pid=os.getpid(),item=row,work=str(work),sources=extra))
    def adapt(v,mode):
        v=p.bind(v,work/'cache',mode)
        v['environment']['VW_OPENMRS_TIMING']=str(work/'trace.jsonl')
        v['python_paths'].append(str(X))
        hooks=v['observer_installers']
        idx=next(i for i,x in enumerate(hooks) if x['module']=='wait_observer')
        hooks.insert(idx,dict(module='detail_timing',function='before_wait'))
        hooks.append(dict(module='detail_timing'))
        return v
    p.adapt=adapt
    base=p.duration
    def duration(mod,item,work):
        base(mod,item,work)
        orig=mod.DurationRemote.rpc
        def rpc(self,action,record=True,expected_sha256=None):
            val=orig(self,action,record=False,expected_sha256=expected_sha256)
            with (out/'pg.jsonl').open('a') as f:
                print(json.dumps(dict(action=action,ts=time.time(),status=val.get('pg_status'),pidfile=val.get('pidfile_exists'))),file=f)
            return val
        mod.DurationRemote.rpc=rpc
    p.duration=duration
    signal.signal(signal.SIGALRM,p.alarm);signal.alarm(300)
    rec,im=p.external(row,work,extra)
    signal.alarm(0)
    p.write(out/'receipt.json',rec)
    assert rec['passed'] and rec['status']['pg_status']==3 and not rec['status']['pidfile_exists']
    assert all(c['exit_code']==0 for c in rec['children'])
    p.verify(extra)
    s=p.check(rec['summary'])
    data=p.record(Path(rec['summary']['path']).parent,s)
    p.write(out/'wf.json',data)
    assert s['mode']==arm and len(data)==11 and (work/'trace.jsonl').stat().st_size>0
    assert len(list(work.rglob('skip-proof.json')))==int(arm=='base')
    assert len(list(work.rglob('e2e-overlay.json')))==1
    print(arm,'passed',len(data),rec['status']['pg_status'],time.time())
if __name__=='__main__':run(*sys.argv[1:])
