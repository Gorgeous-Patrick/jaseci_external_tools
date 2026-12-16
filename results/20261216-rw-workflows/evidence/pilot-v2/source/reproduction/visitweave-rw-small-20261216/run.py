"""Owned, serial, native short study; never starts the paused GB owners."""
import argparse,hashlib,json,os,shutil,subprocess,time,sys,uuid
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
E=ROOT/'project-notes/measurements'/HERE.name
APPS=ROOT/'jaseci_external_tools/rw_workflow_suite'
PLAN=ROOT/'project-notes/measurements/visitweave-capacity-trial-20261215/plan-v3/runtime-large-plan.json'
sys.path.insert(0,str(APPS))
from fixtures import specification
from remote_owned import Remote

def write(p,v):p.write_text(json.dumps(v,indent=2))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--stage',choices=['pilot','main'],required=True);p.add_argument('--attempt',required=True);args=p.parse_args()
 assert args.attempt.replace('-','').isalnum()
 E.mkdir(parents=True,exist_ok=True);out=E/(args.stage+'-'+args.attempt);out.mkdir()
 plan=json.loads(PLAN.read_text());sources=list(HERE.glob('*.py'))+list(APPS.rglob('*.py'))+list(APPS.rglob('*.jac'))+list(APPS.rglob('*.json'))
 sources += [ROOT/'reproduction/ttg-sqlblock-performance-20261203/jdrive_fixture.py',ROOT/'jaseci_external_tools/conditional_business_suite/openfga_check/fixtures.py',ROOT/'jaseci_external_tools/conditional_business_suite/openfga_check/oracle.py',PLAN]
 runtime_manifest=PLAN.with_name('runtime-large-source.json')
 runtime_refs=[r['snapshot'] for r in json.loads(runtime_manifest.read_text())['files']]
 assert all(sha(Path(r['path']))==r['sha256'] for r in runtime_refs),'Frozen runtime drift'
 sources.append(runtime_manifest)
 before={str(x):sha(x) for x in sources};write(out/'source-before.json',before)
 copies=out/'source';copies.mkdir()
 for x in sources:
  dest=copies/x.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(x,dest)
 remote=None;child=None;index=dict(passed=False,start_wall=time.time(),pid=os.getpid(),argv=sys.argv,cells=[],protocol=dict(timer='native complete workflow: context/open/root/start lookup + read-write-read + dependency close/drain + commit + context close; no HTTP',samples=['cold','warmup','eval','eval','eval'],modes=['off','base','adaptive'],wait=True,worker_count=1,reset='native assignment+commit and full state verify outside timer before each workflow',database='new task-owned clarity1 PostgreSQL direct TCP55436; new DB per process; shared OS/DB caches not forcibly cold'))
 write(out/'index.json',index)
 try:
  assert shutil.disk_usage(E).free>4*1024**3
  ownerdir=E/'owner'
  remote=Remote(ownerdir) if ownerdir.exists() else Remote.initialize(ownerdir)
  status=remote.rpc('status');assert status['pg_status']==3 and not status['pidfile_exists']
  remote.rpc('start');secret=json.loads((ownerdir/'credentials.json').read_text());conn=out/'private-connection.json'
  with os.fdopen(os.open(conn,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:json.dump(dict(host='141.212.48.139',port=remote.reservation['port'],user=secret['user'],password=secret['password'],database='postgres'),f)
  timeout=300
  if args.stage=='main':
   pilots=sorted(E.glob('pilot-*/index.json'));accepted=[json.loads(x.read_text()) for x in pilots if json.loads(x.read_text()).get('passed')]
   assert accepted,'All six pilot cells must first pass'
   observed=max(x['elapsed_s'] for x in accepted[-1]['cells']);timeout=max(120,int(observed*8+30));index['timeout_basis']=dict(pilot_max_cell_seconds=observed,timeout_seconds=timeout)
  index['owner']=remote.reservation['owner'];index['runtime_plan_sha256']=sha(PLAN)
  for app in ['jdrive_rw','openfga_rw']:
   spec=specification(app)
   for repeat in range(1 if args.stage=='pilot' else 3):
    modes=['off','base','adaptive'];modes=modes[repeat:]+modes[:repeat]
    for mode in modes:
     cellid=f'{app}-r{repeat}-{mode}';cell=out/cellid;cell.mkdir();project=cell/'app';project.mkdir()
     shutil.copyfile(APPS/app/'app/server.jac',project/'server.jac')
     names=spec['node_types']+spec['edge_types']+[spec['walker']]
     nd='{'+','.join(json.dumps(k)+':'+k for k in spec['node_types'])+'}'
     ed='{'+','.join(json.dumps(k)+':'+k for k in spec['edge_types'])+'}'
     (project/'bench.jac').write_text('import from server { '+', '.join(names)+' }\nimport from support { run }\nwith entry { run('+nd+','+ed+','+spec['walker']+'); }\n')
     env=os.environ|plan['environment']|dict(RW_APP=app,RW_MODE=mode,RW_RESULT=str(cell/'result.json'),RW_PROJECT=str(project),RW_CONNECTION=str(conn),RW_DATABASE='vwrw_'+uuid.uuid4().hex[:20],RW_PILOT='1' if args.stage=='pilot' else '0',TTG_RUNTIME_CACHE=str(E/'runtime-cache'),TTG_CACHE_DIR=str(E/'compiler-cache'))
     command=plan['launch_argv']+['-B',str(HERE/'bootstrap.py')];start=time.time()
     record=dict(id=cellid,app=app,mode=mode,repeat=repeat,command=command,database=env['RW_DATABASE'],started=start,timeout_seconds=timeout,passed=False)
     with (cell/'native.log').open('x') as log:
      child=subprocess.Popen(command,env=env,cwd=project,stdout=log,stderr=subprocess.STDOUT);record['pid']=child.pid;write(cell/'started.json',record)
      peak=0
      while child.poll() is None:
       if time.time()-start>timeout:raise TimeoutError('Cell deadline: '+cellid)
       if shutil.disk_usage(E).free<4*1024**3:raise RuntimeError('4GiB local floor')
       try:
        lines=Path(f'/proc/{child.pid}/status').read_text().splitlines();rss=next(int(l.split()[1])*1024 for l in lines if l.startswith('VmRSS:'));peak=max(peak,rss)
        if rss>4*1024**3:raise RuntimeError('4GiB own child RSS cap')
       except FileNotFoundError:pass
       time.sleep(1)
     record.update(exit_code=child.returncode,elapsed_s=time.time()-start,peak_rss=peak)
     write(cell/'stopped.json',record)
     assert child.returncode==0,'Native failed, preserved: '+str(cell/'native.log')
     value=json.loads((cell/'result.json').read_text());assert value['passed']
     assert len(value['results'])==(1 if args.stage=='pilot' else 5)
     record['passed']=True;record['result']=str(cell/'result.json');index['cells'].append(record);write(out/'index.json',index)
     print(json.dumps(dict(completed=len(index['cells']),cell=cellid,seconds=record['elapsed_s'])),flush=True)
  index['passed']=True
 except BaseException as exc:
  index['error']=type(exc).__name__+': '+str(exc);raise
 finally:
  if child is not None and child.poll() is None:
   child.terminate()
   try:child.wait(timeout=15)
   except subprocess.TimeoutExpired:child.kill();child.wait(timeout=10)
  index['cleanup_errors']=[]
  if remote is not None:
   try:index['stopped']=remote.rpc('stop');index['status']=remote.rpc('status')
   except BaseException as exc:index['cleanup_errors'].append(type(exc).__name__+': '+str(exc));index['passed']=False
  index['end_wall']=time.time();index['source_after_passed']=all(Path(k).exists() and sha(Path(k))==v for k,v in before.items()) and all(sha(Path(r['path']))==r['sha256'] for r in runtime_refs);write(out/'index.json',index)
if __name__=='__main__':main()
