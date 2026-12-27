"""Serial E2E-only run using the original 336 descriptors. A closed cell is archived before acceptance."""
import sys,json,csv,time,os,shutil,fcntl,subprocess,hashlib,traceback
from pathlib import Path
from collections import Counter
os.umask(0o077)
if not __debug__:raise RuntimeError('assertions required')
D=Path(__file__).resolve().parent
G=D.parent/'visitweave-full-20261225'
sys.path.insert(0,str(G))
import phases_s2 as p,batch_v3 as b,binding,results
import restore_e2e as new
from image import RestoredRemote
from batch_v3 import read,write,ref,check
H=b.M/D.name
OLD=p.H
STAGE=Path('/dev/shm')/(D.name+'-primary')
PLAN=H/'plan-menus-first.json'
SHORTCUT_SHA='179ef30a7cf8aa2813a7d62a21fec5290127e176710a23b4dfbab5ccd9abca2a'
def plan():
    assert ref(D/'native_checkpoint.py')['sha256']==SHORTCUT_SHA
    parents=[OLD/'e2e17-v4.json',OLD/'remaining-v5.json']
    assert [ref(x)['sha256'] for x in parents]==['9c611fa379c73a3b7ce27f4540195f0e4e2659cb70004ddb6510c83bcf6a0eca','6685df1d4dd362572289eaff741872423358fb0198224af6d0e3d0ed93365486']
    seq,extra=map(read,parents)
    frozen=b.freeze()
    assert seq==frozen and seq['commit']==extra['commit']==b.REV
    assert seq['workloads']==extra['workloads']
    items=seq['items']+[r for r in extra['items'] if r['kind']=='e2e']
    assert len(items)==len(set(r['key'] for r in items))==336
    assert Counter((r['app'],r['stage'],r['cell']['mode'])for r in items)==Counter({(app,st,mode):n for app in results.ids for st,n in [('pilot',1),('main',3)] for mode in results.MODES})
    for row in items:
        check(row['parent'])
    sources=extra['sources']+seq['sources']+[ref(f) for f in [*sorted(D.glob('*.py')),*parents,G/'results.py',OLD/'case-ids.json']]
    seq.update(items=items,sources=list({r['path']:r for r in sources}.values()),flags=dict(keys=True,shape=False,indexed=True,reuse=True,native_checkpoint="base"))
    order=sorted(range(len(items)),key=lambda i: not items[i].get('menu',False))
    assert order[:32]==list(range(272,304)) and all(not items[i].get('menu') for i in order[32:])
    seq.update(order=order,restore=new.NAME,shared_decode=False)
    p.verify(seq['sources'])
    print(write(PLAN,seq),len(items),len(seq['sources']))
def adapt(v,mode):
    v=b.bind(v,STAGE)
    v['python_paths'].append(str(D))
    v['observer_installers'].append({'module':'vw_e2e_install'})
    if mode=='base':
        v['observer_installers'].append({'module':'native_checkpoint'})
    return v
def isolated(pr,app):
    old=Path(pr.source_dir)
    root=STAGE/'apps'/app
    src=root/'formal-fixture-app'
    if not src.exists():
        root.mkdir(parents=True,exist_ok=True)
        shutil.copytree(old,src,symlinks=True,ignore=shutil.ignore_patterns('jac.toml','.jac','__pycache__'))
    assert (old/'server.jac').read_bytes()==(src/'server.jac').read_bytes()
    pr.source_dir=src
    pr.environment={k:v.replace(str(old),str(src)) for k,v in pr.environment.items()}
    return pr
def prepare(r,work):
    b.H=H;b.adapt=p.adapt=lambda v:adapt(v,r['cell']['mode'])
    b.NAME=p.NAME=new.NAME
    b.CleanRemote=p.CleanRemote=new.CleanRemote
    orig=RestoredRemote.rpc
    def rpc(self,action,record=True,expected_sha256=None):
        assert action in ('status','start','stop','health')
        state=orig(self,action,record=False,expected_sha256=expected_sha256)
        b.stamp(work,'postgres',action=action,status=state.get('pg_status'),pidfile=state.get('pidfile_exists'))
        return state
    RestoredRemote.rpc=rpc
    if r.get('menu'):
        p.add(p.T)
        import measure as m
        original=m.s.bind
        def bind(*args):return isolated(original(*args),r['app'])
        m.s.bind=bind
    elif r['app'] in p.RWAPPS:
        p.add(p.RW)
        import adapter
        assert Path(adapter.__file__).resolve()==p.RW/'adapter.py'
        origbind=adapter.bound_prepared
        def bound(*args,**kwargs):
            a,*rest=origbind(*args,**kwargs)
            return isolated(a,r['app']),*rest
        adapter.bound_prepared=bound
    else:
        original=b.runner.load_prepared
        def load(seed):
            pr,j=original(seed)
            return isolated(pr,r['app']),j
        b.runner.load_prepared=load
def cell(seq,i,work):
    r=seq['items'][i]
    prepare(r,work)
    if i<272:b.cell(seq,i,work)
    else:p.capture(seq,i,work)
    overlay,=work.rglob('e2e-overlay.json')
    v=read(overlay)
    assert v['keys'] and not v['shape'] and v['hashes']=={m:ref(D/(m+'.py'))['sha256'] for m in ['key_shape','reuse_rows']}
    assert read(work/'index-final.json')['passed']
def verify_shortcut(proof,r):
    if r['cell']['mode']=='base':
        assert proof['sha']==SHORTCUT_SHA
        assert all(type(proof[k]) is int and proof[k]>=0 for k in ('entry','resume','after','finite'))
    else:
        assert proof is None
def shortcut_proof(work,r):
    paths=list(work.rglob('skip-proof.json'))
    assert len(paths)==int(r['cell']['mode']=='base')
    proof=read(paths[0]) if paths else None
    verify_shortcut(proof,r)
    return proof
def verify_row(x,r):
    verify_shortcut(x['shortcut'],r)
    assert x['item']==r and x['passed']
    a=check(x['archive'])
    assert a['passed'] and a['verified_members']>0 and a['map_sha256']==a['restore_map']['sha256']
    assert ref(a['restore_map']['path'])==a['restore_map']
    assert all(o['bg']==0 for w in x['workflows'] for o in w['operations'] if r['cell']['mode']=='off')
    return a['sha256']
def run(seq,tag):
    assert tag.isalnum()
    lock=(H/'controller.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for app in ('jdrive','openfga_check'):
        st=json.loads((H/f'restore-{app}.log').read_text().splitlines()[-1])
        assert st['passed'] and st['destination'].endswith(new.NAME)
    STAGE.mkdir(exist_ok=True,mode=0o700)
    binding.STAGE=b.STAGE=p.STAGE=STAGE
    b.H=H
    assert sorted(seq['order'])==list(range(336))
    for number,i in enumerate(seq['order'],1):
        r=seq['items'][i]
        k=r['key'];acc=H/'accepted'/(k+'.json')
        if acc.exists():
            verify_row(read(acc),r);continue
        name=k+'-'+tag
        d=H/'jobs'/name;work=STAGE/name
        d.mkdir();work.mkdir()
        print(time.ctime(),'start',number,k,flush=True)
        cmd=[sys.executable,'-B',str(D/'run.py'),'cell',str(i),str(work)]
        b.supervise(d,cmd,work)
        metrics=read(work/('metrics.json' if i<272 else 'compact.json'))
        overlay=read(next(work.rglob('e2e-overlay.json')))
        assert metrics['item']==r
        shortcut=shortcut_proof(work,r)
        proof=b.roll.archive(work/'index-final.json',d/'archive',release=True)
        b.stamp(d,'verified',sha=proof['sha256'])
        record=dict(**metrics,passed=True,shortcut=shortcut,overlay=overlay,archive=ref(d/'archive/verified.json'),command=cmd,log=ref(d/'events.jsonl'))
        verify_row(record,r)
        write(acc,record)
        print(time.ctime(),'accepted',number,k,'free',b.disk(),flush=True)
        if number==32:
            menus(seq)
    fold(seq)
def menus(seq):
    rows=[];archive=[]
    for i in seq['order'][:32]:
        r=seq['items'][i];assert r['menu']
        x=read(H/'accepted'/(r['key']+'.json'))
        archive.append(verify_row(x,r))
        if r['stage']=='main':rows.append(x)
    assert len(set(archive))==32 and len(rows)==24
    table,process,ops=results.e2e(rows)
    assert len(table)==8 and len(process)==24
    out=H/'menu-results';out.mkdir()
    results.csvfile(out/'e2e.csv',table)
    results.csvfile(out/'e2e-process.csv',process)
    write(out/'verified.json',dict(passed=True,plan=ref(PLAN),archive_shas=archive,files=[ref(x) for x in out.glob('*.csv')]))
def fold(seq):
    p.verify(seq['sources'])
    receipts=[];main=[]
    for r in seq['items']:
        x=read(H/'accepted'/(r['key']+'.json'))
        receipts.append(verify_row(x,r))
        if r['stage']=='main':main.append(x)
    assert len(set(receipts))==336 and len(main)==252
    table,process,ops=results.e2e(main)
    assert len(table)==84 and len(process)==252
    out=H/'results';out.mkdir()
    for name,rows in [('e2e',table),('e2e-process',process),('operations',ops)]:
        results.csvfile(out/(name+'.csv'),rows)
    prev={(x['app'],x['mode']):x for x in csv.DictReader((OLD/'results-s4/e2e.csv').open())}
    delta=[]
    for x in table:
        a=prev[x['app'],x['mode']]
        delta.append(dict(app=x['app'],mode=x['mode'],prior_ms=a['e2e_ms'],now_ms=x['e2e_ms'],pct=100*(x['e2e_ms']/float(a['e2e_ms'])-1),
            **{k+'_delta':x[k]-float(a[k]) for k in ['fg','bg','sent','ready','wait_count','wait_fallback']}))
    results.csvfile(out/'comparison.csv',delta)
    print(write(H/'complete.json',dict(passed=True,pilot=84,main=252,groups=84,archive_shas=receipts,plan=ref(PLAN),files=[ref(x) for x in out.glob('*.csv')])),flush=True)
if __name__=='__main__':
    op=sys.argv[1]
    if op=='plan':plan()
    else:
        seq=read(PLAN);p.verify(seq['sources'])
        if op=='run':run(seq,sys.argv[2])
        elif op=='cell':cell(seq,int(sys.argv[2]),Path(sys.argv[3]))
        elif op=='fold':fold(seq)
        else:raise ValueError(op)
