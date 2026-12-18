"""Serial HTTP measurements for unclassified candidates. No change to VisitWeave."""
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
apps=['contao_navigation','typo3_menu','woocommerce_variations','odoo_stock_routes']
modes=['off','base','adaptive','adaptive-one']
cases=[dict(case_id=a+'/moderate',app=a,scale='moderate',adapter_module='conditional_candidate_ports.'+a+'.prepare')for a in apps]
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
def initial():
    c=D/'cache'
    for sub in ('runtime','compiler','tmp'):(c/sub).mkdir(parents=True)
    v=read(ver)
    for name,sub in [('TTG_RUNTIME_CACHE','runtime'),('TTG_CACHE_DIR','compiler'),('TMPDIR','tmp')]:v['environment'][name]=str(c/sub)
    assert j.ref(v['service_entrypoint']['path'])==v['service_entrypoint']
    write(D/'dbtime.json',v)
    v['observer_installers']=[o for o in v['observer_installers'] if o['module']!='protocol_observer']
    write(D/'e2e.json',v)
    for i,app in enumerate(apps):
        p=D/app;p.mkdir()
        prep=j.prepare_case(cases[i]['case_id'],p/'formal-fixture-app')
        write(p/'case.json',prep.public_metadata())
        jwt=secrets.token_hex(32)
        for m in modes:j.write_mode_config(p/(m+'.toml'),m+('-wait' if m!='off' else ''),jwt)
        write(p/'auth.json',dict(username='candidate'+secrets.token_hex(6),password=secrets.token_hex(16)))
        j.activate_config(prep.source_dir,p/'off.toml',[p/'off.toml'])
        log(app=app,operations=len(prep.operations),nodes=prep.fixture_metadata['nodes'])
def bind(i):
    p=D/apps[i]
    a,_,_=j.bind_case(cases[i]['case_id'])
    old=read(p/'case.json')
    mod=j._module('_reformulator_accepted_adapters',j.EXEC/'adapters.py')
    pr=mod.Prepared(old['case'],Path(old['source_dir']),old['environment'],old['fixture_metadata'],old['operations'],a.setup,a.verify,lambda c,o,e,ctx:a.compare(c,o,e))
    assert pr.operations==a.operations and pr.public_metadata()==old
    return pr
def run(arg):
    global remote,timeout
    if arg=='init':initial();return
    if arg=='remote':
        r=ro.Remote.initialize(D/'remote')
        log(state=r.rpc('status'))
        return
    remote=ro.Remote(D/'remote')
    for index in sys.argv[2:]:
        i=int(index);p=D/apps[i];pr=bind(i)
        db='vwref_cand_'+str(i)
        children=[]
        common=dict(route={'local_port':55436},children=children,configs={m:p/(m+'.toml')for m in modes},auth=read(p/'auth.json'),admin=admin,check=check)
        v=D/'dbtime.json'
        if arg=='setup':
            if not (p/'catalog.json').exists():j.compile_catalog(pr,read(v),p/'catalog.json',timeout=120)
            log(stage='setup',app=apps[i])
            remote.cell='setup'+str(i)
            ctx=j.provision(remote,read(v),pr,p/'formal-provision-seed',db,version_plan_ref=j.ref(v),**common)
            write(p/'context.json',ctx)
            log(app=apps[i],provisioned=True,children=[(q.pid,q.poll()) for q in children])
            continue
        pilot=arg.startswith('pilot')
        stage='dbtime' if pilot else arg
        assert stage in ('dbtime','e2e')
        if not pilot:timeout=read(D/'plan.json')['timeout_s']
        v=D/"dbtime.json"  # same source observer list in both arms, PG duration only in dbtime
        for repeat in range(1 if pilot else 3):
            for k in ([2] if pilot else range(4)):
                m=modes[k if pilot else (i+repeat+k)%4]
                name=f'formal-cell-{arg}-{i}-{repeat}-{m}'
                sample=p/name
                assert not sample.exists()
                arm='jac-'+m+('-wait' if m!='off' else '')
                cell=dict(arm=arm,app=apps[i],case_id=cases[i]['case_id'],repeat=repeat,cell_id=name)
                remote.cell=name;remote.stage=stage;children.clear()
                log(start=name);start=time.time()
                signal.alarm(600 if pilot else read(D/'plan.json')['cell_timeout_s'])
                r=j.run_one_cell(remote,read(v),pr,sample,db,mode=m,context=read(p/'context.json'),catalog_ref=j.ref(p/'catalog.json'),cell=cell,counts=dict(cold=1,warmup=0 if pilot else 2,evaluation=1 if pilot else 8),version_plan_ref=j.ref(v),**common)
                assert r['passed'] and not r['cleanup_errors'] and all(q.poll()==0 for q in children)
                if stage=='dbtime':
                    rr=remote.rpc('readlog',record=False)
                    payload=base64.b64decode(rr['content'])
                    assert hashlib.sha256(gzip.decompress(payload)).hexdigest()==rr['sha']
                    with (sample/'pg.log.gz').open('xb') as f:f.write(payload)
                    if pilot:analyze(sample)
                signal.alarm(0)
                log(accepted=name,elapsed=time.time()-start,summary=j.ref(sample/'summary.json'),children=[(q.pid,q.poll())for q in children])
def analyze(s):
    module=j._module('_vw_dbtime',G/'analyze_cell.py')
    return module.analyze_cell(s/'summary.json',s/'pg.log.gz',s/'analysis')
def interrupt(*args):raise TimeoutError('bounded controller')
if __name__=='__main__':
    os.umask(0o077)
    signal.signal(signal.SIGALRM,interrupt);signal.signal(signal.SIGTERM,interrupt)
    log(launch=sys.argv)
    try:run(sys.argv[1])
    except BaseException as e:
        signal.alarm(0)
        log(error=str(e)[:300])
        if 'remote' in globals():log(stopped=remote.rpc('stop'))
        raise
    log(finished=True)
