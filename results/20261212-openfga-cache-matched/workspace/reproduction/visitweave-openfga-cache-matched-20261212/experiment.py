"""Serial, task-owned comparison controller. No old DB or result mutation."""
import argparse, datetime, hashlib, json, os, secrets, shutil, socket
import subprocess, sys, threading, time, traceback, uuid
from pathlib import Path
import jac_side as jac
from remote_owned import Remote

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
E=ROOT/'project-notes/measurements/visitweave-openfga-cache-matched-20261212'
INPUTS=HERE
ARMS=['sequelize','reformulator','jac-off','jac-adaptive-wait']
DEPENDENCIES=ROOT/'reproduction/visitweave-reformulator-20261211/js/node_modules'

def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2)+'\n')
def private(path,value):
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w') as f:json.dump(value,f)
def port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def stamp():return datetime.datetime.now(datetime.timezone.utc).isoformat()

class Controller:
    def __init__(self, task):
        self.task=Path(task).resolve();self.remote=Remote(self.task/'remote')
        self.children=[];self.error=None;self.active=None;self.deadline=None;self.sample=None;self.sample_lock=threading.Lock()
        self.done=threading.Event();self.route=dict(local_port=port(),owner=self.remote.reservation['owner'])
        self.tunnel=None
    def query(self, database, sql, params=None):
        p=subprocess.run(['node',str(HERE/'js/admin.js')],input=json.dumps(dict(sql=sql,params=params or [])),
          env=dict(os.environ,NODE_PATH=str(DEPENDENCIES),DATABASE_URL=self.remote.connection_url(self.route['local_port'],database)),
          text=True,capture_output=True,timeout=60)
        if p.returncode:
            with (self.task/'admin-failures.jsonl').open('a') as f:f.write(json.dumps(dict(utc=stamp(),sql=sql,error=p.stderr))+'\n')
            raise RuntimeError('Task admin query failed: '+p.stderr[-500:])
        return json.loads(p.stdout)
    def admin(self, action, database, logfile):
        assert database.startswith('vwref_') and database.replace('_','').isalnum()
        self.check()
        result=self.query('postgres' if action=='create' else database,
                          'CREATE DATABASE '+database if action=='create' else 'ANALYZE')
        write(logfile,result)
    def start(self):
        log=(self.task/('tunnel-'+uuid.uuid4().hex[:8]+'.log')).open('x')
        self.tunnel=subprocess.Popen(self.remote.tunnel_argv(self.route['local_port']),stdout=log,stderr=subprocess.STDOUT)
        self.tunnel_log=log
        time.sleep(.3);assert self.tunnel.poll() is None
        write(self.task/('controller-'+str(os.getpid())+'.json'),dict(pid=os.getpid(),argv=sys.argv,started_utc=stamp(),route=self.route))
        self.monitor_log=(self.task/('db-monitor-'+str(os.getpid())+'.jsonl')).open('x')
        self.monitor=subprocess.Popen(['node',str(HERE/'js/monitor.js')],
            env=dict(os.environ,NODE_PATH=str(DEPENDENCIES),DATABASE_URL=self.remote.connection_url(self.route['local_port'],'postgres')),
            stdout=self.monitor_log,stderr=subprocess.STDOUT)
        self.thread=threading.Thread(target=self.watch,daemon=True);self.thread.start()
    def check(self):
        if self.error:raise RuntimeError(self.error)
        if self.deadline is not None and time.monotonic()>self.deadline:raise TimeoutError('Pilot-derived cell deadline')
        assert shutil.disk_usage(self.task).free>2*1024**3,'Local 2GiB free floor'
        with self.sample_lock:
            if self.sample and self.sample.exists():
                assert sum(p.stat().st_size for p in self.sample.rglob('*') if p.is_file())<=512*1024**2,'New cell raw cap; preserve failure'
        available=next(int(line.split()[1])*1024 for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
        assert available>2*1024**3,'Host memory reserve'
    def watch(self):
        while not self.done.wait(5):
            try:
                self.check()
                processes=[]
                for p in self.children:
                    if p.poll() is None:
                        status=Path(f'/proc/{p.pid}/status').read_text()
                        fields={line.split(':')[0]:line.split(':',1)[1].strip() for line in status.splitlines() if line.startswith(('VmRSS:','Threads:','State:'))}
                        stat=Path(f'/proc/{p.pid}/stat').read_text().split();fields['cpu_user_ticks']=int(stat[13]);fields['cpu_system_ticks']=int(stat[14])
                        processes.append(dict(pid=p.pid,**fields))
                with (self.task/'supervision.jsonl').open('a') as f:
                    f.write(json.dumps(dict(utc=stamp(),active=self.active,disk_free=shutil.disk_usage(self.task).free,processes=processes))+'\n')
            except Exception as error:
                self.error=str(error)
                for p in self.children:
                    if p.poll() is None:p.terminate()
                return
    def close(self):
        self.done.set()
        if hasattr(self,'thread'):self.thread.join(timeout=6)
        alive=[]
        for p in self.children:
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=30)
                except subprocess.TimeoutExpired:p.kill();p.wait(timeout=10)
            alive.append(dict(pid=p.pid,exit_code=p.poll()))
        state=self.remote.rpc('stop')
        if hasattr(self,'monitor'):
            self.monitor.terminate();self.monitor.wait(timeout=10);self.monitor_log.close()
        if self.tunnel is not None:
            self.tunnel.terminate();self.tunnel.wait(timeout=15);self.tunnel_log.close()
        write(self.task/('lifecycle-'+uuid.uuid4().hex[:8]+'.json'),dict(utc=stamp(),children=alive,
             stopped=state,tunnel_exit=self.tunnel.returncode if self.tunnel else None,guard_error=self.error))

def validate_physical_modules(rows,case_id):
    # Deep's independently verified fixture has exactly one actor-entry edge.
    # It is a built-in GenericEdge, not an application-defined edge type.
    for r in rows:
        builtin=r['arch_type']=='Root' or (case_id.startswith('deep/') and r['arch_type']=='GenericEdge')
        assert r['arch_module']==('jaclang.runtime.archetype' if builtin else 'server'),r
        if r['arch_type']=='GenericEdge':
            assert case_id.startswith('deep/') and r['kind']=='EdgeAnchor' and r['n']==1,r

def prepare(task,case_id,runtime_plan):
    task=Path(task).resolve();assert not task.exists();task.mkdir(parents=True)
    selection_path=INPUTS/'selections'/(case_id.split('/')[-2]+'.json')
    selection=json.loads(selection_path.read_text())
    assert selection['original_semantics_passed'] and selection['case_id']==case_id
    remote=Remote.initialize(task/'remote')
    control=Controller(task)
    try:
        control.start()
        prepared=jac.prepare_case(case_id,task/'formal-fixture-app')
        parent=Path(runtime_plan).resolve()
        old=json.loads(parent.read_text());runtime=Path(old['environment']['TTG_RUNTIME_SOURCE'])
        freeze=json.loads(Path(old['source_freeze']['path']).read_text())
        assert all(jac.ref(r['live']['path'])==r['live'] and jac.ref(r['snapshot']['path'])==r['snapshot'] for r in freeze['files'])
        cache=task.parent/'compiler-cache'
        version=jac.make_version_plan(old,runtime,cache)
        version['environment']['NODE_PATH']=str(DEPENDENCIES)
        for name in ('runtime','compiler','tmp'):(cache/name).mkdir(parents=True,exist_ok=True)
        write(task/'version.json',version)
        cfg=task/'private';cfg.mkdir(mode=0o700)
        secret=secrets.token_hex(32);configs={}
        for mode in ('off','adaptive','adaptive-wait'):
            configs[mode]=str(jac.write_mode_config(cfg/(mode+'.toml'),mode,secret))
        auth=dict(username='vwref_'+uuid.uuid4().hex,password=secrets.token_hex(24))
        private(cfg/'auth.json',dict(auth=auth,jwt_secret=secret))
        jac.activate_config(prepared.source_dir,configs['off'],configs.values())
        catalog=jac.compile_catalog(prepared,version,task/'catalog.json',timeout=300,check=control.check)
        database='vwref_'+uuid.uuid4().hex[:24]
        context=jac.provision(remote,version,prepared,task/'formal-provision-app',database,
            route=control.route,children=control.children,version_plan_ref=jac.ref(task/'version.json'),
            configs=configs,auth=auth,admin=control.admin,check=control.check)
        private(cfg/'context.json',context)
        # Physical data verification precedes ordinary view installation.
        remote.rpc('start')
        physical=control.query(database,"SELECT kind,arch_type,arch_module,count(*)::int AS n FROM anchors GROUP BY 1,2,3 ORDER BY 1,2,3")
        write(task/'physical-types.json',physical)
        validate_physical_modules(physical['rows'],case_id)
        assert control.query(database,"SELECT count(*)::int AS n FROM anchors WHERE kind IN ('NodeAnchor','EdgeAnchor') AND arch_type NOT IN ('Root') AND root_id IS DISTINCT FROM $1::uuid",[str(uuid.UUID(context['root']))])['rows'][0]['n']==0
        control.query(database,port_directory(case_id).joinpath('views.sql').read_text())
        schema=control.query(database,"SELECT json_build_object('version',version(),'indexes',(SELECT json_agg(row_to_json(x)) FROM (SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY tablename,indexname)x),'columns',(SELECT json_agg(row_to_json(x)) FROM (SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='public' ORDER BY table_name,ordinal_position)x)) AS schema")
        write(task/'database-schema.json',schema)
        write(task/'fixture-state-before.json',control.query(database,'SELECT * FROM anchors ORDER BY id'))
        remote.rpc('stop')
        config=dict(case_id=case_id,database=database,prepared=prepared.public_metadata(),catalog=catalog,
           configs=configs,version=jac.ref(task/'version.json'),fixture_seed=42,visitweave_commit=old['visitweave_commit'],runtime_diff=old['runtime_diff'],
           selection=jac.ref(selection_path),arms=ARMS if selection['generated_semantics_passed'] else [a for a in ARMS if a!='reformulator'],main_counts=dict(cold=1,warmup=2,evaluation=8),repeats=3,
           cache='New application/model/pool per cell; same fixture DB; task PG restart per cell; OS cache not flushed',
           runtime_freeze=old['source_freeze'],views=jac.ref(port_directory(case_id)/'views.sql'),created=stamp())
        write(task/'prepared.json',config)
        print(json.dumps(dict(prepared=True,task=str(task),database=database)),flush=True)
    finally:control.close()

def port_directory(case_id):
    parts=case_id.split('/')
    return INPUTS/'ports'/'deep'/parts[1] if parts[0]=='deep' else INPUTS/'ports'/parts[0]


def load_prepared(task,config):
    from adapters import Prepared
    bound,app,family=jac.bind_case(config['case_id'])
    m=config['prepared']
    return Prepared(m['case'],Path(m['source_dir']),m['environment'],m['fixture_metadata'],m['operations'],bound.setup,bound.verify,
        lambda client,op,envelope,context:bound.compare(client,op,envelope))


def run(task,stage,generated):
    task=Path(task).resolve();config=json.loads((task/'prepared.json').read_text())
    selection=json.loads(Path(config['selection']['path']).read_text());assert jac.ref(config['selection']['path'])==config['selection']
    assert Path(generated).resolve()==Path(selection['generated_directory']).resolve()
    arms=config['arms']
    stage_dir=task/stage;assert not stage_dir.exists();stage_dir.mkdir()
    sources=list(HERE.glob('*.py'))+list((HERE/'js').glob('*.js'))+[port_directory(config['case_id'])/'views.sql']
    for directory in (port_directory(config['case_id']),Path(selection['original_directory']),Path(generated).resolve()):
        sources+=list(directory.rglob('*.js'))+list(directory.glob('*.py'))
    if config['case_id'].startswith('deep/'):
        sources+=list((INPUTS/'ports/deep').glob('*.py'))
    sources+=list(Path(config['prepared']['source_dir']).glob('*.jac'))+list(Path(config['prepared']['source_dir']).glob('*.py'))+list(Path(config['prepared']['source_dir']).joinpath('dataset').glob('*.json'))
    source_binding=[jac.ref(p) for p in sorted(set(sources)) if p.is_file()]
    write(stage_dir/'sources.json',source_binding)
    control=Controller(task);index=dict(stage=stage,started=stamp(),rows=[],passed=False)
    try:
        control.start()
        sys.path.insert(0,str(jac.EXEC))
        prepared=load_prepared(task,config);version=json.loads((task/'version.json').read_text())
        auth=json.loads((task/'private/auth.json').read_text());context=json.loads((task/'private/context.json').read_text())
        counts=dict(cold=1,warmup=1,evaluation=2) if stage=='pilot' else config['main_counts']
        repeats=1 if stage=='pilot' else config['repeats']
        deadline=600 if stage=='pilot' else json.loads((task/'pilot/index.json').read_text())['recommended_cell_timeout_seconds']
        for rep in range(repeats):
            order=arms[rep%len(arms):]+arms[:rep%len(arms)]
            for arm in order:
                cell=dict(case_id=config['case_id'],repeat=rep,arm=arm)
                name=f'formal-cell-{stage}-r{rep}-{arm}';sample=stage_dir/name
                control.active=name;control.sample=sample;control.deadline=time.monotonic()+deadline;start=time.monotonic()
                common=dict(route=control.route,children=control.children,version_plan_ref=config['version'],
                            configs=config['configs'],auth=auth['auth'],context=context,admin=control.admin,
                            counts=counts,cell=cell,check=control.check)
                if arm.startswith('jac-'):
                    mode='off' if arm=='jac-off' else 'adaptive'
                    if arm=='jac-adaptive-wait':
                        common['configs']=dict(config['configs'],adaptive=config['configs']['adaptive-wait'])
                    summary=jac.run_one_cell(control.remote,version,prepared,sample,config['database'],mode=mode,catalog_ref=config['catalog'],**common)
                else:
                    from js_side import run_one_cell
                    workload=config['case_id']
                    app=Path(selection['original_directory']) if arm=='sequelize' else Path(generated).resolve()
                    summary=run_one_cell(control.remote,version,prepared,sample,config['database'],
                        arm='sequelize_original' if arm=='sequelize' else 'reformulator',
                        app_directory=app,jwt_secret=auth['jwt_secret'],workload=workload,
                        environment={'NODE_PATH':str(DEPENDENCIES)},**common)
                elapsed=time.monotonic()-start
                summary_ref=jac.ref(sample/'summary.json')
                # All app children and task PG have stopped; archive outside HTTP and pilot timing.
                control.deadline=None
                with control.sample_lock:control.sample=None
                from archive_cell import preserve_cell
                receipt=preserve_cell(sample,control.remote,task/'archives'/stage/name,check=control.check)
                index['rows'].append(dict(cell=cell,summary=summary_ref,archive_receipt=receipt,passed=summary['passed'],elapsed_seconds=elapsed))
                control.sample=None
                write(stage_dir/'index.json',index)
                print(json.dumps(dict(completed=len(index['rows']),total=repeats*len(arms),cell=name,passed=summary['passed'])),flush=True)
                control.deadline=None
        index['passed']=all(r['passed'] for r in index['rows'])
        # Startup/admin/verify included: timeout derived from slowest actual pilot cell,
        # with extra allowance for longer main evaluation count, not chosen by performance.
        if stage=='pilot':index['recommended_cell_timeout_seconds']=max(120,round(max(r['elapsed_seconds'] for r in index['rows'])*4))
    except BaseException as error:
        index['failure']=dict(type=type(error).__name__,message=str(error),traceback=traceback.format_exc(),active=control.active)
        raise
    finally:
        control.close();index['finished']=stamp()
        index['sources']=jac.ref(stage_dir/'sources.json')
        index['source_after_passed']=all(jac.ref(r['path'])==r for r in source_binding)
        if not index['source_after_passed']:index['passed']=False
        write(stage_dir/'index.json',index)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','pilot','main']);p.add_argument('--task',required=True);p.add_argument('--case');p.add_argument('--generated');p.add_argument('--runtime-plan')
    a=p.parse_args()
    if a.action=='prepare':prepare(a.task,a.case,a.runtime_plan)
    else:run(a.task,a.action,a.generated)
