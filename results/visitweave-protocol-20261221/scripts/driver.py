import os,sys,json,subprocess,time,secrets,urllib.request,urllib.error,socket,importlib,psycopg
from pathlib import Path
W=Path(os.environ['W'])
app,mode,exclusion,run=sys.argv[1:]
assert exclusion in ('local','array','js')
variant='both'
os.environ['EXCLUSION']=exclusion
import re,hashlib,select,shutil
from urllib.parse import quote
from menus import get_source,credentials
D=Path(os.environ['D'])
js=mode in ('seq','ref')
m,k,a,ctx,ops,expected,d=get_source(app)
database,user,pwd=credentials(m)
url='postgresql://'+quote(user,safe='')+':'+quote(pwd,safe='')+'@141.212.48.139:55436/'+database
os.environ.update(PGUSER=user,PGPASSWORD=pwd,PGDATABASE=database,CTX=str(m/'private/context.json'),DATABASE_URL=url,NODE_PATH=str(W/'node_modules'))
auth_cfg=json.loads((m/'private/auth.json').read_text())
def snapshot():
 with psycopg.connect() as con:
  assert con.execute('show data_directory').fetchone()[0].endswith('/vw-menus-ps-1221a/'+os.environ['DBDIR'])
  ids=[ctx['root'],*ctx['mapping'].values()]
  rows=con.execute('select to_jsonb(a)::text from anchors a where id=any(%s::uuid[]) order by id',(ids,)).fetchall()
  assert len(rows)==782,len(rows)
  return hashlib.sha256(repr(rows).encode()).hexdigest()
def canon(v):
 return json.dumps(v,sort_keys=True,separators=(',',':'))
def plans():
 with psycopg.connect(dbname=database,autocommit=True) as c:
  rows=c.execute("""SELECT queryid,query,plans,calls,total_plan_time,total_exec_time,rows,shared_blks_hit,shared_blks_read,temp_blks_written
   FROM pg_stat_statements where dbid=(select oid from pg_database where datname=current_database()) and toplevel
   and (query like 'WITH vw_paths AS MATERIALIZED (SELECT n1.id%' or query like 'SELECT n1.id, e1.id FROM %' or query like 'WITH vw_paths AS MATERIALIZED (SELECT r.%' or query like 'SELECT %FROM "vw_%')""").fetchall()
  return {str(z[0]):list(z[1:]) for z in rows}
def diffstat(prev):
 return {k:[v[0]]+[x-y for x,y in zip(v[1:],prev.get(k,[None]+[0]*8)[1:])] for k,v in plans().items() if k not in prev or v[2]!=prev[k][2]}
initial=snapshot()

assert mode in ('seq','ref','off','base','adaptive','one')
if not js:
 import tomllib
 cfg=m/'private'/({'one':'adaptive-one'}.get(mode,mode)+'.toml')
 settings=tomllib.loads(cfg.read_text())['run']
 assert settings['prefetch_limit']==16384 and settings['prefetch_workers']==1
 assert settings['ttg_block_wait']==(mode!='off') and settings['ttg_sqlregion_prediction']==(mode in ('adaptive','one'))
 assert settings['ttg_sqlregion_estimator']==('constant_one' if mode=='one' else 'learned')
 shutil.copyfile(cfg,d/'jac.toml')
with socket.socket() as s:
 s.bind(('127.0.0.1',0));port=s.getsockname()[1]
tag=f'{run}-{app}-{mode}-{exclusion}'
path=D/(tag+'.jsonl')
env=dict(os.environ,JAC_DB_URL=url,DATABASE_URL=url,POSTGRES_URL=url,JAC_DB_POOL='1',HTTP_PORT=str(port),TTG_DATASET=str(d/'dataset'),MEASURE=str(path),VW_DIAG=variant)
class Client:
 token=None
 def post(self,route,body):
  h={'content-type':'application/json'}
  if self.token:h['Authorization']='Bearer '+self.token
  req=urllib.request.Request(f'http://127.0.0.1:{port}'+route,json.dumps(body).encode(),headers=h)
  try:out=json.load(urllib.request.urlopen(req,timeout=120))
  except urllib.error.HTTPError as e:raise RuntimeError(route,e.code,e.read()[:400])
  assert 'error' not in out or not out['error'],str(out)[:300]
  return out
 def walker(self,name,body,phase=None,target=None):return self.post('/walker/'+name+('/'+str(target) if target else ''),body)
 def one_report(self,envelope):
  v=envelope.get('data',envelope)
  assert not v.get('diagnostics') and len(v['reports'])==1,str(v)[:300]
  return v['reports'][0]
c=Client()
log=open(D/(tag+'.log'),'x')
if js:
 src=str(a/('generated' if mode=='ref' else 'before'))
 p=subprocess.Popen(['node',str(Path(__file__).with_name('jstime.js')),app,src],stdin=-1,stdout=-1,stderr=log,text=True)
else:
 p=subprocess.Popen([sys.executable,str(Path(__file__).with_name('serve_single.py'))],cwd=d,env=env,stdout=log,stderr=log)
print("APP",tag,p.pid,flush=True)
pglog=D/'pgtime'
def readline():
 assert select.select([p.stdout],[],[],90)[0]
 return p.stdout.readline().strip()
def js_call(op):
 print(canon(op),file=p.stdin,flush=True)
 t=readline()
 assert t[:1]=='{',t[:100]
 return json.loads(t)
def clean(r):
 if isinstance(r,list):return [clean(i) for i in r]
 if isinstance(r,dict):return {k:clean(v) for k,v in r.items() if not k.startswith('_jac_')}
 return r
def ready():
 if js:
  assert readline()=='ready'
  return
 deadline=time.time()+220
 while True:
  assert p.poll() is None and time.time()<deadline,tag
  try:
   with socket.create_connection(('127.0.0.1',port),.25):break
  except OSError:time.sleep(.2)
 identity=dict(type='username',value=auth_cfg['username'])
 cred=dict(type='password',password=auth_cfg['password'])
 auth=c.post('/user/login',dict(identity=identity,credential=cred));c.token=auth.get('data',auth)['token']
try:
 ready()
 rows=[]
 class One:
  def one_report(self,r):return r
 time.sleep(.05)
 for w in range(int(os.environ.get('N','1'))):
  for op in ops:
   target=ctx['mapping'][op['target_key']] if op.get('target_key') else None
   prevstats=plans()
   import remote_log
   remote_start=remote_log.mark()
   if js:
    r=js_call(op);events=r['ev'];res=r['out']
   else:
    pos=path.stat().st_size
    response=c.walker(op['walker'],op.get('body',op.get('payload',{})),target=target)
    res=c.one_report(response)
   assert canon(res)==canon(expected[op['op_id']]),(op['op_id'],str(res)[:160])
   time.sleep(.06)
   if not js:
    with open(path) as f:f.seek(pos);all_events=[json.loads(l) for l in f]
    events=[e for e in all_events if e['kind']=='exchange']
    assert all(e.get('received_bytes',0)>5 for e in events)
   if not js:
    phases=[a['phase'] for a in all_events if a['kind']=='worker']
    assert phases.count('submitted')==phases.count('finished')==phases.count('completed'),phases
    if os.environ['TREAT'] in ('named','unnamed'):
     for e in events:
      if e['statement_count']>1 and any(q.startswith('WITH vw_paths AS MATERIALIZED') for q in e['sqls']):
       assert e.get('bg_state') in (('parse','reuse') if os.environ['TREAT']=='named' else ('unnamed',)) and e['sqls'][-2:]==['ROLLBACK','RESET ALL'],e['sqls'][-2:]
   st,en,segment=remote_log.read(remote_start,pglog)
   durations=re.findall(rb'@@(\d+):LOG:\s+duration:\s+([\d.]+) ms\s+(parse |bind |execute |statement:)',segment)
   pids=set(e['backend_pid'] for e in events)
   assert events and None not in pids
   assert all(e.get('status','returned')=='returned' and int(e['send_ns'])<int(e['ready_ns']) for e in events)
   assert all(int(pid) in pids for pid,ms,what in durations)
   pg={k:sum(float(ms) for pid,ms,t in durations if t.decode().strip()==k) for k in ['parse','bind','execute','statement:']}
   num=sum(t in (b'execute ',b'statement:') for pid,ms,t in durations)
   sql=sum(e['statement_count'] for e in events)
   assert num==sql,(num,sql,st,en)
   rows.append(dict(stats=diffstat(prevstats),aux=[] if js else [e for e in all_events if e["kind"]!="exchange"],w=w,op=op['op_id'],pg=pg,sql=sql,ex=len(events),offsets=[st,en],events=events))
 assert snapshot()==initial
 if js:
  p.stdin.close();assert p.wait(timeout=10)==0
 (D/(tag+'.done')).write_text(canon(dict(app=app,mode=mode,run=run,pid=p.pid,exclusion=exclusion,snapshot=initial,ok=True,rows=rows)))
 print(tag,'PASS',initial[:8],[(r['ex'],r['sql']) for r in rows[:len(ops)]],flush=True)
finally:
 if p.poll() is None:
  p.terminate()
  try:p.wait(timeout=8)
  except subprocess.TimeoutExpired:p.kill();p.wait()

