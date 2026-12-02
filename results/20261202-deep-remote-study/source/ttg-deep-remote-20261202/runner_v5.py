"""Fixed-case automation: owned template clones, PG restart, local Jac; no historical timing carry."""
import argparse,gzip,hashlib,json,os,secrets,shutil,sys,time,signal,threading
from contextlib import contextmanager
from pathlib import Path
from smoke import ROOT,OWN,E,RUNTIME,Server as SmokeServer,admin,rpc,ref,write
from client_v2 import Client
from metrics_v3 import summarize
VARIANTS=('off','conservative','four_removed')
class BusinessFailure(Exception):pass
class BusinessTimeout(Exception):pass
class SourceGuard:
    def __init__(self,plan,path):
        self.path=path;self.plan_ref=ref(path);self.files=plan['files'];self.stats={}
        for name,digest in self.files.items():
            p=Path(name);assert hashlib.sha256(p.read_bytes()).hexdigest()==digest,'Changed frozen input: '+name
            self.stats[name]=self.stat(p)
    @staticmethod
    def stat(p):
        s=p.stat();return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns
    def check(self):
        assert ref(self.path)==self.plan_ref
        for name,st in self.stats.items():assert self.stat(Path(name))==st,'Frozen input modified: '+name
    def end(self):
        self.check()
        for name,digest in self.files.items():assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest

class Server(SmokeServer):
    def __init__(self,directory,database,environment,runtime,variant):
        super().__init__(directory,database,environment,runtime,variant)
        self.client=Client(directory,self.client.port,self.client.control)
        self.allow_abort=False;self.forced_abort=[]
    def stop(self):
        process=self.process
        try:result=super().stop()
        except RuntimeError:
            if not self.allow_abort or self.process is None or self.process.poll()is None:raise
            self.forced_abort.append(dict(pid=self.process.pid,exit_code=self.process.returncode,reason='Declared business timeout/failure; forced owned-server stop, no accepted sample'))
            self.process=None
            return
        if process is not None and not self.allow_abort:
            assert process.returncode==0,'Local server did not exit naturally0; preserve DB/evidence'
        return result

def config(directory,variant):
    enabled=variant!='off';values=dict(topology_index=True,prefetch_limit=2048,prefetch_workers=1,cross_root_resolve=True,
        async_prefetch='thread',ttg_prefetch_model='always',prefetching='ttg_dependency'if enabled else'none',ttg_fused_sql=enabled,ttg_background_sql=enabled)
    text=['[project]','name = "ttg-deep-remote-20261202"','entry-point = "server.jac"','[run]']
    text.extend(k+' = '+json.dumps(v)for k,v in values.items())
    text.extend(['[serve]','profile = false','[scale.jwt]','secret = "isolated-ttg-suite-development-secret"','algorithm = "HS256"','exp_delta_days = 1'])
    (directory/'jac.toml').write_text('\n'.join(text)+'\n');return values

def prepared(case,directory):
    if case['family']=='tpch':
        from deep_visit_tpch.adapter import prepare_case
        p=prepare_case(case['case_id'],case['scale'],42,directory,state_store=E/'shared-tpch-state')
        def compare(op,envelope,client):return op['compare'](client.one_report(envelope),op['reference'],{})
        return p,p['setup'],p['verify'],compare
    from deep_visit_suite import adapter
    a=adapter(case['app'],case['scale'],42);p=a.prepare_case(a.app,a.scale,42,directory)
    return p,a.setup,a.verify,lambda op,envelope,client:a.compare(client,op,envelope)

def private_context(path,value=None):
    path.parent.mkdir(mode=0o700,exist_ok=True)
    if value is None:return json.loads(path.read_text())
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w')as f:json.dump(value,f)

def compact_closed(directory):
    """Lossless new-study representation only; exact decompressed SHA retained."""
    mapping=json.loads((directory/'lossless-map.json').read_text())if(directory/'lossless-map.json').exists()else[]
    for p in sorted(directory.iterdir()):
        if not p.is_file()or p.name=='summary.json':continue
        if p.suffix not in('.jsonl','.log')and p.name!='requests.json'and not p.name.startswith('response-body-'):continue
        digest=ref(p)['sha256'];q=p.with_name(p.name+'.gz');assert not q.exists()
        with p.open('rb')as src,gzip.open(q,'wb',compresslevel=1)as dst:shutil.copyfileobj(src,dst,1024**2)
        h=hashlib.sha256()
        with gzip.open(q,'rb')as f:
            for chunk in iter(lambda:f.read(1024**2),b''):h.update(chunk)
        assert h.hexdigest()==digest
        mapping.append(dict(original_name=p.name,original_sha256=digest,original_bytes=p.stat().st_size,compressed=ref(q)))
        temporary=directory/'lossless-map.pending.json';write(temporary,mapping)
        os.replace(temporary,directory/'lossless-map.json')
        p.unlink() # Only the byte-verified closed new-study copy, never prior evidence.
    if not mapping and not(directory/'lossless-map.json').exists():
        temporary=directory/'lossless-map.pending.json';write(temporary,[]);os.replace(temporary,directory/'lossless-map.json')

def status_start(owner):
    s=rpc('status',owner);assert s['pg_status']in(0,3)
    return dict(before=s,start=rpc('start',owner)if s['pg_status']==3 else None)

def capacity(plan,owner):
    local=shutil.disk_usage(ROOT).free;remote=rpc('status',owner)['remote_free_bytes']
    assert local>=plan['guards']['local_start_bytes'],'Local startup capacity guard'
    assert remote>=plan['guards']['remote_start_bytes'],'Remote startup capacity guard'
    return dict(local_free_bytes=local,remote_free_bytes=remote)

@contextmanager
def storage_watch(output,plan):
    """Same controller SIGINT/finally-stop pattern as accepted ia_runner.storage_watch."""
    done=threading.Event();failures=[]
    def watch():
        tick=0
        while not done.wait(10):
            try:
                local=shutil.disk_usage(ROOT).free;assert local>plan['guards']['local_active_bytes'],'Local active floor'
                tick+=1
                if tick%6==0:
                    remote=rpc('status',plan['remote_owner'])['remote_free_bytes'];assert remote>plan['guards']['remote_active_bytes'],'Remote active floor'
            except BaseException as error:
                failures.append(type(error).__name__+': '+str(error));write(output/'storage-stop.json',dict(passed=False,error=failures[-1],time_ns=time.time_ns(),action='Owned controller SIGINT; case/DB preserved'))
                os.kill(os.getpid(),signal.SIGINT);return
    thread=threading.Thread(target=watch,daemon=True,name='owned-storage-watch');thread.start()
    try:yield
    finally:done.set();thread.join();assert not failures,'Storage watchdog stopped this stage'

def build_template(case,plan,guard):
    registry_path=Path(plan.get('template_registry',E/'template-registry-v1.json'));registry=json.loads(registry_path.read_text())if registry_path.exists()else{}
    key=case['fixture_key']
    if key in registry:
        t=registry[key];assert t['fixture_key']==key and(t['plan']==guard.plan_ref or t.get('carry_to_plan')==guard.plan_ref)
        private_context(Path(t['private_context']));return t
    directory=Path(plan['template_root'])/key;assert not directory.exists()
    p,setup,verify,_=prepared(case,directory);config(directory,'off');database='ttg_tpl_'+secrets.token_hex(6)
    server=Server(directory,database,p.get('environment',{}),Path(plan['runtime_roots']['off']),'off');client=server.client
    receipt=dict(passed=False,fixture_key=key,database=database,plan=guard.plan_ref,fixture_metadata=p['fixture_metadata'])
    owner=plan['remote_owner'];context_path=Path(plan['private_context_root'])/f'{key}.json'
    try:
        receipt['entry']=status_start(owner);admin('CREATE DATABASE '+database);server.start()
        auth=dict(identities=[dict(type='username',value='deep_study_actor')],credential=dict(type='password',password='isolated-deep-study-password'))
        client.post('/user/register',auth);login=client.post('/user/login',dict(identity=auth['identities'][0],credential=auth['credential']));client.token=login.get('data',login)['token']
        context=setup(client);receipt['state_verified']=bool(verify(client,context,'template_preverify'))
        server.stop();receipt['analyze']=admin('ANALYZE',database)
        receipt['active0']=admin("SELECT count(*) FROM pg_stat_activity WHERE datname='"+database+"'")
        assert receipt['active0']['rows'][0][0]==0;guard.check()
        private_context(context_path,dict(context=context,token=client.token))
        receipt.update(passed=True,private_context=str(context_path),secret_contents_NOT_hashed=True)
        write(directory/'template.json',receipt);registry[key]=dict(receipt,receipt=ref(directory/'template.json'))
        write(registry_path,registry);return registry[key]
    finally:
        server.stop();write(directory/'requests.json',client.requests);receipt['remote_stop']=rpc('stop',owner)
        write(directory/'template-lifecycle.json',receipt);compact_closed(directory)

def sample(case,variant,phase,repeat,plan,guard,template,output):
    name=f"{case['key']}-{variant}-{phase}-{repeat}";directory=output/name;assert not directory.exists()
    p,_,verify,compare=prepared(case,directory);settings=config(directory,variant)
    database='ttg_case_'+secrets.token_hex(6);server=Server(directory,database,p.get('environment',{}),Path(plan['runtime_roots'][variant]),variant);client=server.client
    private=private_context(Path(template['private_context']));context=private['context'];client.token=private['token']
    value=dict(passed=False,status='running',case=case,variant=variant,phase=phase,repeat=repeat,database=database,template_receipt=template['receipt'],plan=guard.plan_ref,
        runtime=plan['runtimes'][variant],run=settings,fixture_metadata=p['fixture_metadata'],started_utc=__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat())
    owner=plan['remote_owner'];stop_receipt=None
    try:
        value['capacity_start']=capacity(plan,owner);value['entry']=status_start(owner)
        active=admin("SELECT count(*) FROM pg_stat_activity WHERE datname='"+template['database']+"'");assert active['rows'][0][0]==0
        value['template_active0']=active;value['clone']=admin('CREATE DATABASE '+database+' TEMPLATE '+template['database'])
        server.start();client.phase='setup_verify';value['prestate_passed']=bool(verify(client,context,'clone_preverify'))
        server.stop();value['analyze']=admin('ANALYZE',database)
        value['database_size_before_restart']=admin('SELECT pg_database_size(current_database())',database)
        value['active0_before_restart']=admin("SELECT count(*) FROM pg_stat_activity WHERE datname='"+database+"'");assert value['active0_before_restart']['rows'][0][0]==0
        value['restart_stop']=rpc('stop',owner);value['restart_start']=rpc('start',owner)
        before=value['restart_stop']['before']['pid'];after=value['restart_start']['after']['pid'];assert before!=after
        value['PG_restart_OS_pagecache_NOT_cleared']=True
        server.start();client.phase='workflow';value['operations']=[]
        for operation in p['operations']:
            try:envelope=client.walker(operation['walker'],operation['body'])
            except TimeoutError as error:raise BusinessTimeout(str(error))from error
            except AssertionError as error:
                if 'HTTP/native failure'in str(error):raise BusinessFailure(str(error))from error
                raise
            try:proof=compare(operation,envelope,client)
            except AssertionError as error:raise BusinessFailure('Business oracle mismatch: '+str(error))from error
            value['operations'].append(dict(op_id=operation['op_id'],passed=True,proof=proof))
        client.phase='verify';value['poststate_passed']=bool(verify(client,context,'postbusiness'))
        server.stop();server.start();client.phase='restart_verify';value['persistence_passed']=bool(verify(client,context,'restart_verify'));server.stop()
        assert all(s.poll()==0 for s in server.services),'Accepted path requires every local service naturalexit0'
        write(directory/'requests.json',client.requests);metrics=summarize(directory,variant,database);write(directory/'metrics.json',metrics)
        value['metrics']=ref(directory/'metrics.json');guard.check();value.update(passed=True,status='accepted')
        value['drop']=admin('DROP DATABASE '+database)
    except (BusinessFailure,BusinessTimeout)as error:
        server.allow_abort=True
        value.update(status='timeout'if isinstance(error,BusinessTimeout)else'failed_business',error=str(error),failed_database_preserved=True)
    except BaseException as error:
        value.update(status='failed_infrastructure_or_integrity',error=type(error).__name__+': '+str(error),failed_database_preserved=True);raise
    finally:
        try:server.stop()
        finally:
            stop_receipt=rpc('stop',owner);value['stopped']=stop_receipt
            value['local_services']=[dict(pid=s.pid,exit_code=s.poll())for s in server.services];assert all(s.poll()is not None for s in server.services)
            value['forced_owned_server_abort']=server.forced_abort
            write(directory/'requests.json',client.requests);write(directory/'summary.json',value)
            compact_closed(directory);guard.check()
    return dict(status=value['status'],passed=value['passed'],summary=ref(directory/'summary.json'),variant=variant,phase=phase,repeat=repeat,case_key=case['key'],metrics=value.get('metrics'))

def run(plan_path,case_key,stage,output):
    plan_path=Path(plan_path).resolve();plan=json.loads(plan_path.read_text());assert plan['kind']=='deep-local-remote-v1'
    guard=SourceGuard(plan,plan_path);case=next(c for c in plan['cases']if c['key']==case_key);assert case['status']=='planned'
    output=Path(output).resolve();assert output.is_relative_to(E)and not output.exists();output.mkdir(parents=True)
    index=dict(passed=False,status='running',case=case,stage=stage,plan=guard.plan_ref,creator_pid=os.getpid(),rows=[]);write(output/'index.json',index)
    try:
        capacity(plan,plan['remote_owner'])
        with storage_watch(output,plan):template=build_template(case,plan,guard)
        phases=[('correctness',0)]if stage=='correctness'else[('excluded_warmup',-1)]+[('measured',r)for r in range(5)]
        accepted=set(VARIANTS)
        if stage=='primary':
            binding=plan.get('correctness_carry',{}).get(case_key)
            path=Path(binding['index']['path'])if binding else E/'correctness-v5'/case_key/'index.json'
            if binding:assert ref(path)==binding['index']
            correctness=json.loads(path.read_text())
            assert correctness['status']=='complete'and correctness['source_after_passed']and(correctness['plan']==guard.plan_ref or binding is not None)and len(correctness['rows'])==3
            accepted={r['variant']for r in correctness['rows']if r['status']=='accepted'}
            index['correctness_terminal_cells']=[dict(variant=r['variant'],status=r['status'],summary=r['summary'],n=0,timing=None)for r in correctness['rows']if r['variant']not in accepted]
        for phase,repeat in phases:
            offset=0 if phase=='correctness'else max(0,repeat)%3;order=VARIANTS[offset:]+VARIANTS[:offset]
            for variant in order:
                if variant not in accepted:continue
                guard.check()
                with storage_watch(output,plan):row=sample(case,variant,phase,repeat,plan,guard,template,output)
                index['rows'].append(row);write(output/'index.json',index)
                print(json.dumps(dict(case=case_key,stage=stage,finished=len(index['rows']),status=row['status'],variant=variant)),flush=True)
                assert shutil.disk_usage(ROOT).free>=plan['guards']['local_between_bytes'],'Between-case capacity guard'
        guard.end();index.update(passed=all(r['passed']for r in index['rows']),status='complete',source_after_passed=True)
    except BaseException as error:index.update(status='failed',error=type(error).__name__+': '+str(error));raise
    finally:write(output/'index.json',index)

def cleanup_templates(plan_path):
    """Only this study's known successful template DBs; failed sample DBs remain."""
    plan_path=Path(plan_path).resolve();plan=json.loads(plan_path.read_text());guard=SourceGuard(plan,plan_path)
    registry=json.loads(Path(plan.get('template_registry',E/'template-registry-v1.json')).read_text());owner=plan['remote_owner'];receipt=dict(dropped=[],failed_sample_databases='Untouched')
    try:
        receipt['entry']=status_start(owner)
        for key,t in registry.items():
            assert t['passed']and(t['plan']==guard.plan_ref or t.get('carry_to_plan')==guard.plan_ref)and t['fixture_key']==key and t['database'].startswith('ttg_tpl_')
            p=Path(t['receipt']['path']);assert ref(p)==t['receipt']and p.is_relative_to(E/'templates-v1')
            active=admin("SELECT count(*) FROM pg_stat_activity WHERE datname='"+t['database']+"'");assert active['rows'][0][0]==0
            dropped=admin('DROP DATABASE '+t['database']);receipt['dropped'].append(dict(database=t['database'],active0=active,drop=dropped))
        guard.end();receipt['passed']=True
    finally:
        receipt['stopped']=rpc('stop',owner);write(E/'template-cleanup-v1.json',receipt)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--case');p.add_argument('--stage',choices=('correctness','primary'));p.add_argument('--output',type=Path);p.add_argument('--cleanup-templates',action='store_true')
    a=p.parse_args()
    if a.cleanup_templates:cleanup_templates(a.plan)
    else:
        assert a.case and a.stage and a.output;run(a.plan,a.case,a.stage,a.output)
