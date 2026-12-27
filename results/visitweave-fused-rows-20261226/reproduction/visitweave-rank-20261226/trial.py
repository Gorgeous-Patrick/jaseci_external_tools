"""Four additional repeat-zero checks; never share writeable state with formal run."""
import sys,os,json,shutil,fcntl,time,csv,gzip
from pathlib import Path
D=Path(__file__).resolve().parent
K=D.parent/'visitweave-fused-rows-20261226'
sys.path.insert(0,str(K))
import sanity as s,protocol_from_events as wire
from sanity import h,b,p,read,write,ref,check,results,paused
H=b.M/D.name
T=Path('/dev/shm')/D.name
APPS=['erpnext_cost_rollup','keycloak_attribute_inheritance','openfga_check','openfga_rw']
MODES=['off','base','adaptive','adaptive-one']
def setup():
    paused()
    seq=read(h.PLAN)
    assert ref(h.PLAN)['sha256']=='0d2efb5d41968f91f104ae5d97e8df33d2fdfeaa858774f33afe84ba0f2fd4a1'
    assert ref(K/'inline_rows.py')['sha256']=='691846be0d0d43b46bc8eeb9d0fd6763115aefba528352a9e9ef8faac29cb17e'
    seq['sources']+=[ref(x) for x in [D/'fresh.py',Path(__file__),K/'inline_rows.py',K/'sanity.py',h.PLAN,K/'protocol_from_events.py',K/'compare.py']]
    h.STAGE=h.binding.STAGE=p.STAGE=b.STAGE=T
    p.verify(seq['sources'])
    h.new=p.module(D/'fresh.py','clean_rank')
    wire.H=H
    return seq
def schedule(seq):
    for n,app in enumerate(APPS):
        for j,mode in enumerate(MODES):
            i,=[i for i,r in enumerate(seq['items']) if r['stage']=='main' and r['app']==app and r['cell']['mode']==mode and r['cell']['repeat']==0]
            change=j>=2 or j==1 and n==0
            for arm in (['stock','fast'] if (j+n)%2 else ['fast','stock']) if change else ['fast']:
                yield i,arm
def cell(seq,i,arm,work):
    assert (i,arm) in schedule(seq)
    r=seq['items'][i]
    assert work.parent==T and work.resolve()==work
    if r['app'].startswith('openfga'):
        restore=json.loads((H/'restore-openfga_check.log').read_text().splitlines()[-1])
        assert restore['passed'] and Path(restore['destination']).name==h.new.NAME
        assert restore['archive']==read(check(r['parent'])['image']['image'])['archive']
    orig=h.adapt
    def adapt(v,m):
        w=orig(v,m)
        if arm=='fast':
            w['python_paths'].append(str(K))
            w['observer_installers'].append(dict(module='inline_rows'))
        return w
    h.adapt=adapt
    h.prepare(r,work)
    b.H=H
    if i<272:b.cell(seq,i,work)
    else:p.capture(seq,i,work)
    p.verify(seq['sources']);paused()
def extract(d,work,name,arm,i,row):
    idx=read(work/'index-final.json');st=idx['stopped']
    assert idx['passed'] and idx['source_after_passed'] and st['pg_status']==3 and not st['pidfile_exists']
    data=read(work/('metrics.json' if i<272 else 'compact.json'))
    assert data['item']==row
    overlay,=work.rglob('e2e-overlay.json')
    v=read(overlay)
    assert v['keys'] and not v['shape']
    fast=[read(x) for x in work.rglob('fast-proof.json')]
    assert len(fast)==int(arm=='fast')
    if fast:assert fast[0]['source']==ref(K/'inline_rows.py')['sha256']
    if row['app']=='openfga_rw':
        rc=read(work/'closed.json')
        assert rc['commit_boundary_verified'] and rc['performance_eligible'] and check(rc['commit_proof'])['passed']
        shutil.copyfile(rc['commit_proof']['path'],d/'commit-proof.json')
    rec=dict(**data,passed=True,shortcut=h.shortcut_proof(work,row),overlay=v,fast=fast,index=ref(work/'index-final.json'))
    _,[point],_=results.e2e([rec])
    dest=d/(name+'.json')
    write(dest,dict(rec,point=point))
    rs=wire.analyze(dest)
    http,=work.rglob('http-raw.jsonl')
    by={q['request']:q for q in map(json.loads,http.open())}
    spans=json.load(gzip.open(H/'wires'/(name+'.json.gz')))['intervals']
    for item in rs:
        q=by[item['request']]
        assert abs((q['end_ns']-q['start_ns'])/1e6-item['http'])<0.0001
        for a,z in spans[item['request']]:assert q['start_ns']<=a<=z<=q['end_ns']
    wire.export(d/'protocol.csv',rs)
    ev=[x for x in rs if x['phase']=='evaluation']
    assert len({x['wf'] for x in ev})==8
    cpt=sum(x['cpt'] for x in ev)/8
    return dict(rec,point=point,cpt=cpt,details=ref(d/'protocol.csv'))
def run(seq,tag):
    assert tag.isalnum()
    lock=(H/'controller.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    T.mkdir(mode=0o700,exist_ok=True)
    for name in ['accepted','wires','jobs']:(H/name).mkdir(exist_ok=True)
    for app in APPS[:3]:
        for path in (h.H/'accepted').glob(app+'-pilot-*.json'):
            dest=H/'accepted'/path.name
            if not dest.exists():shutil.copyfile(path,dest)
            assert ref(dest)['sha256']==ref(path)['sha256']
    jobs=list(schedule(seq))
    assert len(jobs)==25
    for n,(i,arm) in enumerate(jobs,1):
        paused()
        row=seq['items'][i]
        name=arm+'-'+row['app']+'-'+row['cell']['mode']
        dest=H/'accepted'/(name+'.json')
        if dest.exists():
            prev=read(dest)
            assert prev['passed'] and prev['item']==row and check(prev['archive'])['passed']
            continue
        if row['app']=='openfga_check':assert not list((H/'accepted').glob('*-openfga_rw-*.json'))
        work=T/(tag+'-'+name);d=H/'jobs'/work.name
        d.mkdir();work.mkdir()
        print(time.ctime(),n,name,'start',flush=True)
        b.supervise(d,[sys.executable,'-B',str(D/'trial.py'),'cell',str(i),arm,str(work)],work)
        rec=extract(d,work,name,arm,i,row)
        proof=b.roll.archive(work/'index-final.json',d/'archive',release=True)
        assert proof['passed']
        write(dest,dict(rec,archive=ref(d/'archive/verified.json'),sources=seq['sources']))
        pt=rec['point']
        print(time.ctime(),n,name,'ok',round(rec['cpt'],2),round(pt['e2e_ms'],2),pt['ready'],pt['wait_fallback'],rec['fast'] and rec['fast'][0]['layout'],flush=True)
    paused()
if __name__=='__main__':
    seq=setup()
    if sys.argv[1]=='cell':cell(seq,int(sys.argv[2]),sys.argv[3],Path(sys.argv[4]))
    elif sys.argv[1]=='run':run(seq,sys.argv[2])
    else:print(len(list(schedule(seq))))
