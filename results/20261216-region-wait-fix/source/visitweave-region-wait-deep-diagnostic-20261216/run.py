"""Four diagnostic-only processes after the primary comparison has stopped."""
import hashlib,json,os,shutil,subprocess,sys,time,uuid
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'reproduction/visitweave-region-wait-fix-20261216'))
from remote_owned import Remote
from cases import specification
E=ROOT/'project-notes/measurements/visitweave-region-wait-fix-20261216'
def write(p,v):p.write_text(json.dumps(v,indent=2))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 primary=json.loads((E/'main-v2/index.json').read_text());completion=json.loads((E/'main-v2-completion.json').read_text());assert completion['passed'] and primary['source_after_passed'] and sha(E/'main-v2/index.json')==completion['index']['sha256']
 out=E/'deep-bind-diagnostic-v3';out.mkdir()
 frozen=json.loads((E/'runtime-binding.json').read_text());plan=json.loads((ROOT/'project-notes/measurements/visitweave-capacity-trial-20261215/plan-v3/runtime-large-plan.json').read_text())
 source={str(p):sha(p) for p in HERE.glob('*.py')};write(out/'sources.json',source)
 for v in frozen['versions'].values():assert all(sha(Path(r['path']))==r['sha256'] for r in v['files'])
 remote=Remote(E/'owner');child=None;index=dict(passed=False,cells=[],start_wall=time.time(),protocol='One Watershed Base workflow (three fixed ops), original bind_graph return/exception preserved. Diagnostic only, not performance.')
 try:
  status=remote.rpc('status');assert status['pg_status']==3 and not status['pidfile_exists'];remote.rpc('start')
  for app,versions in [('watershed_larger',['before'])]:
   s=specification(app)
   for version in versions:
    cell=out/(app+'-'+version);cell.mkdir();project=cell/'app';project.mkdir();shutil.copyfile(s['source'],project/'server.jac')
    shutil.copyfile(ROOT/'jaseci_external_tools/deep_visit_suite/native_seed.py',project/'native_seed.py')
    names=[n for n in s['node_types']+s['edge_types']+[s['walker']] if n!='GenericEdge']
    nd='{'+','.join(json.dumps(k)+':'+k for k in s['node_types'])+'}';ed='{'+','.join(json.dumps(k)+':'+k for k in s['edge_types'])+'}'
    (project/'bench.jac').write_text('import from jaclang.runtime.archetype { GenericEdge }\nimport from server { '+','.join(names)+' }\nimport from support { run }\nwith entry { run('+nd+','+ed+','+s['walker']+'); }\n')
    env=os.environ|plan['environment']|dict(RW_APP=app,RW_MODE='base',RW_RESULT=str(cell/'result.json'),RW_PROJECT=str(project),RW_CONNECTION=str(E/'main-v2/private-connection.json'),RW_DATABASE='vwrw_'+uuid.uuid4().hex[:20],RW_PILOT='1',TTG_RUNTIME_SOURCE=frozen['versions'][version]['root'],TTG_RUNTIME_CACHE=str(E/('runtime-cache-'+version)),TTG_CACHE_DIR=str(E/('compiler-cache-'+version)))
    command=plan['launch_argv']+['-B',str(HERE/'bootstrap.py')];record=dict(app=app,version=version,command=command,database=env['RW_DATABASE'],started=time.time(),timeout_seconds=120)
    with (cell/'native.log').open('x') as f:
     child=subprocess.Popen(command,env=env,cwd=project,stdout=f,stderr=subprocess.STDOUT);record['pid']=child.pid;write(cell/'started.json',record)
     while child.poll() is None:
      if time.time()-record['started']>120:raise TimeoutError('Diagnostic deadline')
      assert shutil.disk_usage(E).free>4*1024**3
      time.sleep(1)
    record.update(exit_code=child.returncode,elapsed_s=time.time()-record['started']);write(cell/'stopped.json',record)
    assert child.returncode==0
    result=json.loads((cell/'result.json').read_text());probe=json.loads((cell/'bind.json').read_text());assert result['passed'] and probe['capture_complete'] and len(result['results'])==1
    record['result']=str(cell/'result.json');record['bind']=str(cell/'bind.json');index['cells'].append(record);write(out/'index.json',index);print(json.dumps(dict(completed=len(index['cells']),app=app,version=version)),flush=True)
  index['passed']=True
 finally:
  if child is not None and child.poll() is None:
   child.terminate()
   try:child.wait(timeout=10)
   except subprocess.TimeoutExpired:child.kill();child.wait(timeout=10)
  index['stop']=remote.rpc('stop');index['status']=remote.rpc('status');index['end_wall']=time.time()
  index['source_after_passed']=all(sha(Path(p))==v for p,v in source.items()) and all(sha(Path(r['path']))==r['sha256'] for v in frozen['versions'].values() for r in v['files'])
  write(out/'index.json',index)
if __name__=='__main__':main()
