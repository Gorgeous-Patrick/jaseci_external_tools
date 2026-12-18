"""Paired serial HTTP sanity runs, one dedicated SSD database per fixture."""
from pathlib import Path
import os,sys,time,subprocess,secrets,json,signal,base64,hashlib,gzip,shutil,traceback,math
import remote_owned as ro
W=Path(__file__).resolve().parent
R=W.parents[1]
D=R/'project-notes/measurements'/W.name
F=W.parent/'visitweave-full-direct-20261214'
G=W.parent/'visitweave-scale-db-20261215'
sys.path.insert(1,str(F))
import jac_side as j
apps=['typo3_menu','contao_navigation','jdrive','watershed','openfga_check']
modes=['off','base','adaptive','adaptive-one']
cases=[dict(case_id=a+'/moderate',app=a,scale='moderate',adapter_module='conditional_candidate_ports.'+a+'.prepare')for a in apps[:2]]
cases.extend(dict(case_id=v) for v in ['jdrive255','deep/watershed_reaches/larger','openfga_check/larger'])
j.set_case_registry(cases)
ver=R/'project-notes/measurements/visitweave-db-volume-images-20261216/seeds/jdrive-production-v1/version.json'
mc=j._module('_redacted_measure',W.parent/'visitweave-gb-scaling-20261215/measurement_client.py')
oldserver=j.make_server
setting=j.mode_settings
j.mode_settings=lambda mode:dict(setting(mode),prefetch_limit=16384)
def server(*args,**kw):
    x=oldserver(*args,**kw)
    x.client=mc.Client(x.sample,x.client.port,x.client.control,request_timeout=timeout,setup_timeout=180,drain_timeout=timeout)
    return x
j.make_server=server
timeout=120
def write(p,obj):
    with p.open('x') as f:json.dump(obj,f,indent=2,allow_nan=False)
    return j.ref(p)
def read(p):return json.loads(Path(p).read_bytes())
def log(**kw):
    s=json.dumps(dict(ts=time.time(),pid=os.getpid(),**kw))
    with (D/'events.jsonl').open('a') as f:print(s,file=f)
    print(s,flush=True)
def check():
    assert shutil.disk_usage(D).free>3*1024**3
def query(db,sql):
    x=subprocess.run(['node',str(F/'js/admin.js')],input=json.dumps(dict(sql=sql)),text=True,capture_output=True,timeout=40,env=dict(os.environ,NODE_PATH=str(W.parent/'visitweave-reformulator-20261211/js/node_modules'),DATABASE_URL=remote.connection_url(55436,db)))
    assert not x.returncode,x.stderr[-350:]
    return json.loads(x.stdout)
def admin(action,db,path):
    assert db.startswith('vwref_cand_') and db.replace('_','').isalnum() and action in ('create','analyze')
    write(path,query('postgres' if action=='create' else db,'CREATE DATABASE '+db if action=='create' else 'ANALYZE'))
import tempfile
def init(tag):
    root=D/tag
    root.mkdir()
    v=read(ver);old=Path(v['environment']['TTG_RUNTIME_SOURCE'])
    for name in ['TTG_RUNTIME_CACHE','TTG_CACHE_DIR','TMPDIR']:
        (root/name).mkdir()
        v['environment'][name]=str(root/name)
    if tag!='before':
        new=root/'snapshot'
        shutil.copytree(old,new,ignore=shutil.ignore_patterns('__pycache__'))
        for name in ['ttg_visit_dependencies.py','ttg_visit_region_runtime.py','ttg_visit_region_rows.py','ttg_visit_region_sql.py','ttg_access_plan.py']:
            rel='jac/jaclang/runtime/'+name
            body=(R/'jac-ttg'/rel).read_text()
            if name=='ttg_access_plan.py':
                body=body.replace('limit = min(2048, self.state.max_length','limit = min(16384, self.state.max_length').replace("len(result['puts']) > 4096:", "len(result['puts']) > 32768:")
            (new/rel).write_text(body)
        v['environment']['TTG_RUNTIME_SOURCE']=str(new)
        files=[j.ref(new/Path(x['path']).relative_to(old)) for x in read(v['source_freeze']['path'])['files']]
        v['source_freeze']=write(root/'files.json',dict(root=str(new),files=files))
    write(root/'version.json',v)
    for i,app in enumerate(apps):
        p=root/app;p.mkdir()
        prep=j.prepare_case(cases[i]['case_id'],p/'formal-fixture-app')
        write(p/'case.json',prep.public_metadata())
        if tag=='before':
            private=D/app;private.mkdir()
            jwt=secrets.token_hex(32)
            for m in modes:j.write_mode_config(private/(m+'.toml'),m+('-wait' if m!='off' else ''),jwt)
            write(private/'auth.json',dict(username='menu'+secrets.token_hex(5),password=secrets.token_hex(16)))
        else:
            orig=D/'before'/app
            assert read(orig/'case.json')['operations']==read(p/'case.json')['operations']
            for f in (orig/'formal-fixture-app').rglob('*.json'):
                if not any(s.startswith('.') for s in f.relative_to(orig).parts):
                    assert f.read_bytes()==(p/f.relative_to(orig)).read_bytes(),f
        configs=[D/app/(m+'.toml') for m in modes]
        j.activate_config(prep.source_dir,configs[0],configs)
        log(app=app,tag=tag,ops=len(prep.operations))
def bind(i,tag):
    p=D/tag/apps[i];info=read(p/'case.json')
    with tempfile.TemporaryDirectory() as t:
        pr=j.prepare_case(cases[i]['case_id'],Path(t)/'formal-fixture-rebind')
        for f in pr.source_dir.rglob('*'):
            if f.is_file() and f.suffix in ('.jac','.py','.json'):
                if i==1 and tag=='before' and f.name=='server.jac':continue
                assert (Path(info['source_dir'])/f.relative_to(pr.source_dir)).read_bytes()==f.read_bytes(),f
        assert pr.public_metadata()['operations']==info['operations']
    pr.source_dir=Path(info['source_dir']);pr.environment=info['environment']
    pr.fixture_metadata=info['fixture_metadata']
    return pr

def setup(i,tag):
    p=D/tag/apps[i];v=p.parent/'version.json'
    pr=bind(i,tag)
    if not (p/'catalog.json').exists():j.compile_catalog(pr,read(v),p/'catalog.json',timeout=150)
    ws={r['walker']for r in pr.operations}|set(pr.fixture_metadata.get('catalog_helper_walkers',[]))
    log(catalog=apps[i],tag=tag,templates=[(w['walker'],len(w['blocks']),len(w['regions']))for w in read(p/'catalog.json')['walkers'] if w['walker'] in ws])
def arm(i,m,rep,tag,stage):
    p=D/tag/apps[i]; v=p.parent/'version.json'; pr=bind(i,tag)
    private=D/apps[i]; db='vwref_cand_menu_'+str(i)
    children=[]
    common=dict(route={'local_port':55436},children=children,configs={x:private/(x+'.toml')for x in modes},
                auth=read(private/'auth.json'),admin=admin,check=check)
    if stage=='setup':
        ctx=j.provision(remote,read(v),pr,private/'formal-provision-seed',db,version_plan_ref=j.ref(v),**common)
        write(private/'context.json',ctx)
        log(app=apps[i],provisioned=True,children=[(q.pid,q.poll())for q in children])
        return
    name=f'formal-cell-{stage}-{i}-{rep}-{m}'; sample=p/name
    assert not sample.exists()
    cell=dict(arm='jac-'+m+('-wait' if m!='off' else ''),app=apps[i],case_id=cases[i]['case_id'],repeat=rep,cell_id=name)
    log(start=name,tag=tag);start=time.time()
    counts=dict(cold=1,warmup=0,evaluation=1) if stage.startswith('pilot') else dict(cold=1,warmup=2,evaluation=3)
    signal.alarm(300)
    r=j.run_one_cell(remote,read(v),pr,sample,db,mode=m,context=read(private/'context.json'),catalog_ref=j.ref(p/'catalog.json'),cell=cell,counts=counts,version_plan_ref=j.ref(v),**common)
    assert r['passed'] and not r['cleanup_errors'] and all(q.poll()==0 for q in children)
    signal.alarm(0)
    log(accepted=name,tag=tag,elapsed=time.time()-start,summary=j.ref(sample/'summary.json'),children=[(q.pid,q.poll())for q in children])

def validate(tag):
    v=read(D/tag/'version.json'); index=v['source_freeze']
    assert j.ref(index['path'])==index
    for x in read(index['path'])['files']:assert j.ref(x['path'])==x,x['path']
def run(cmd,tag,indices):
    global remote
    if cmd=='init':init(tag);return
    validate(tag)
    if cmd=='catalog':
        for i in indices:setup(i,tag)
        return
    remote=ro.Remote.initialize(D/'remote') if cmd=='provision' else ro.Remote(D/'remote')
    log(status=remote.rpc('status'))
    if cmd=='compare':validate('before')
    for i in indices:
        if cmd in ('provision','setup'):
            setup(i,tag)
            arm(i,None,None,tag,'setup')
        elif cmd.startswith('pilot'):arm(i,'adaptive',0,tag,cmd)
        else:
            assert cmd in ('compare','baseline','after')
            order=modes if (i<2 and cmd!='baseline') else modes[:3]
            for rep in range(3):
                for k in range(len(order)):
                    m=order[(i+rep+k)%len(order)]
                    tags=(['before',tag] if (i+rep+k)%2==0 else [tag,'before'])if cmd=='compare' else [tag]
                    for t in tags:
                        arm(i,m,rep,t,'test')
        log(completed=apps[i],tag=tag)
    validate(tag)
    if cmd=='compare':validate('before')
    log(stopped=remote.rpc('status'),capacity=remote.rpc('capacity'))
if __name__=='__main__':
    os.umask(0o077)
    def interrupt(*a):raise TimeoutError('cell deadline')
    signal.signal(signal.SIGALRM,interrupt)
    signal.signal(signal.SIGTERM,interrupt)
    log(launch=sys.argv,source=j.ref(__file__))
    try:run(sys.argv[1],sys.argv[2],list(map(int,sys.argv[3:])))
    except BaseException as e:
        signal.alarm(0)
        log(error=str(e)[:380])
        if 'remote' in globals():log(stopped=remote.rpc('stop'))
        raise
    log(finished=True)
