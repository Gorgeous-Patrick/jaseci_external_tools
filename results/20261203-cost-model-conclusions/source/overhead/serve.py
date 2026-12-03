"""Existing CLI/service and common observation; external control only."""
import atexit,importlib,importlib.util,json,os,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
config=json.loads(Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG']).read_text())
plan=json.loads(Path(config['plan']['path']).read_text())
import hashlib
assert hashlib.sha256(Path(config['plan']['path']).read_bytes()).hexdigest()==config['plan']['sha256']
for path in reversed(plan['python_paths']):sys.path.insert(0,path)
sys.path.insert(0,str(HERE))
import jaclang
import continuation_probe as probe
import seams
for installer in plan['observer_installers']:
    getattr(importlib.import_module(installer['module']),installer.get('function','install'))()
snapshot=seams.install(config.get('arm','off'),dict(plan['model_parameters'],seed=config.get('model_seed',42)),probe)
import compact_observer
compact_observer.project_state=seams.compact_project
original_drain=probe.drain_after_response
def drain(rid,*args,**kwargs):
    result=original_drain(rid,*args,**kwargs)
    assert result['pending']==0 and result['observed_pool_futures']==0
    result['overhead_control']=snapshot()
    assert result['overhead_control']['guard_passed'] and result['overhead_control']['profile_errors']==0
    return result
probe.drain_after_response=drain
importlib.import_module(plan['control_module']).start(int(os.environ['TTG_PERF_CONTROL_PORT']))
from jaclang.scale.server.native_server import NativeJServer
from jaclang.cli.cli_boot import start_cli
old=NativeJServer.run_server
def loopback(self,*args,**kwargs):kwargs['host']='127.0.0.1';return old(self,*args,**kwargs)
NativeJServer.run_server=loopback
finished=False
def finish():
    global finished
    if finished:return
    finished=True
    value=snapshot();value['passed']=value['guard_passed'] and value['profile_errors']==0
    (Path(os.environ['TTG_PERF_DIR'])/('overhead-control-'+os.environ['TTG_PERF_SERVER_GENERATION']+'.json')).write_text(json.dumps(value,indent=2)+'\n')
atexit.register(finish)
sys.argv=['jac','run','--serve','--no-client','--port',os.environ['TTG_HTTP_PORT'],'server.jac']
try:start_cli()
finally:finish()
