"""Run unmodified official analysis/transformation; every stage is recorded."""
import argparse,datetime,difflib,hashlib,json,os,pathlib,shutil,subprocess,time
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);a=p.parse_args()
src=pathlib.Path(a.source).resolve();out=pathlib.Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False)
root=pathlib.Path(os.environ.get('REFORMULATOR_TOOL_ROOT','/run/user/1007/visitweave-reformulator-20261211'));cli=root/'codeql/codeql';search=str(root/'codeql-repo/javascript/ql/src')+':'+str(root/'codeql-repo/misc/legacy-support/javascript')
shutil.copytree(src,out/'before');shutil.copytree(src,out/'generated');gen=out/'generated';stages=[]
def save():
 (out/'stages.json').write_text(json.dumps(stages,indent=2)+'\n')
def run(name,args,cwd=None):
 start=time.monotonic();row={'stage':name,'argv':list(map(str,args)),'cwd':str(cwd or out),'start_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'timeout_seconds':900};stages.append(row);save()
 with (out/(name+'.log')).open('xb') as log:
  proc=subprocess.Popen(row['argv'],cwd=cwd or out,stdout=log,stderr=subprocess.STDOUT,env=dict(os.environ,JAVA_OPTS='-Xmx2G'))
  row['pid']=proc.pid;save()
  try:rc=proc.wait(timeout=900)
  except subprocess.TimeoutExpired:
   proc.terminate()
   try:proc.wait(timeout=15)
   except subprocess.TimeoutExpired:proc.kill();proc.wait()
   row['timeout']=True;rc=proc.returncode
 row['exit']=rc;row['elapsed_seconds']=time.monotonic()-start;row['end_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();save()
 if rc:raise SystemExit(rc)
run('database-create',[cli,'database','create','--language=javascript','--source-root',gen,out/'database'])
run('query-run',[cli,'query','run','--database',out/'database','--search-path='+search,'-J-Xmx8G','--ram=8192','--threads=2','--output='+str(out/'flows.bqrs'),root/'reformulator-analysis/find-sequelize-flows.ql'])
with (out/'flows.csv').open('xb') as f:
 subprocess.run([str(cli),'bqrs','decode','--format=csv',str(out/'flows.bqrs')],stdout=f,check=True)
run('transform',['node',root/'orm-refactoring/dist/transform.js','--mode=CodeQL','--pathTo='+str(gen),'--flows='+str(out/'flows.csv'),'--models='+str(gen/'models'),'--sequelizeFile='+str(gen/'sequelize.js')],cwd=root/'orm-refactoring')
changes=[]
for f in sorted((out/'before').rglob('*')):
 if not f.is_file():continue
 rel=f.relative_to(out/'before');g=gen/rel
 changes.extend(difflib.unified_diff(f.read_text().splitlines(True),g.read_text().splitlines(True),fromfile='before/'+str(rel),tofile='generated/'+str(rel)))
(out/'generated.diff').write_text(''.join(changes))
refs=[]
for folder in ['before','generated']:
 for f in sorted((out/folder).rglob('*')):
  if f.is_file():refs.append({'path':str(f.relative_to(out)),'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'bytes':f.stat().st_size})
(out/'manifest.json').write_text(json.dumps({'passed':True,'stages':stages,'source':str(src),'files':refs,'changed':bool(changes),'analysis_and_transform_original':True},indent=2)+'\n')
print(json.dumps({'output':str(out),'changed':bool(changes),'stages':stages}),flush=True)
