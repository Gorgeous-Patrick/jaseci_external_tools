"""Two consecutive sweeps; each app uses a private stopped PostgreSQL copy."""
import os, sys, subprocess, json, time, datetime, signal, shutil, hashlib
from menus import *
os.umask(0o077)
assert __debug__ and os.environ['JAC_QUERY_CACHE']=='1' and os.environ['JAC_QUERY_CACHE_BY_ORIGIN']=='0'
D.mkdir()
def emit(**kw):
 r=dict(at=datetime.datetime.now(datetime.timezone.utc).isoformat(),**kw)
 with (D/'progress.jsonl').open('a')as f:print(json.dumps(r),file=f,flush=True)
 if kw['event']!='start':print(r,flush=True)
def source():
 x=read(H/'input-hashes.json')
 for k,v in x.items():assert sha(Path(k))==v,k
 return {str(p.resolve()):sha(p)for p in sorted(list(Path.cwd().glob('*.js'))+[Path(n+'.py')for n in ['menus','driver','run','lifecycle','remote_log','bg_prepared','probe_abl','serve_single']]+[D/'schedule.json']+[Path(k)for k in x]+[get_source(a)[-1]/n for a in apps for n in ['server.jac','native_suite.py','dataset/fixture.json','expected.json']])}
def db(action):subprocess.run([sys.executable,'-B','lifecycle.py',action,app],check=True,timeout=160)
modes=['seq','ref','off','base','adaptive','one']
schedule=[]
for arm in ('unnamed','named'):
 for j,app in enumerate(apps):
  for rep in range(3):
   i=(j+2*rep)%6
   for mode in modes[i:]+modes[:i]:
    run=f'r{rep}-{arm}';kind='js' if mode in ('seq','ref') else 'local'
    schedule.append(dict(run=run,app=app,mode=mode,kind=kind,arm=arm,rep=rep,tag=f'{run}-{app}-{mode}-{kind}'))
(D/'schedule.json').write_text(json.dumps(schedule,indent=2))
before=source()
(D/'manifest.json').write_text(json.dumps(dict(source=before,N=6,eval=[3,4,5],host='clarity3 direct clarity1 PostgreSQL 18.6 port 55436',pid=os.getpid()),indent=2))
index=0
for arm in ('unnamed','named'):
 for app in apps:
  prior=get_source(app)[-1]
  exp_snapshot=read(D.parent/'trials'/('p1-'+app+'-off-local.done'))['snapshot']
  db('start')
  try:
   pid=(H/(app+'.pid')).read_text()
   for rec in schedule:
    if (rec['app'],rec['arm'])!=(app,arm):continue
    index+=1
    assert shutil.disk_usage(D).free>1200*1024*1024
    tag=rec['tag'];start=time.monotonic()
    args=[sys.executable,'-B','driver.py',app,rec['mode'],rec['kind'],rec['run']]
    with (D/'console.log').open('a')as log:
     p=subprocess.Popen(args,env=dict(os.environ,DBDIR=apps[app][1],OWNPID=pid,N='6',TREAT=arm),stdout=log,stderr=log,start_new_session=True)
     emit(event='start',index=index,tag=tag,pid=p.pid,args=args)
     try:code=p.wait(timeout=240)
     except subprocess.TimeoutExpired:
      os.killpg(p.pid,signal.SIGTERM);p.wait(timeout=15)
      emit(event='deadline',index=index,tag=tag);raise
    if code!=0:emit(event='error',tag=tag,exit=code);raise RuntimeError(tag)
    file=D/(tag+'.done')
    v=read(file)
    assert v['ok'] and v['snapshot']==exp_snapshot and len(v['rows'])==30
    assert [(x['w'],x['op']) for x in v['rows']]==[(w,o['op_id']) for w in range(6) for o in get_source(app)[4]]
    emit(event='accepted',index=index,tag=tag,exit=code,elapsed=round(time.monotonic()-start,2),sha=sha(file))
   db('idle')
  finally:db('stop')
  assert before==source()
 assert index==(36 if arm=='unnamed' else 72)
assert before==source()
emit(event='complete',total=index)
