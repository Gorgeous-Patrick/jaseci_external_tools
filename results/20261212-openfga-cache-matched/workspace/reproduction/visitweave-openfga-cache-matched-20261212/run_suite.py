"""Sequential selected-cell orchestration, retained failure receipts and final counts."""
import argparse,json,subprocess,sys,time,traceback,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
INPUTS=HERE
p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--plan',required=True);p.add_argument('--app',action='append');a=p.parse_args()
out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=True)
apps=a.app or [p.stem for p in sorted((INPUTS/'selections').glob('*.json'))]
freeze=json.loads((out.parent/'source-manifest.json').read_text())
def verify_sources():
 assert all(hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256'] for r in freeze['files']),'Frozen source mismatch'
verify_sources()
index=dict(started=time.time(),planned_apps=apps,rows=[],passed=False)
indexfile=out/'suite-index.json';assert not indexfile.exists()
def save():indexfile.write_text(json.dumps(index,indent=2)+'\n')
try:
 for app in apps:
  selected=json.loads((INPUTS/'selections'/(app+'.json')).read_text());task=out/app
  for stage in ('prepare','pilot','main'):
   verify_sources()
   argv=[sys.executable,'-B',str(HERE/'experiment.py'),stage,'--task',str(task)]
   argv+=['--case',selected['case_id'],'--runtime-plan',a.plan] if stage=='prepare' else ['--generated',selected['generated_directory']]
   record=dict(app=app,stage=stage,argv=argv,started=time.time(),status='running')
   index['rows'].append(record);save()
   logfile=out/(app+'-'+stage+'.log')
   with logfile.open('x') as log:
    proc=subprocess.Popen(argv,stdout=log,stderr=subprocess.STDOUT);record.update(pid=proc.pid,log=str(logfile));save()
    # Inner supervisor enforces pilot-derived per-cell deadlines and cleans owned children.
    code=proc.wait()
   record.update(exit_code=code,finished=time.time(),status='passed' if code==0 else 'failed');save()
   print(json.dumps(dict(app=app,stage=stage,exit_code=code)),flush=True)
   if code:raise RuntimeError('Preserved failed stage '+app+'/'+stage)
 index['passed']=True
except BaseException as error:
 index['error']=str(error);index['traceback']=traceback.format_exc();raise
finally:
 index['finished']=time.time()
 try:verify_sources();index['source_after_passed']=True
 except Exception:index['source_after_passed']=False;index['passed']=False
 save()
