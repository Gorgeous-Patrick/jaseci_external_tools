"""Four-app before/after short sanity; preserved native workload and paired inputs."""
import argparse,hashlib,json,os,shutil,subprocess,time,sys,uuid
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
E=ROOT/'project-notes/measurements/visitweave-region-wait-fix-20261216'
PLAN=ROOT/'project-notes/measurements/visitweave-capacity-trial-20261215/plan-v3/runtime-large-plan.json'
from cases import APPS,specification
from remote_owned import Remote

def write(p,v):p.write_text(json.dumps(v,indent=2))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--stage',choices=['pilot','main'],required=True);p.add_argument('--attempt',required=True);args=p.parse_args()
 assert args.attempt.replace('-','').isalnum()
 E.mkdir(parents=True,exist_ok=True);out=E/('ssd-'+args.attempt);out.mkdir()
 frozen=json.loads((E/'runtime-binding.json').read_text());plan=json.loads(PLAN.read_text())
 assert all(sha(Path(r['path']))==r['sha256'] for version in frozen['versions'].values() for r in version['files']),'Runtime source drift'
 sources=list(HERE.glob('*.py'))+[E/'runtime-binding.json',PLAN]
 sources+=list((ROOT/'jaseci_external_tools/rw_workflow_suite').glob('*.py'))+list((ROOT/'jaseci_external_tools/deep_visit_suite').glob('*.py'))
 sources+=[Path(specification(a)['source']) for a in APPS]+[ROOT/'reproduction/ttg-sqlblock-performance-20261203/jdrive_fixture.py',ROOT/'jaseci_external_tools/conditional_business_suite/openfga_check/fixtures.py',ROOT/'jaseci_external_tools/conditional_business_suite/openfga_check/oracle.py']
 before={str(x):sha(x) for x in set(sources)};write(out/'source-before.json',before)
 copies=out/'source';copies.mkdir()
 for name in before:
  x=Path(name);dest=copies/x.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(x,dest)
 remote=None;child=None
 index=dict(passed=False,start_wall=time.time(),pid=os.getpid(),argv=sys.argv,cells=[],protocol=dict(timer='sum of full native operation times including context/open/root/start lookup, business, drain, commit, context close; Deep workflow has all3 fixed operations. NoHTTP.',samples=['cold','warmup','eval','eval','eval'],modes=['off','base','adaptive'],versions=['before','after'],repeats=3,wait=True,worker_count=1,reset='native write reset only forRW and complete physical verification outside timing',engineering_regression_threshold=1.05,statistical_equivalence_claim=False,database='same stopped task-owned clarity1 PG direct55436; one NEW verifiedDB per app reused sequentially; newprocess/model eachcell; same fixed source path; RW reset before every workflow; no forced OS/DB cold caches',dispatch='resolve same-source walker from current loaded business module; strict Deep enqueued/wait/publication assertions',storage='NEW dedicated SSD owner; PGDATA/WAL/live log on /dev/sda1; same PostgreSQL settings and durability as HDD study',reason='Explicit ANALYZE before each process measurement, after exact fixture reset/preverification; previous captures retained and excluded from this batch',statistics='ANALYZE outside timing before every process; anchors reltuples checked against complete physical fixture count'))
 write(out/'index.json',index)
 try:
  assert shutil.disk_usage(E).free>4*1024**3
  ownerdir=E/'owner-ssd-v2';remote=Remote(ownerdir) if ownerdir.exists() else Remote.initialize(ownerdir)
  status=remote.rpc('status');assert status['pg_status']==3 and not status['pidfile_exists']
  remote.rpc('start');secret=json.loads((ownerdir/'credentials.json').read_text());conn=out/'private-connection.json'
  with os.fdopen(os.open(conn,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:json.dump(dict(host='141.212.48.139',port=remote.reservation['port'],user=secret['user'],password=secret['password'],database='postgres'),f)
  index['initial_remote_health']=remote.rpc('health');assert index['initial_remote_health']['passed'];last_health=time.time()
  timeout=300
  if args.stage=='main':
   accepted=[json.loads(x.read_text()) for x in sorted(E.glob('ssd-pilot*/index.json')) if json.loads(x.read_text()).get('passed')]
   assert accepted,'Eight before/after adaptive pilots must pass'
   observed=max(x['elapsed_s'] for x in accepted[-1]['cells']);timeout=max(120,int(observed*8+30));index['timeout_basis']=dict(pilot_max_cell_seconds=observed,timeout_seconds=timeout)
  index['owner']=remote.reservation['owner'];index['runtime_binding_sha256']=sha(E/'runtime-binding.json')
  for app in APPS:
   spec=specification(app)
   case_root=out/('shared-'+app);case_root.mkdir();project=case_root/'app';project.mkdir();case_db='vwrw_'+uuid.uuid4().hex[:20];metadata=case_root/'fixture-metadata.json'
   for repeat in range(1 if args.stage=='pilot' else 3):
    modes=['adaptive'] if args.stage=='pilot' else ['off','base','adaptive'];modes=modes[repeat%len(modes):]+modes[:repeat%len(modes)]
    for mode in modes:
     versions=['before','after'] if (repeat+['off','base','adaptive'].index(mode))%2==0 else ['after','before']
     for version in versions:
      cellid=f'{app}-r{repeat}-{mode}-{version}';cell=out/cellid;cell.mkdir()
      shutil.copyfile(spec['source'],project/'server.jac')
      if app=='watershed_larger':shutil.copyfile(ROOT/'jaseci_external_tools/deep_visit_suite/native_seed.py',project/'native_seed.py')
      names=[k for k in spec['node_types']+spec['edge_types']+[spec['walker']] if k!='GenericEdge']
      nd='{'+','.join(json.dumps(k)+':'+k for k in spec['node_types'])+'}';ed='{'+','.join(json.dumps(k)+':'+k for k in spec['edge_types'])+'}'
      generic='import from jaclang.runtime.archetype { GenericEdge }\n' if 'GenericEdge' in spec['edge_types'] else ''
      (project/'bench.jac').write_text('import from server { '+', '.join(names)+' }\n'+generic+'import from support { run }\nwith entry { run('+nd+','+ed+','+spec['walker']+'); }\n')
      env=os.environ|plan['environment']|dict(RW_APP=app,RW_MODE=mode,RW_RESULT=str(cell/'result.json'),RW_PROJECT=str(project),RW_CONNECTION=str(conn),RW_DATABASE=case_db,RW_METADATA=str(metadata),RW_EXISTING='1' if metadata.exists() else '0',RW_PILOT='1' if args.stage=='pilot' else '0',TTG_RUNTIME_SOURCE=frozen['versions'][version]['root'],TTG_RUNTIME_CACHE=str(E/('runtime-cache-'+version)),TTG_CACHE_DIR=str(E/('compiler-cache-'+version)))
      command=plan['launch_argv']+['-B',str(HERE/'bootstrap.py')];start=time.time()
      record=dict(id=cellid,app=app,mode=mode,version=version,repeat=repeat,command=command,database=env['RW_DATABASE'],started=start,timeout_seconds=timeout,passed=False)
      with (cell/'native.log').open('x') as log:
       child=subprocess.Popen(command,env=env,cwd=project,stdout=log,stderr=subprocess.STDOUT);record['pid']=child.pid;write(cell/'started.json',record);peak=0;missing_rss=0
       while child.poll() is None:
        if time.time()-last_health>30:
         health=remote.rpc('health');assert health['passed'],'SSD capacity or log cap';last_health=time.time()
        if time.time()-start>timeout:raise TimeoutError('Cell deadline: '+cellid)
        if shutil.disk_usage(E).free<4*1024**3:raise RuntimeError('4GiB local floor')
        try:
         lines=Path(f'/proc/{child.pid}/status').read_text().splitlines();rss=next((int(l.split()[1])*1024 for l in lines if l.startswith('VmRSS:')),None)
         if rss is None:
          missing_rss+=1
          if child.poll() is not None:break
          if missing_rss>=3:raise RuntimeError('Live process RSS unavailable for three samples')
          time.sleep(1);continue
         missing_rss=0
         peak=max(peak,rss)
         if rss>4*1024**3:raise RuntimeError('4GiB own child RSS cap')
        except FileNotFoundError:pass
        time.sleep(1)
      record.update(exit_code=child.returncode,elapsed_s=time.time()-start,peak_rss=peak);write(cell/'stopped.json',record)
      assert child.returncode==0,'Native failed, preserved: '+str(cell/'native.log')
      value=json.loads((cell/'result.json').read_text());assert value['passed']
      assert len(value['results'])==(1 if args.stage=='pilot' else 5)
      record['passed']=True;record['result']=str(cell/'result.json');index['cells'].append(record);write(out/'index.json',index)
      print(json.dumps(dict(completed=len(index['cells']),cell=cellid,seconds=record['elapsed_s'])),flush=True)
  index['passed']=True
 except BaseException as exc:index['error']=type(exc).__name__+': '+str(exc);raise
 finally:
  if child is not None and child.poll() is None:
   child.terminate()
   try:child.wait(timeout=15)
   except subprocess.TimeoutExpired:child.kill();child.wait(timeout=10)
  index['cleanup_errors']=[]
  if remote is not None:
   try:index['stopped']=remote.rpc('stop');index['status']=remote.rpc('status')
   except BaseException as exc:index['cleanup_errors'].append(type(exc).__name__+': '+str(exc));index['passed']=False
  index['end_wall']=time.time();index['source_after_passed']=all(Path(k).exists() and sha(Path(k))==v for k,v in before.items()) and all(sha(Path(r['path']))==r['sha256'] for version in frozen['versions'].values() for r in version['files']);write(out/'index.json',index)
if __name__=='__main__':main()
