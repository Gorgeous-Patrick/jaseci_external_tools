"""No automatic retry, each phase requires an explicit exit and a verified predecessor."""
import os,time,sys,subprocess,fcntl,json,hashlib,shutil
from pathlib import Path
Z=Path(__file__).resolve().parent
R=Z.parents[1];M=R/'project-notes/measurements';H=M/Z.name
os.umask(0o077)
def event(**d):
    with (H/'progress.jsonl').open('a') as f:
        print(json.dumps(dict(wall=time.time(),parent=os.getpid(),**d)),file=f,flush=True)
        os.fsync(f.fileno())
    print(time.ctime(),d.get('name'),d.get('code','started'),flush=True)
def stage(name,source,*args):
    cmd=[sys.executable,'-B',str(Z/source),*map(str,args)]
    log=H/(name+'.log')
    with log.open('xb') as out:
        p=subprocess.Popen(cmd,stdout=out,stderr=subprocess.STDOUT)
        event(name=name,command=cmd,pid=p.pid,log=str(log))
        code=p.wait()
        event(name=name,code=code)
        if code:raise SystemExit(code)
def read(p):return json.loads(p.read_bytes())
def main(tag):
    if not __debug__:raise RuntimeError
    lock=(H/'run.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_NB|fcntl.LOCK_EX)
    for app in ['jdrive','openfga_check']:
        r=json.loads((H/f'restore-{app}.log').read_text().splitlines()[-1])
        assert r['passed'] and r['destination'].endswith('restore-data-full-post4-20261221')
    seqfile=M/'visitweave-db-volume-images-20261216/sequences/corrected-dec20-v1/index.json'
    assert read(seqfile)['passed']
    if not (H/'workloads.csv').exists():stage('new-database-'+tag,'corrected.py','finish')
    if not (H/'e2e17-v4.json').exists():stage('main-plan-'+tag,'batch_v3.py','plan')
    if not (H/'remaining-v5.json').exists():stage('diagnostics-plan-'+tag,'phases_s2.py','plan',H/'remaining-v5.json')
    a,b=[read(H/n)['items'] for n in ['e2e17-v4.json','remaining-v5.json']]
    assert len(a)==272 and len(b)==753 and len({r['key'] for r in a+b})==1025
    stage('e2e-'+tag,'batch_v3.py','run',tag,272)
    assert len(list((H/'accepted').glob('*.json')))==272
    stage('phases-'+tag,'phases_s2.py','run',H/'remaining-v5.json',tag,753)
    assert len(list((H/'other-v2').glob('*.json.gz')))==753
    stage('audit-'+tag,'audit.py',H/'audit.csv')
    stage('protocol-'+tag,'deep_exchanges.py')
    stage('count-vectors-'+tag,'check_vectors.py')
    stage('results-'+tag,'results.py',H/'results-s4')
    event(name='primary-complete',code=0)
if __name__=='__main__':main(sys.argv[1])
