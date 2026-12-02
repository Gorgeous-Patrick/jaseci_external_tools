"""Native correctness preflight only: local Jac, isolated remote PostgreSQL, no formal samples."""
import argparse,datetime,hashlib,json,os,secrets,shutil,socket,subprocess,sys,time,urllib.request
from pathlib import Path
from urllib.parse import quote
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1];E=ROOT/'project-notes/measurements/ttg-deep-remote-20261202'
sys.path.insert(0,str(ROOT/'jaseci_external_tools'));sys.path.insert(0,str(OWN))
from client import Client
from remote import rpc
BATCH=ROOT/'reproduction/ttg-background-batching-performance-20261117'
RUNTIME=ROOT/'reproduction/ttg-recipe-no-setup-20261202/runtime-before-overlay'
CACHE=BATCH/'cache-runtime-direct-runtime-v1'
def write(path,v):Path(path).write_text(json.dumps(v,indent=2,default=str)+'\n')
def ref(path):return dict(path=str(path),sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())
def port():
    with socket.socket()as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def env():return dict(os.environ,TTG_RUNTIME_SOURCE=str(RUNTIME),TTG_RUNTIME_CACHE=str(CACHE)+'-runtime',
    TTG_CACHE_DIR=str(CACHE)+'-compiler',TTG_PYTHON=str(ROOT/'reproduction/ttg-littlex-freethreaded/python.sh'),JAC_DB_POOL='1')
def admin(sql,database='postgres'):
    p=subprocess.run(['bash',str(ROOT/'reproduction/ttg-continuation-performance/runtime.sh'),str(OWN/'sql_admin.py')],
        input=json.dumps(dict(sql=sql,database=database))+'\n',capture_output=True,text=True,env=env(),timeout=180)
    rows=[line for line in p.stdout.splitlines()if line.startswith('TTG_ADMIN_RESULT=')]
    assert p.returncode==0 and rows,'Admin frozen import/connection failed; see admin stderr receipt'
    result=json.loads(rows[-1].split('=',1)[1]);assert result['ok'],result.get('error');return result

class Server:
    def __init__(self,directory,database,environment,runtime=RUNTIME,variant='off'):
        self.directory=directory;self.database=database;self.environment=environment;self.process=None;self.services=[]
        self.runtime=runtime;self.variant=variant
        self.client=Client(directory,port(),port());self.logs=[]
    def start(self):
        assert self.process is None;self.client.generation+=1;g=self.client.generation
        route=json.loads((E/'connection-v1.json').read_text());secret=json.loads((E/'pg-secret.json').read_text())
        url=f"postgresql://{quote(secret['user'],safe='')}:{quote(secret['password'],safe='')}@127.0.0.1:{route['local_port']}/{self.database}"
        reservation=json.loads((E/'remote-reservation-v1.json').read_text())
        values=dict(env(),**self.environment,JAC_DB_URL=url,DATABASE_URL=url,POSTGRES_URL=url,
            TTG_HTTP_PORT=str(self.client.port),TTG_PERF_CONTROL_PORT=str(self.client.control),
            TTG_PERF_DIR=str(self.directory),TTG_PERF_CELL_ID=self.directory.name+'/'+self.variant,TTG_PERF_TRIAL_ID=self.directory.name,
            TTG_PERF_SERVER_GENERATION=str(g),TTG_PERF_CLOCK_DOMAIN='local-perf_counter_ns;remote-PG',
            TTG_PERF_POSTGRES_INSTANCE_ID=reservation['owner'],TTG_RESEARCH_CAPTURE='timing')
        values['TTG_RUNTIME_SOURCE']=str(self.runtime)
        log=(self.directory/f'server-{g}.log').open('w');self.logs.append(log)
        self.process=subprocess.Popen(['bash',str(ROOT/'reproduction/ttg-continuation-performance/runtime.sh'),str(BATCH/'serve.py')],
            cwd=self.directory,env=values,stdout=log,stderr=subprocess.STDOUT);self.services.append(self.process)
        deadline=time.monotonic()+300
        while time.monotonic()<deadline:
            if self.process.poll()is not None:raise RuntimeError(f'Local native server exited generation {g}; evidence retained')
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{self.client.port}/openapi.json',timeout=1)as response:
                    if response.status==200:return
            except OSError:time.sleep(.2)
        raise TimeoutError('Local native startup exceeded300s')
    def stop(self):
        if self.process is None:return
        self.process.terminate()
        try:self.process.wait(timeout=40)
        except subprocess.TimeoutExpired:self.process.kill();self.process.wait();raise RuntimeError('Native termination required kill')
        self.process=None
        for f in self.logs:f.flush()

def run(family,output,scale=None):
    output=Path(output).resolve();assert output.is_relative_to(E)and not output.exists();assert shutil.disk_usage(ROOT).free>3*1024**3
    if family=='tpch':
        from deep_visit_tpch.adapter import prepare_case
        prepared=prepare_case('tpch/Q17',scale or 'sf001',42,output);setup=prepared['setup'];verify=prepared['verify']
        def compare(op,envelope,client):return op['compare'](client.one_report(envelope),op['reference'],{})
    else:
        from deep_visit_suite import adapter
        a=adapter('watershed_reaches','moderate',42);prepared=a.prepare_case(a.app,a.scale,42,output)
        setup=a.setup;verify=a.verify
        def compare(op,envelope,client):return a.compare(client,op,envelope)
    output.mkdir(parents=True,exist_ok=True)
    config='''[project]\nname = "ttg-deep-remote-20261202"\nentry-point = "server.jac"\n[run]\ntopology_index = true\nprefetch_limit = 2048\nprefetch_workers = 1\ncross_root_resolve = true\nasync_prefetch = "thread"\nttg_prefetch_model = "always"\nprefetching = "none"\nttg_fused_sql = false\nttg_background_sql = false\n[serve]\nprofile = false\n[scale.jwt]\nsecret = "isolated-ttg-suite-development-secret"\nalgorithm = "HS256"\nexp_delta_days = 1\n'''
    (output/'jac.toml').write_text(config)
    database='ttg_smoke_'+secrets.token_hex(6);server=Server(output,database,prepared.get('environment',{}));client=server.client
    reservation=json.loads((E/'remote-reservation-v1.json').read_text());owner=reservation['owner']
    summary=dict(passed=False,kind='native-Off-smoke-NOT-formal',family=family,database=database,
        execution_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),fixture_metadata=prepared['fixture_metadata'],
        local_Jac=True,remote_PG=True,reset_regime='Setup/fullverify+ANALYZE before final PG restart; no business preinspect; OS cache not cleared')
    write(output/'source-start.json',{str(p):ref(p)for p in (OWN/'smoke.py',OWN/'client.py',OWN/'sql_admin.py')})
    try:
        summary['entry_status']=rpc('status',owner)
        assert summary['entry_status']['pg_status']in(0,3),'Owned PG has unexpected lifecycle state'
        if summary['entry_status']['pg_status']==3:
            summary['entry_start']=rpc('start',owner)
        summary['admin_connect']=admin('SELECT current_user, version(), pg_backend_pid()')
        admin('CREATE DATABASE '+database);server.start()
        auth=dict(identities=[dict(type='username',value='deep_study_actor')],credential=dict(type='password',password='isolated-deep-study-password'))
        client.post('/user/register',auth)
        login=client.post('/user/login',dict(identity=auth['identities'][0],credential=auth['credential']))
        client.token=login.get('data',login)['token']
        context=setup(client);summary['prestate']=verify(client,context,'setup_verify')
        server.stop();summary['analyze']=admin('ANALYZE',database)
        summary['active_before_restart']=admin("SELECT count(*) FROM pg_stat_activity WHERE datname='"+database+"'")
        assert summary['active_before_restart']['rows'][0][0]==0,'Owned DB still has active clients'
        summary['restart_stop']=rpc('stop',owner);summary['restart_start']=rpc('start',owner)
        server.start();client.phase='workflow';summary['operations']=[]
        for operation in prepared['operations']:
            envelope=client.walker(operation['walker'],operation['body'])
            proof=compare(operation,envelope,client)
            summary['operations'].append(dict(operation=operation['op_id'],passed=True,proof=proof))
        client.phase='verify';summary['poststate']=verify(client,context,'postbusiness')
        server.stop();server.start();client.phase='restart_verify';summary['persisted_state']=verify(client,context,'restart_verify');server.stop()
        write(output/'requests.json',client.requests)
        sys.path.insert(0,str(BATCH));from batch_gil import verify_gil_case
        summary['GIL']=verify_gil_case(output,'off')
        summary['source_after_passed']=all(ref(p)==r for p,r in json.loads((output/'source-start.json').read_text()).items())
        assert summary['source_after_passed'];summary['passed']=True
        admin('DROP DATABASE '+database);summary['database_dropped']=True
    except BaseException as error:
        summary['error']=type(error).__name__+': '+str(error);summary['failed_database_preserved']=True;raise
    finally:
        try:server.stop()
        finally:
            write(output/'requests.json',client.requests);summary['remote_stop']=rpc('stop',owner)
            write(output/'summary.json',summary)
            write(output/'lifecycle.json',dict(services_stopped=all(s.poll()is not None for s in server.services),
                services=[dict(pid=s.pid,exit_code=s.poll())for s in server.services],remote=summary['remote_stop'],free_bytes=shutil.disk_usage(ROOT).free))
    print(json.dumps(dict(passed=True,summary=ref(output/'summary.json'),workflow_HTTP=sum(r['phase']=='workflow'for r in client.requests))),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--family',choices=('tpch','deep'),required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--scale',choices=('sf0001','sf001'))
    args=p.parse_args();run(args.family,args.output,args.scale)
