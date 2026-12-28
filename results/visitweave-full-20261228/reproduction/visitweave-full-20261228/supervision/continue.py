"""Serialize all follow-ups and validate each handoff. Stop on the first error."""
from pathlib import Path
from collections import Counter
import os,sys,json,subprocess,hashlib,time,fcntl,shutil,traceback
from datetime import datetime,timezone
Z=Path(__file__).resolve().parents[1]
W=Z.parents[1];M=W/'project-notes/measurements'
H=M/Z.name
D=Z.parent/'visitweave-dbridge-round2-20261228';DOUT=M/D.name
DEEP=M/'visitweave-full-deep-20261228'

tag=sys.argv[1]
if not (__debug__ and tag.isalnum()):raise RuntimeError()
os.umask(0o077)
os.chdir(W)
guard=(H/'round.lock').open('a')
fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
def read(p):return json.loads(Path(p).read_bytes())
def now():return datetime.now(timezone.utc).isoformat()
def record(name,**fields):
    v=dict(time=now(),tag=tag,stage=name,supervisor=os.getpid(),**fields)
    with (H/'round.jsonl').open('a') as f:
        print(json.dumps(v),file=f,flush=True);os.fsync(f.fileno())
    print(v,flush=True)
def totals():
    return dict(e2e=len(list((H/'accepted').glob('*.json'))),other=len(list((H/'other-v2').glob('*.json.gz'))),
        deep=len(list(DEEP.glob('*/done.json'))),db=len(list((DOUT/'jobs').glob('*/done.json'))),
        supp=len(list((H/'supplement').glob('*/closed-*.json'))),dbsupp=len(list((DOUT/'supplement/closed').glob('*.json'))))
def step(name,script,*args,log=None):
    log=log or H/(name+'-'+tag+'.log')
    cmd=[sys.executable,'-Bu',str(script),*args]
    with log.open('xb') as stream:
        p=subprocess.Popen(cmd,stdout=stream,stderr=subprocess.STDOUT)
        record(name,pid=p.pid,cmd=cmd,log=str(log))
        while True:
            try:code=p.wait(timeout=45);break
            except subprocess.TimeoutExpired:
                with (H/'heartbeat.jsonl').open('a') as f:
                    print(json.dumps(dict(time=now(),pid=p.pid,stage=name,tag=tag,free=shutil.disk_usage(H).free,shm=shutil.disk_usage('/dev/shm').free,**totals())),file=f)
    record(name,exit_code=code,**totals())
    if code: raise RuntimeError((name,code,log))
def check_old():
    h=read(M/'visitweave-full-20261227b/user-hold-q27.json')
    st=Path(f"/proc/{h['controller']}/stat").read_text().split()
    assert st[2]=='T' and st[21]==h['ticks']
    assert not (H/'STOP').exists()
def verify_setup():
    check_old()
    assert 'VW28_RW' not in os.environ
    for src,out,stem in [(Z/'protocol_fresh.py',H,'protocol-restore'),(Z/'fresh.py',H,'restore'),(D/'fresh.py',DOUT,'restore')]:
        for app in ['jdrive','openfga_check']:
            v=json.loads((out/f'{stem}-{app}.log').read_text().splitlines()[-1])
            assert v['passed'] and Path(v['destination']).name in src.read_text()
            assert v['destination'].startswith('/data/fast/baichuan/visitweave/active/')
            item=next(i for i in read(H/'remaining-v5.json')['items'] if i['app']==app and i['kind']=='external')
            assert v['archive']==read(read(item['parent']['path'])['image']['image'])['archive']
    assert shutil.disk_usage(H).free>500*2**20
    for sub in ('scratch','jobs','accepted'):(H/sub).mkdir(exist_ok=True)
    step('freeze',Z/'supervision/prepare.py')
def batch(kinds,n,stage,name):
    check_old()
    path=H/'remaining-v5.json'
    keys={i['key'] for i in read(path)['items'] if i['kind'] in kinds}
    assert len(keys)==n
    def remaining():return keys-{p.name[:-8] for p in (H/'other-v2').glob('*.json.gz')}
    if remaining():step(name,Z/('diag_resume.py' if stage==2 else 'phases_s2.py'),'run',str(path),tag,'753',str(stage))
    assert not remaining()
def run():
    verify_setup()
    batch(['external','deep-js'],294,0,'dbtime')
    deep=Z.parent/DEEP.name
    if not list(DEEP.glob('final-*.json')):step('deep-dbtime',deep/'run.py',tag)
    final,=DEEP.glob('final-*.json')
    assert read(final)['passed'] and len(read(final)['accepted'])==180
    if not (DEEP/'archives.csv').exists():step('deep-fold',deep/'fold.py','--write')
    if not (DEEP/'exchanges-process.csv').exists():step('deep-export',deep/'export.py')
    check_old()
    if totals()['db']<74:step('dbridge-main',D/'series.py',tag)
    assert totals()['db']==74
    step('dbridge-check',D/'review.py','fetch')
    step('protocol-summary',Z/'supervision/protocol.py')
    record('protocol-complete',exit_code=0,**totals())
    check_old()
    if totals()['e2e']<272:step('e2e',Z/'batch_v3.py','run',tag,'272')
    assert totals()['e2e']==272
    batch(['e2e'],64,1,'e2e-menu-rw')
    record('http-complete',exit_code=0,**totals())
    batch(['counts','prediction','util'],395,2,'diagnostics')
    assert totals()==dict(e2e=272,other=753,deep=180,db=74,supp=0,dbsupp=0)
    step('audit',Z/'audit.py',str(H/('audit-'+tag+'.csv')))
    step('protocol-replay',Z/'replay_atlas.py')
    step('count-vectors',Z/'check_vectors.py')
    if not (H/'results-s4/complete.json').exists():step('results',Z/'results.py',str(H/'results-s4'))
    assert read(H/'results-s4/complete.json')['passed']
    step('dynamic',Z/'final/counts.py')
    if not (H/'all21/results.csv').exists():step('merge',Z/'analysis/merge.py','--build')
    if not (H/'primary-summary/SUMMARY-zh.md').exists():step('summary',Z/'supervision/summarize.py','primary-summary')
    if not (H/'primary-summary/base-vs-sequelize.csv').exists():step('comparison',Z/'supervision/base_comparison.py')
    record('main-complete',exit_code=0,**totals())
if __name__=='__main__':
    try:run()
    except BaseException as e:
        record('stopped',error=repr(e),**totals())
        raise
