"""Small wall/thread-CPU spans. No profiling, SQL/key serialization, waits or DB calls.

Installed only for diagnostics. Existing native functions and collectors run unchanged.
Overlapping spans are retained, never summed as exclusive CPU/time.
"""
import atexit,contextvars,functools,inspect,json,os,threading,time
from pathlib import Path
JOB=contextvars.ContextVar('stage_job',default=None)
BATCH=contextvars.ContextVar('stage_batch',default=None)

class Probe:
 def __init__(self,sink,directory):
  self.sink=sink;self.path=Path(directory)/f'stage-cost-{os.getpid()}.jsonl'
  self.rows=[];self.lock=threading.Lock();self.origins={};self.counter=0;self.installed=[]
 def emit(self,kind,start,end,cpu0,cpu1,job=None,**fields):
  jid=job or JOB.get();binding=self.origins.get(jid) if jid else self.sink.binding()
  row=dict(kind=kind,start_ns=start,end_ns=end,thread_cpu_ns=cpu1-cpu0,pid=os.getpid(),thread=threading.get_ident(),job_id=jid,binding=binding,**fields)
  with self.lock:self.rows.append(row)
 def span(self,name,fn,metadata=None,always=False):
  @functools.wraps(fn)
  def call(*args,**kw):
   if JOB.get() is None and not always:return fn(*args,**kw)
   a=time.perf_counter_ns();c=time.thread_time_ns();error=None;result=None
   try:result=fn(*args,**kw);return result
   except BaseException as e:error=type(e).__name__;raise
   finally:
    z=time.perf_counter_ns();q=time.thread_time_ns()
    fields=metadata(args,kw,result) if metadata else {}
    self.emit(name,a,z,c,q,error=error,**fields)
  return call
 def patch(self,owner,name,new,functions=()):
  old=getattr(owner,name);setattr(owner,name,new);self.installed.append(name)
  if inspect.ismodule(owner):
   for value in [*vars(owner).values(),*functions]:
    while inspect.isfunction(value):
     if value.__globals__.get(name)is old:value.__globals__[name]=new
     value=getattr(value,'__wrapped__',None)
  return old
 def install(self,skip_submit=False):
  from jaclang.runtime import ttg_access_plan as bg
  from jaclang.data import store,pgwire,pgpool
  from jaclang.server.session import Session
  self.bg,self.wire=bg,pgwire;self.drain_code=bg.BackgroundSQLRun.drain.__code__
  old=bg._background_submit
  @functools.wraps(old)
  def submit(pool,job):
   jid=job['job_id'];self.origins[jid]=self.sink.binding()
   a=time.perf_counter_ns();c=time.thread_time_ns()
   future=old(pool,job);z=time.perf_counter_ns();q=time.thread_time_ns()
   self.emit('pool_submit',a,z,c,q,job=jid,region=list(job['region']))
   def done(f):
    n=time.perf_counter_ns();self.emit('future_done',n,n,0,0,job=jid,cancelled=f.cancelled())
   future.add_done_callback(done);return future
  if not skip_submit:self.patch(bg,'_background_submit',submit)
  else:
   previous=bg.background_job_submitted
   @functools.wraps(previous)
   def submitted(future,event):
    def done(f):
     n=time.perf_counter_ns();self.emit('future_done',n,n,0,0,job=event['job_id'],cancelled=f.cancelled())
    future.add_done_callback(done);return previous(future,event)
   self.patch(bg,'background_job_submitted',submitted)
  for name in ['_background_batch_demands','_background_work']:
   self.patch(bg,name,self.span(name,getattr(bg,name)))
  for name in ['_ensure_ready','_main','_connect','rows_batch','load_full','_finish_read_batch','close']:
   self.patch(store.PgStore,name,self.span('store.'+name,getattr(store.PgStore,name)))
  for name in ['_connect_socket','_startup']:
   self.patch(pgwire.PgWireConnection,name,self.span('wire.'+name,getattr(pgwire.PgWireConnection,name)))
  self.patch(pgpool,'checkout',self.span('pool.checkout',pgpool.checkout,lambda a,k,r:{'reused':r is not None}),functions=[store.PgStore._connect])
  oldrun=pgwire.PgWireConnection.run_batch
  @functools.wraps(oldrun)
  def run_batch(conn,statements):
   if JOB.get() is None:return oldrun(conn,statements)
   a=time.perf_counter_ns();c=time.thread_time_ns();token=BATCH.set(dict(start=a,cpu=c,connection=id(conn)))
   error=None
   try:return oldrun(conn,statements)
   except BaseException as e:error=type(e).__name__;raise
   finally:
    z=time.perf_counter_ns();q=time.thread_time_ns();self.emit('wire.run_batch',a,z,c,q,connection=id(conn),statements=len(statements),error=error);BATCH.reset(token)
  self.patch(pgwire.PgWireConnection,'run_batch',run_batch)
  oldsql=store.PgStore._run
  @functools.wraps(oldsql)
  def sql(obj,sql,params):
   b=self.sink.binding()
   if JOB.get() is not None or not b or b[1]!='foreground':return oldsql(obj,sql,params)
   a=time.perf_counter_ns();c=time.thread_time_ns();error=None
   try:return oldsql(obj,sql,params)
   except BaseException as e:error=type(e).__name__;raise
   finally:
    z=time.perf_counter_ns();q=time.thread_time_ns();self.emit('foreground.sql',a,z,c,q,category='snapshot'if'pg_export_snapshot'in sql else 'path'if'SELECT n1.id'in sql else 'payload'if'SELECT a.id, a.kind'in sql else 'other',target=params.get('h1n0t'),error=error)
  self.patch(store.PgStore,'_run',sql)
  oldput=Session.query_cache_put
  @functools.wraps(oldput)
  def put(mem,*args,**kw):
   frame=inspect.currentframe().f_back;record=None
   for _ in range(5):
    if frame is None:break
    if frame.f_code is self.drain_code:record=frame.f_locals.get('record');break
    frame=frame.f_back
   if not record:return oldput(mem,*args,**kw)
   a=time.perf_counter_ns();c=time.thread_time_ns();result=oldput(mem,*args,**kw)
   self.emit('publication.put',a,time.perf_counter_ns(),c,time.thread_time_ns(),job=record['job_id']);return result
  self.patch(Session,'query_cache_put',put)
  oldflush=self.sink.flush
  def flush():
   result=oldflush();self.flush();return result
  self.sink.flush=flush;atexit.register(self.flush)
 def finish_install(self):
  # Called AFTER optional heavy observer, so time its complete worker/callback.
  bg=self.bg;old=bg._background_work
  @functools.wraps(old)
  def worker(job):
   token=JOB.set(job['job_id']);a=time.perf_counter_ns();c=time.thread_time_ns();error=None
   try:return old(job)
   except BaseException as e:error=type(e).__name__;raise
   finally:
    z=time.perf_counter_ns();q=time.thread_time_ns();self.emit('worker.outer',a,z,c,q,error=error);JOB.reset(token)
  self.patch(bg,'_background_work',worker)
  eventold=bg.background_job_event
  @functools.wraps(eventold)
  def event(e):
   if e['phase']=='submitting':self.origins[e['job_id']]=self.sink.binding()
   a=time.perf_counter_ns();c=time.thread_time_ns()
   try:return eventold(e)
   finally:self.emit('observer.job_event',a,time.perf_counter_ns(),c,time.thread_time_ns(),job=e.get('job_id'),phase=e['phase'])
  self.patch(bg,'background_job_event',event)
  prior=self.wire.pgwire_batch_event
  @functools.wraps(prior)
  def batch(e):
   active=BATCH.get();a=time.perf_counter_ns();c=time.thread_time_ns()
   if active and e['phase']=='send':self.emit('wire.prepare',active['start'],e['ns'],active['cpu'],c,batch_id=e['batch_id'],connection=e['connection_id'],statements=len(e['statements']))
   try:return prior(e)
   finally:
    z=time.perf_counter_ns();q=time.thread_time_ns()
    if active:
     self.emit('observer.batch_event',a,z,c,q,phase=e['phase'],batch_id=e['batch_id'])
     if e['phase']=='ready':self.emit('wire.exchange',e['send_ns'],e['ready_ns'],0,0,batch_id=e['batch_id'],connection=e['connection_id'],statement_count=len(e['statements']),statuses=[s['status']for s in e['statements']],rows=[s['row_count']for s in e['statements']])
  self.patch(self.wire,'pgwire_batch_event',batch,functions=[self.wire.PgWireConnection.run_batch])
  raw=self.wire.PgWireConnection.run_batch
  while hasattr(raw,'__wrapped__'):raw=raw.__wrapped__
  assert raw.__globals__['pgwire_batch_event']is batch
  n=time.perf_counter_ns();self.emit('installed',n,n,0,0,seams=self.installed,gil_enabled=__import__('sys')._is_gil_enabled(),profiling_added=False)
 def flush(self):
  with self.lock:rows=self.rows;self.rows=[]
  if rows:
   self.path.parent.mkdir(parents=True,exist_ok=True)
   with self.path.open('a')as f:
    for row in rows:f.write(json.dumps(row,separators=(',',':'))+'\n')

def validate(paths):
 rows=[json.loads(l)for p in paths for l in Path(p).open()];kinds={r['kind']for r in rows}
 assert {'installed','worker.outer','_background_batch_demands','wire.prepare','wire.exchange','store._connect','observer.batch_event'}<=kinds
 assert all(r['end_ns']>=r['start_ns']and r['thread_cpu_ns']>=0 for r in rows)
 assert all(not r['gil_enabled']for r in rows if r['kind']=='installed')
 return dict(passed=True,records=len(rows),kinds=sorted(kinds))
