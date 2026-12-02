"""Fixed before/fixed RecipePantry14 timing controller; variants remain distinct from capture alias."""
import argparse,importlib.util,json,os,shutil,subprocess,sys,time,uuid
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1]
E=ROOT/'project-notes/measurements/ttg-recipe-no-setup-off-20261202'
BATCH=OWN.parent/'ttg-background-batching-performance-20261117'
OLD=OWN.parent/'ttg-background-pushdown-portfolio-performance-20261115'
V2=OWN.parent/'ttg-background-pushdown-portfolio-performance-v2-20261115'
sys.path.insert(0,str(V2))
from runner_v2 import load_runner
base,semantic=load_runner()
from ia_postgres import OwnedPostgres as ParentPG
from ia_runner import Sources,storage_watch
from ia_interop import read_json,reference,require,load_jsonl
from owned_postgres import BIN,free_port
sys.path.insert(0,str(OWN));sys.path.insert(1,str(BATCH))
def module(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
def checked(r):
 p=Path(r['path']);require(reference(p)==r,'Changed bound input '+str(p));return p
def write(p,v):Path(p).write_text(json.dumps(v,indent=2)+'\n')

class PG(ParentPG):
 def __init__(self,path,runtime,output,guard):
  self.directory=Path(path).resolve();self.runtime=Path(runtime).resolve()
  require(self.directory.is_relative_to(OWN) and not self.directory.exists(),'New owned batching cluster required')
  self.run_directory=Path(output).resolve();self.source_guard=guard;self.port=free_port();self.owner=str(uuid.uuid4())
  self.started=False;self.databases=set();self.services=[];self.admin_process=None;self.statement_logging=False;self.context=None
  self.startup_floor=3*1024**3;self.case_floor=2560*1024**2
 def accept_completed(self,case,cell,name,directory,proof,expected):
  directory=Path(directory);requests=read_json(directory/'requests.json')
  require(len([r for r in requests if r['phase']=='workflow'])==19,'Full original RecipePantry19HTTP workflow required')
  require(proof['runtime']==self.context['selected_runtime']['clean'] and proof['overlay']==self.context['selected_runtime']['overlay'],'Variant/effective runtime differs')
  return super().accept_completed(case,cell,name,directory,proof,expected)

def run(plan_path,stage,output,cluster):
 plan_path=Path(plan_path).resolve();plan_ref=reference(plan_path);p=read_json(plan_path)
 require(p['kind']=='recipe-no-setup-off-timing-v1' and not p['pending_runtime'],'Final tested runtime/accounting binding required')
 require(stage in ('correctness','primary') and len(p['schedules'][stage])==(3 if stage=='correctness' else 18),'Exact RecipePantry21 timing scope required')
 require(all(r['app']=='recipe_pantry' and r['scale']=='smoke' and r['variant']in('off','before','fixed')for r in p['schedules'][stage]),'Unexpected app/variant')
 expected=None
 if stage=='primary':
  release=read_json(p['formal_release']['path']);require(release['authorized'] and release['plan']==plan_ref,'Main exact primary release required')
  correctness=read_json(checked(release['correctness_index']))
  require(correctness['passed'] and correctness['status']=='complete' and correctness['source_after_passed'] and len(correctness['rows'])==3,'Fresh three-policy correctness required')
  require(correctness['plan']==plan_ref and {r['variant']for r in correctness['rows']}=={'off','before','fixed'},'Correctness variants/plan differ')
  expected=read_json(checked(next(r for r in correctness['rows']if r['variant']=='off')['result']['proof']))
 output=Path(output).resolve();cluster=Path(cluster).resolve()
 require(output.is_relative_to(E) and not output.exists() and cluster.is_relative_to(OWN) and not cluster.exists(),'New owned output/cluster required')
 guard=Sources(p['sources']);output.mkdir(parents=True);(output/'cases').mkdir()
 module('gil_audit',BATCH/'batch_gil.py');module('ia_metrics',BATCH/'batch_metrics.py')
 trial=module('_nov17_accepted_trial',BATCH/'trial.py');storage=module('_nov17_owned_storage',OWN/'storage.py')
 trial.compress_closed_traces=storage.compress_closed_traces
 os.environ.update(JAC_DB_POOL='1',TTG_PYTHON=str(ROOT/'reproduction/ttg-littlex-freethreaded/python.sh'),TTG_RESEARCH_CAPTURE='timing',TTG_BATCH_SERVE=str(BATCH/'serve.py'))
 index=dict(passed=False,status='running',stage=stage,creator_pid=os.getpid(),plan=plan_ref,planned=len(p['schedules'][stage]),rows=[])
 write(output/'index.json',index)
 def source_guard():guard();require(reference(plan_path)==plan_ref,'Frozen batching plan changed')
 pg=PG(cluster,Path(read_json(checked(p['runtimes']['before']['clean']))['root']),output,source_guard)
 try:
  with pg:
   index.update(owner=pg.owner,settings=pg.settings_ref)
   for row in p['schedules'][stage]:
    source_guard();selected=p['runtimes'][row['variant']];directory=output/'cases'/row['trial_id'];start=time.monotonic()
    clean=checked(selected['clean']);overlay=checked(selected['overlay']);root=Path(read_json(overlay)['root'])
    os.environ.update(TTG_BATCH_RUNTIME_CACHE=p['cache']['runtime'],
                      TTG_BATCH_COMPILER_CACHE=p['cache']['compiler'])
    pg.context=dict(directory=directory,case=row,cell=row['config_id'],source_manifest=p['sources'],prior_metrics={},selected_runtime=selected)
    write(output/'active-case.json',row)
    with storage_watch(output,row,2*1024**3):trial.Trial().run(row,row['config_id'],directory,pg,clean,overlay,expected)
    if expected is None:expected=read_json(pg.context['result']['proof']['path'])
    index['rows'].append(dict(**row,passed=True,result=pg.context['result'],runtime=selected,gil_proof=reference(directory/'gil-proof.json'),case_wall_s=time.monotonic()-start))
    write(output/'index.json',index);print(json.dumps(dict(accepted=len(index['rows']),total=index['planned'],trial=row['trial_id'],variant=row['variant'])),flush=True)
  guard.verify_hashes();source_guard();index.update(passed=True,status='complete',source_after_passed=True)
 except BaseException as error:index.update(status='failed',error=type(error).__name__+': '+str(error));raise
 finally:
  write(output/'index.json',index)
  status=subprocess.run([str(BIN/'pg_ctl'),'-D',str(cluster/'data'),'status'],capture_output=True,text=True)
  write(output/'lifecycle.json',dict(services_stopped=all(s.poll()is not None for s in pg.services),services=[dict(pid=s.pid,exit_code=s.poll())for s in pg.services],
   pg_status=status.returncode,postmaster_pid_exists=(cluster/'data/postmaster.pid').exists(),retained_databases=sorted(pg.databases),free_bytes=shutil.disk_usage(ROOT).free))
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 for name in ('plan','output','cluster'):parser.add_argument('--'+name,type=Path,required=True)
 parser.add_argument('--stage',choices=('correctness','primary'),required=True);a=parser.parse_args();run(a.plan,a.stage,a.output,a.cluster)
