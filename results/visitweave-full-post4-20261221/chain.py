"""Serial handoff. No retry loop; a new tag is required on any failure."""
import os,sys,json,subprocess,time,hashlib,fcntl
from pathlib import Path
from launch import H,Z,event,read
def run(tag):
    os.umask(0o077)
    assert tag.isalnum() and __debug__
    lock=(H/'chain.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    def step(label,script,argv,out=None):
        cmd=[sys.executable,'-B',str(Z/script),*argv]
        stream=out.open('xb') if out else None
        try:
            p=subprocess.Popen(cmd,stdout=stream,stderr=subprocess.STDOUT)
            event(name=label,pid=p.pid,command=cmd,log=str(out) if out else None)
            rc=p.wait()
            event(name=label,code=rc)
            if rc:raise SystemExit(rc)
        finally:
            if stream:stream.close()
    primary=H/'results-s4/complete.json'
    if not primary.is_file():
        step('primary-'+tag,'launch.py',[tag])
    m=read(primary)
    assert m['passed'] and (m['main'],m['pilots'])==(789,236)
    assert all(hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256']for r in m['results'])
    for app in ['jdrive','openfga_check']:
        log=H/f'supp-restore-{app}.log'
        if not log.exists():
            step('supp-restore-'+app,'supp_fresh.py',[app],log)
        r=json.loads(log.read_text().splitlines()[-1])
        assert r['passed'] and r['destination'].endswith('restore-data-supp-post4-20261221')
    step('supplement-'+tag,'supp.py',['run',tag],H/f'supp-{tag}.log')
    assert len(list((H/'supplement/closed').glob('*.json')))==33
    event(name='all-captures',code=0)
    step('supplement-audit-'+tag,'supp_results.py',[str(H/'supp-fold-1')],H/f'supp-fold-{tag}.log')
if __name__=='__main__':run(sys.argv[1])
