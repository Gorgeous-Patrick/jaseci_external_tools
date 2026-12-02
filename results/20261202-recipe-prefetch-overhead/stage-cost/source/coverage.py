"""Three fixed RecipePantry canonical coverage diagnostics; accepted batch primitives reused."""
import argparse,importlib.util,json,os,shutil,subprocess,sys,time,uuid
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1]
E=ROOT/'project-notes/measurements/ttg-recipe-stage-cost-20261202'
BATCH=OWN.parent/'ttg-background-batching-performance-20261117'
def module(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
RECIPE=OWN
base=module('_accepted_recipe_timing_controller',RECIPE/'run.py')
def read(p):return json.loads(Path(p).read_text())
def write(p,v):Path(p).write_text(json.dumps(v,indent=2)+'\n')
checked=base.checked;reference=base.reference;require=base.require
class PG(base.PG):
 def __init__(self,path,runtime,output,guard):
  self.directory=Path(path).resolve();self.runtime=Path(runtime).resolve()
  require(self.directory.is_relative_to(OWN) and not self.directory.exists(),'New owned hit-rate cluster required')
  self.run_directory=Path(output).resolve();self.source_guard=guard;self.port=base.free_port();self.owner=str(uuid.uuid4())
  self.started=False;self.databases=set();self.services=[];self.admin_process=None;self.statement_logging=False;self.context=None
  self.startup_floor=3*1024**3;self.case_floor=2560*1024**2
 def accept_completed(self,case,cell,name,directory,proof,expected):
  directory=Path(directory);traces=list(directory.glob('recipe-timeliness-*.jsonl'))
  require(bool(traces)==case['timeliness_observer'],'Declared trace/control differs from retained evidence')
  check=None
  if case['timeliness_observer']:
   observer=module('_hit_rate_trace_validator',Path(os.environ['TTG_RECIPE_OBSERVER']))
   result=observer.validate_trace(traces,require_activity=True,require_access_sql=(cell=='off'))
   check=self.run_directory/'diagnostic-checks'/(case['trial_id']+'.json');check.parent.mkdir(exist_ok=True);write(check,result)
   require(result['passed'],'Timeliness integrity failed; preserve case/database')
  stage_paths=list(directory.glob('stage-cost-*.jsonl'))
  require(bool(stage_paths)==(case['probe_mode']!='control'),'Stage/control trace presence mismatch')
  if stage_paths:
   stage=module('_stage_validator',OWN/'stage_probe.py');stage_result=stage.validate(stage_paths)
   write(self.run_directory/(case['trial_id']+'-stage-check.json'),stage_result)
  super().accept_completed(case,cell,name,directory,proof,expected)
  if check:self.context['result']['timeliness_validation']=reference(check)
def run(plan_path,output,cluster):
 plan_path=Path(plan_path).resolve();plan_ref=reference(plan_path);p=read(plan_path)
 require(p['kind']=='recipe-stage-cost-v1' and not p['pending_runtime'],'Final tested source/observer binding required')
 schedule=p['schedules']['coverage'];require(len(schedule)==9 and len({r['trial_id']for r in schedule})==9,'Exact9stagecomparison required')
 require(sorted(r['repeat']for r in schedule)==[0,0,0,1,1,1,2,2,2] and all(r['variant']=='conservative' and r['config_id']=='restored' and r['probe_mode']in ('control','stages','heavy') and r['app']=='recipe_pantry' and r['scale']=='smoke' for r in schedule),'Onlydeclared9 coverage')
 release=read(p['coverage_release']['path']);require(release['authorized'] and release['plan']==plan_ref,'Exactcoverage release required')
 timing=read(checked(release['timing_index']));require(timing['passed'] and timing['status']=='complete' and timing['source_after_passed'] and len(timing['rows'])==12,'Acceptedfresh12 timing prior')
 for name in ('observer','observer_manifest','observer_checks'):checked(p[name])
 guard=base.Sources(p['sources']);output=Path(output).resolve();cluster=Path(cluster).resolve()
 require(output.is_relative_to(E) and not output.exists() and cluster.is_relative_to(OWN) and not cluster.exists(),'New owned output/cluster required')
 output.mkdir();(output/'cases').mkdir()
 module('gil_audit',BATCH/'batch_gil.py');module('ia_metrics',BATCH/'batch_metrics.py')
 trial=module('_accepted_batch_trial',BATCH/'trial.py');storage=module('_hit_owned_storage',OWN/'storage.py');trial.compress_closed_traces=storage.compress_closed_traces
 os.environ.update(JAC_DB_POOL='1',TTG_PYTHON=str(ROOT/'reproduction/ttg-littlex-freethreaded/python.sh'),TTG_RESEARCH_CAPTURE='timing',TTG_BATCH_SERVE=str(OWN/'serve_coverage.py'),TTG_RECIPE_OBSERVER=p['observer']['path'])
 index=dict(kind=p['kind'],stage='diagnostic',passed=False,status='running',creator_pid=os.getpid(),plan=plan_ref,planned=9,rows=[]);write(output/'index.json',index)
 def source_guard():guard();require(reference(plan_path)==plan_ref,'Frozen hit-rate plan changed')
 pg=PG(cluster,Path(read(checked(p['runtimes']['conservative']['clean']))['root']),output,source_guard);expected=read(checked(release['correctness_proof']))
 try:
  with pg:
   index.update(owner=pg.owner,settings=pg.settings_ref)
   for row in schedule:
    source_guard();selected=p['runtimes'][row['variant']];directory=output/'cases'/row['trial_id'];start=time.monotonic()
    clean=checked(selected['clean']);overlay=checked(selected['overlay']);runtime=Path(read(overlay)['root'])
    os.environ.update(TTG_BATCH_RUNTIME_CACHE=p['cache']['runtime'],TTG_BATCH_COMPILER_CACHE=p['cache']['compiler'],TTG_RECIPE_TRACE='1' if row['timeliness_observer'] else '0',TTG_STAGE_MODE=row['probe_mode'])
    pg.context=dict(directory=directory,case=row,cell=row['config_id'],source_manifest=p['sources'],prior_metrics={},selected_runtime=selected)
    write(output/'active-case.json',row)
    with base.storage_watch(output,row,2*1024**3):trial.Trial().run(row,row['config_id'],directory,pg,clean,overlay,expected)
    if expected is None:expected=read(pg.context['result']['proof']['path'])
    index['rows'].append(dict(**row,passed=True,result=pg.context['result'],runtime=selected,gil_proof=reference(directory/'gil-proof.json'),timeliness_traces=[reference(t)for t in directory.glob('recipe-timeliness-*.jsonl')],stage_traces=[reference(t)for t in directory.glob('stage-cost-*.jsonl')],case_wall_s=time.monotonic()-start))
    write(output/'index.json',index);print(json.dumps(dict(accepted=len(index['rows']),total=9,trial=row['trial_id'],traced=row['timeliness_observer'])),flush=True)
  guard.verify_hashes();source_guard();index.update(passed=True,status='complete',source_after_passed=True)
 except BaseException as error:index.update(status='failed',error=type(error).__name__+': '+str(error));raise
 finally:
  write(output/'index.json',index);status=subprocess.run([str(base.BIN/'pg_ctl'),'-D',str(cluster/'data'),'status'],capture_output=True,text=True)
  write(output/'lifecycle.json',dict(services_stopped=all(s.poll()is not None for s in pg.services),services=[dict(pid=s.pid,exit_code=s.poll())for s in pg.services],pg_status=status.returncode,postmaster_pid_exists=(cluster/'data/postmaster.pid').exists(),retained_databases=sorted(pg.databases),free_bytes=shutil.disk_usage(ROOT).free))
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 for name in ('plan','output','cluster'):parser.add_argument('--'+name,type=Path,required=True)
 a=parser.parse_args();run(a.plan,a.output,a.cluster)
