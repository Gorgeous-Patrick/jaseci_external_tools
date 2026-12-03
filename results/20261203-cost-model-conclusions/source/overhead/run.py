"""Small frozen27-cell external control. No production edits/oldDB reuse/DROP."""
import argparse
from collections import Counter
import hashlib,json,os,resource,secrets,socket,subprocess,sys,threading,time
from pathlib import Path

HERE=Path(__file__).resolve().parent
EXEC=HERE.parent/'ttg-cost-model-accuracy-20261203/execution'
sys.path.insert(0,str(EXEC))
from adapters import prepare,ref
from remote import RemoteOwned
from run import admin,free_port,write,checked,load
from formal_server import FormalServer
from formal_support import mode_settings

def tree(path):return sum(p.stat().st_size for p in Path(path).rglob('*') if p.is_file() and not p.is_symlink())

class Guard:
    def __init__(self,plan,children):
        self.plan,self.children=plan,children;self.error=None;self.done=threading.Event()
        self.deadline=time.monotonic()+1200
    def check(self):
        if self.error:raise RuntimeError(self.error)
        r=self.plan['RAM_root'];assert time.monotonic()<self.deadline,'20minute diagnostic deadline'
        assert tree(r)<=2*1024**3,'2GiB NEWdiagnostic RAMfiles cap'
        assert tree(Path(r)/'cache')<=512*1024**2,'512MiB NEWcache cap'
        assert tree(HERE)<=4*1024**2,'4MiB fixed NEWsource/proof workspace budget'
        assert __import__('shutil').disk_usage(HERE).free>128*1024**2,'NEWdiagnostic128MiB diskfloor; NOT oldstudy2GiB waiver'
        assert __import__('shutil').disk_usage('/dev/shm').free>2*1024**3
    def watch(self):
        while not self.done.wait(1):
            try:self.check()
            except BaseException as e:
                self.error=type(e).__name__+': '+str(e)
                for p in list(self.children):
                    if p.poll() is None:p.terminate()
                return
    def require_ok(self):self.check()

def private(path,data):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:f.write(data)

def login(client,auth,register=False):
    if register:client.post('/user/register',dict(identities=[dict(type='username',value=auth['username'])],credential=dict(type='password',password=auth['password'])))
    value=client.post('/user/login',dict(identity=dict(type='username',value=auth['username']),credential=dict(type='password',password=auth['password'])))
    client.token=value.get('data',value)['token']

def activate(app,configs,arm):
    p=app/'jac.toml'
    if p.is_symlink():assert p.resolve() in configs.values();p.unlink()
    else:assert not p.exists()
    p.symlink_to(configs[arm])

def fingerprints(sample,ids):
    result={rid:Counter() for rid in ids}
    for p in sample.glob('live-wire-*.api.jsonl'):
        for line in p.read_text().splitlines():
            v=json.loads(line);rid=v.get('origin_request_id')
            if str(v['server_generation'])=='2' and rid in result:
                assert v['role']=='foreground'
                result[rid][hashlib.sha256(' '.join(v['sql'].split()).encode()).hexdigest()]+=1
    for p in sample.glob('live-wire-*.batch.jsonl'):
        for line in p.read_text().splitlines():
            v=json.loads(line);i=v['identity'];rid=i.get('origin_request_id')
            if str(i['server_generation'])=='2' and rid in result and v['event']['phase']=='ready':
                assert i['role']=='foreground'
                for s in v['event']['statements']:
                    result[rid][hashlib.sha256(' '.join(s['pos_sql'].split()).encode()).hexdigest()]+=1
    return [dict(result[rid]) for rid in ids]

def run(planpath):
    planpath=Path(planpath).resolve();plan=json.loads(planpath.read_text());assert plan['ready']
    for r in json.loads(checked(plan['sources']).read_text())['files']:checked(r)
    root=Path(plan['RAM_root']);assert not root.exists();root.mkdir(mode=0o700)
    for n in ('cache','private','tmp'): (root/n).mkdir(mode=0o700)
    remote=RemoteOwned(plan['reservation']['path']);status=remote.rpc('status',record=False)
    assert status['pg_status']==3 and not status['pidfile_exists']
    children=[];guard=Guard(plan,children)
    original_popen=subprocess.Popen
    def tracked(*a,**k):p=original_popen(*a,**k);children.append(p);return p
    subprocess.Popen=tracked
    watcher=threading.Thread(target=guard.watch,daemon=True);watcher.start()
    route=dict(local_port=free_port(),owner=remote.reservation['owner']);routepath=root/'route.json';write(routepath,route)
    log=(root/'tunnel.log').open('x');tunnel=None;index=dict(passed=False,plan=ref(planpath),rows=[])
    try:
        tunnel=subprocess.Popen(remote.tunnel_argv(route['local_port']),stdout=log,stderr=subprocess.STDOUT)
        until=time.monotonic()+30
        while True:
            guard.require_ok();assert tunnel.poll() is None
            try:
                with socket.create_connection(('127.0.0.1',route['local_port']),timeout=1):break
            except OSError:
                if time.monotonic()>until:raise TimeoutError('tunnel readiness')
                time.sleep(.1)
        remote_initial=remote.capacity()
        for ci,case in enumerate(plan['cases']):
            app=root/('formal-fixture-overhead-'+str(ci));prepared=prepare(case,app,state_store=app/'state-store')
            write(app/'formal-fixture-owner.json',dict(owner=route['owner'],source_dir=str(app),new_formal_only=True))
            cache=root/'cache'/str(ci);cache.mkdir();(app/'.jac').symlink_to(cache)
            auth=dict(username='overhead_'+secrets.token_hex(8),password=secrets.token_hex(20));jwt=secrets.token_hex(32)
            configs={}
            for arm in plan['arms']:
                cfg=root/'private'/(str(ci)+'-'+arm+'.toml');configs[arm]=cfg
                settings=mode_settings('off' if arm=='off' else 'probability')
                text=['[project]','name="ttg-model-overhead"','entry-point="server.jac"','[run]']+[k+' = '+json.dumps(v) for k,v in settings.items()]
                text+=['[serve]','profile=false','[scale.jwt]','secret='+json.dumps(jwt),'algorithm="HS256"','exp_delta_days=1']
                private(cfg,'\n'.join(text)+'\n')
            private(root/'private'/('auth-'+str(ci)+'.json'),json.dumps(auth))
            activate(app,configs,'off');provision=root/('formal-provision-overhead-'+str(ci));provision.mkdir()
            database='accuracy_'+secrets.token_hex(12);remote.rpc('start',record=False);guard.require_ok()
            admin(plan,routepath,'create',database,provision/'admin.log')
            server=FormalServer(provision,plan,prepared,database,remote,route,children)
            server.start(dict(plan=ref(planpath),arm='off'));login(server.client,auth,True)
            context=prepared.setup(server.client);prepared.verify(server.client,context,'setup_verify');server.stop();remote.rpc('stop',record=False)
            private(root/'private'/('context-'+str(ci)+'.json'),json.dumps(context))
            for cell in [c for c in plan['cells'] if c['case_id']==case]:
                guard.require_ok();activate(app,configs,cell['arm'])
                sample=root/cell['cell_id'];sample.mkdir();remote.rpc('start',record=False)
                server=FormalServer(sample,plan,prepared,database,remote,route,children)
                server.start(dict(plan=ref(planpath),arm='off'));login(server.client,auth)
                prepared.verify(server.client,context,'pre_verify');guard.require_ok()
                admin(plan,routepath,'analyze',database,sample/'analyze.log');server.stop();before=remote.rpc('stop',record=False);guard.require_ok();after=remote.rpc('start',record=False)
                write(sample/'restart.json',dict(before=before,after=after,no_inspection_after_restart=True,OS_cache_cleared=False))
                ids=[];workflows=[];usage=resource.getrusage(resource.RUSAGE_CHILDREN);elapsed=time.monotonic()
                server.start(dict(plan=ref(planpath),arm=cell['arm'],model_seed=42+cell['repeat']))
                for wi in range(17):
                    phase='cold' if wi==0 else 'training' if wi<=8 else 'evaluation';receipts=[]
                    for op in prepared.operations:
                        guard.require_ok();value=prepared.invoke(server.client,op,context,phase=phase)
                        prepared.compare(server.client,op,value,context);r=server.client.requests[-1]
                        assert r['post_response_drain']['observed_pool_futures']==0
                        ids.append(r['request']);receipts.append(dict(request_id=r['request'],http_ms=r['http_e2e_ms']))
                    workflows.append(dict(index=wi,phase=phase,business_requests=receipts,total_http_ms=sum(r['http_ms'] for r in receipts)))
                server.stop();end=resource.getrusage(resource.RUSAGE_CHILDREN)
                control=json.loads((sample/'overhead-control-2.json').read_text());assert control['passed']
                counters=control['counts'];api=sum(v for k,v in counters.items() if k.startswith('api_'))
                real_calls=sum(v for k,v in counters.items() if k.startswith('real_'))
                if cell['arm']=='off':assert counters.get('profiles',0)==0 and api==0 and real_calls==0
                else:
                    assert counters.get('profiles',0)>0 and api>0 and counters.get('api_observe',0)>0
                    if cell['arm']=='shadow':assert real_calls>0 and counters.get('real_observe',0)>0 and control['real_history_rows']>0
                    else:assert real_calls==0 and control['real_history_rows']==0
                optional=dict(child_user_cpu_s=end.ru_utime-usage.ru_utime,child_system_cpu_s=end.ru_stime-usage.ru_stime,
                    process_elapsed_including_startup_shutdown_s=time.monotonic()-elapsed,model_only_CPU=False)
                guard.require_ok();server.start(dict(plan=ref(planpath),arm='off'));prepared.verify(server.client,context,'post_verify');server.stop();remote.rpc('stop',record=False)
                metrics=load('_overhead_metrics',checked(plan['metrics_source'])).summarize(sample,'off',database)
                actual_enqueued=[n['summary']['fusion'].get('background_sql',{}).get('enqueued') for n in metrics['native_outcomes']]
                assert all(n in (None,0) for n in actual_enqueued)
                write(sample/'metrics.json',metrics)
                summary=dict(passed=True,cell=cell,workflows=workflows,control=control,optional_process_metadata=optional,
                    FG_fingerprints=fingerprints(sample,ids),business_request_metrics=[r for r in metrics['request_metrics'] if str(r['server_generation'])=='2'],
                    zero_BG_evidence=dict(actual_Futures_zero=True,actual_wire_BG_zero=True,native_enqueue_counters=actual_enqueued),
                    primary_hot_timers=False,full_accuracy_observer=False,allskip_scope_only=True)
                write(sample/'summary.json',summary);index['rows'].append(dict(cell_id=cell['cell_id'],summary=ref(sample/'summary.json')))
                write(root/'index.json',index);print(json.dumps(dict(completed=len(index['rows']),total=27,cell=cell['cell_id'])),flush=True)
                assert remote.capacity()['PG_bytes']-remote_initial['PG_bytes']<=512*1024**2
        comparisons=[]
        for case in plan['cases']:
            for repeat in range(3):
                selected={}
                for row in index['rows']:
                    value=json.loads(checked(row['summary']).read_text())
                    if value['cell']['case_id']==case and value['cell']['repeat']==repeat:selected[value['cell']['arm']]=value
                assert set(selected)==set(plan['arms'])
                off=selected['off']
                signatures=lambda v:[(r['SQL_observed_sent'],r['actual_Ready_cycles']) for r in v['business_request_metrics']]
                equality=all(v['FG_fingerprints']==off['FG_fingerprints'] and signatures(v)==signatures(off) for v in selected.values())
                comparisons.append(dict(case_id=case,repeat=repeat,FG_per_operation_fingerprint_count_Ready_equal=equality,
                    attribution='pure incremental modelwork underfixedneutral-SKIP, conditional on matchedprofilepath' if equality else
                        'conditional runtimeincrement only; FGpaths differ, no puremodel attribution'))
        write(root/'FG-equality.json',comparisons);index.update(passed=True,FG_equality=ref(root/'FG-equality.json'))
    except BaseException as error:index['error']=type(error).__name__+': '+str(error);raise
    finally:
        guard.done.set();watcher.join(timeout=2);errors=[]
        for p in children:
            try:
                if p is not tunnel:
                    if p.poll() is None:p.terminate()
                    p.wait(timeout=90)
            except Exception as e:errors.append(type(e).__name__)
        try:stop=remote.rpc('stop',record=False)
        except Exception as e:stop=None;errors.append(type(e).__name__)
        if tunnel is not None:
            if tunnel.poll() is None:tunnel.terminate()
            tunnel.wait(timeout=30)
        log.close();subprocess.Popen=original_popen
        mismatches=[]
        for r in json.loads(checked(plan['sources']).read_text())['files']:
            try:checked(r)
            except Exception:mismatches.append(r['path'])
        index.update(stopped=stop,tunnel_exit=None if tunnel is None else tunnel.returncode,
            owned_processes=[dict(pid=p.pid,exit_code=p.returncode) for p in children],source_after_passed=not mismatches,
            source_mismatches=mismatches,cleanup_errors=errors,guard_error=guard.error,all_data_preserved=True)
        if errors or mismatches or guard.error:index['passed']=False
        write(root/'index-final.json',index)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True,type=Path);run(p.parse_args().plan)
