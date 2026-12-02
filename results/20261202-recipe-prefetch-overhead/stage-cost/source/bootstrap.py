"""Actual frozen-driver fake-socket integration. No database or connections."""
import contextlib,importlib.util,json,os,sys,tempfile
from pathlib import Path
from unittest.mock import MagicMock,patch
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1]
sys.path.insert(0,str(OWN.parent/'ttg-background-batching-performance-20261117'))
from batch_probe import install
from stage_probe import Probe,JOB
import jaclang
from jaclang.data import pgwire
from jaclang.runtime import ttg_access_plan
assert sys._is_gil_enabled()is False and ttg_access_plan.background_pool_state()=={}
class Sink:
 ENABLED=True;BASE={'TTG_PERF_SERVER_GENERATION':'import-check'};CONNECTIONS={}
 def binding(self):return ('test:1','background_prefetch','thread')
 def _identity(self,b):return dict(origin_request_id=b[0],role=b[1],actual_executor=b[2],client_process_pid=os.getpid(),server_generation='check')
 def event(self,*a,**k):pass
 def flush(self):return {}
 def drain_after_response(self,*a,**k):return {}
sink=Sink()
with contextlib.nullcontext(tempfile.mkdtemp(prefix='recipe-stage-check-'))as folder:
 os.environ['TTG_PERF_DIR']=folder;collector=install(module=pgwire,sink=sink)
 if sys.argv[1]=='heavy':
  s=importlib.util.spec_from_file_location('_heavy',os.environ['TTG_RECIPE_OBSERVER']);o=importlib.util.module_from_spec(s);sys.modules[s.name]=o;s.loader.exec_module(o);heavy=o.install(folder,sink=sink)
 probe=Probe(sink,folder);probe.install(skip_submit=sys.argv[1]=='heavy');probe.finish_install()
 with patch.object(pgwire.PgWireConnection,'_connect_socket'),patch.object(pgwire.PgWireConnection,'_startup'):conn=pgwire.PgWireConnection(user='fake')
 conn._sock=MagicMock();sink.CONNECTIONS[id(conn)]=(123,'fake','bootstrap');probe.origins['fakejob']=sink.binding()
 token=JOB.set('fakejob')
 with patch.object(pgwire.PgWireConnection,'_read_message',side_effect=[('C',b'SELECT 0\x00'),('C',b'ROLLBACK\x00'),('Z',b'I')]):assert conn.run_batch([('SELECT :n',{'n':7}),('ROLLBACK',{})])==[[],[]]
 JOB.reset(token)
 assert conn._sock.sendall.call_count==1 and not collector.errors and len(collector.records)==1
 assert {'wire.prepare','wire.exchange','wire.run_batch','observer.batch_event'}<={r['kind']for r in probe.rows}
 assert all(r['end_ns']>=r['start_ns']and r['thread_cpu_ns']>=0 for r in probe.rows)
 if sys.argv[1]=='heavy':assert not[r for r in heavy.events if r['kind']=='diagnostic_error']
 print(json.dumps(dict(passed=True,mode=sys.argv[1],records=len(probe.rows),seams=probe.installed,GIL=False,DB_calls=0,connections=0)))
 sink.flush()
