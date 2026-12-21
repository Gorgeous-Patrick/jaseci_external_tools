import os,sys,time,json,threading,hashlib
from jaclang.scale.server.native_server import NativeJServer
from jaclang.cli.cli_boot import start_cli
from jaclang.data.pgwire import PgWireConnection as P
import jaclang.runtime.ttg_access_plan as ap
assert not sys._is_gil_enabled()
log=open(os.environ['MEASURE'],'x',buffering=1)
lock=threading.Lock()
def write(row):
 with lock:log.write(json.dumps(row,separators=(',',':'),default=str)+'\n');log.flush()
import types,struct,traceback
pidmap={}
def event(kind,**row):
 row['sqls']=[s[:90] for s in row['sqls']]
 write(dict(kind='exchange',thread=threading.get_ident(),**row))
sys.modules['continuation_probe']=types.SimpleNamespace(event=event,CONNECTIONS=pidmap)
reader=P._read_message
def read(self):
 k,b=reader(self)
 item=protocol_observer.ACTIVE.get()
 if item is not None and item['send_ns'] is not None:
  item['received_bytes']=item.get('received_bytes',0)+5+len(b)
 if k=='K':pidmap[id(self)]=(struct.unpack('!I',b[:4])[0],)
 return k,b
P._read_message=read
sys.path.append(os.environ['W']+'/rwsrc/reproduction/visitweave-scale-db-20261215')
import protocol_observer
protocol_observer.install()
import bg_prepared
send=protocol_observer.SocketProbe.sendall
def submit(self,data,*args,**kwargs):
 item=protocol_observer.ACTIVE.get()
 if item is None:return send(self,data,*args,**kwargs)
 data=bg_prepared.prepare(self,data,item)
 q=item['sqls'][0]
 if 'DISCARD ALL' in item['sqls']:self.prepared={}
 if len(item['sqls'])==1 and (q.startswith('WITH vw_paths AS MATERIALIZED (SELECT n1.id') or q.startswith('SELECT n1.id, e1.id FROM unnest(')):
  assert data[:1]==b'P' and data[5]==0
  b=1+int.from_bytes(data[1:5],'big')
  assert data[b:b+1]==b'B' and data[b+5:b+7]==b'\0\0'
  p=data[5:b]
  import re
  arglen=int.from_bytes(data[b+11:b+15],'big')
  arg1=data[b+15:b+15+arglen]
  src=b'unnest(CAST($1 AS uuid[])) WITH ORDINALITY AS f0(id, ord)'
  if p.count(src)==1 and re.fullmatch(rb'\{"[a-fA-F0-9-]{36}"\}',arg1):
   p=p.replace(src,b'(SELECT (CAST($1 AS uuid[]))[1] AS id, 1::bigint AS ord) AS f0')
   item['singleton']=True

  if os.getenv('TRACEINPUT'):
   with open(os.environ['MEASURE']+'.wire','a') as wf:wf.write(data.hex()+'\n')
  if os.environ['TREAT']=='unnamed':
   data=b'P'+struct.pack('!I',4+len(p))+p+data[b:]
  else:
   if 'prepared' not in vars(self):self.prepared={}
   names=self.prepared
   first=p not in names
   name=names.setdefault(p,b'vw'+str(len(names)).encode())
   prefix=(b'P'+struct.pack('!I',4+len(p)+len(name))+name+p) if first else b''
   data=prefix+b'B'+struct.pack('!I',int.from_bytes(data[b+1:b+5],'big')+len(name))+b'\0'+name+data[b+6:]
   item['first']=first
   item['plan']=name.decode()
 if data[:1]==b'B':
  assert item['send_ns'] is None
  item['send_ns']=time.perf_counter_ns()
  item['sent_bytes']=len(data)
 return send(self,data,*args,**kwargs)
protocol_observer.SocketProbe.sendall=submit

orig=ap.background_job_event
def bg(ev):
 write(dict(kind='worker',phase=ev.get('phase'),payloads=ev.get('payloads'),estimator=ev.get('sqlregion_estimator')))
 return orig(ev)
ap.background_job_event=bg
if os.environ['VW_DIAG']!='old':
 import probe_abl as proto
 proto.install(write)
if os.environ.get('TRACELOAD'):
 from jaclang.data.store import PgStore
 load=PgStore.load_full
 def inspect_load(self,ids,*a,**k):
  out=load(self,ids,*a,**k)
  write(dict(kind='load',ids=[str(i) for i in ids],types=[str(getattr(obj,'arch_type',None)) for obj in out.values()],stack=[f'{r.name}:{r.lineno}' for r in traceback.extract_stack(limit=18)]))
  return out
 PgStore.load_full=inspect_load
run=NativeJServer.run_server
def loop(self,*args,**kwargs):
 kwargs['host']='127.0.0.1'
 return run(self,*args,**kwargs)
NativeJServer.run_server=loop
sys.argv=['jac','run','--serve','--no-client','--port',os.environ['HTTP_PORT'],'server.jac']
start_cli()

