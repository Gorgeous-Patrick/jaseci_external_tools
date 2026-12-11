"""Real native CLI with common wire/job observation, no probability policy patch."""
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys

config = json.loads(Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG']).read_text())
path = Path(config['plan']['path'])
assert hashlib.sha256(path.read_bytes()).hexdigest() == config['plan']['sha256']
plan = json.loads(path.read_text())
for path in reversed(plan['python_paths']):
    sys.path.insert(0, path)
import jaclang
for installer in plan['observer_installers']:
    getattr(importlib.import_module(installer['module']), installer.get('function', 'install'))()
sys.path.insert(0, str(Path(__file__).resolve().parent))
import observer
observer.install()
if os.environ.get('TTG_PERF_SERVER_GENERATION')=='2':
    import atexit
    import continuation_probe as probe
    import seams
    control=seams.install(config['overhead_arm'],probe)
    original_drain=probe.drain_after_response
    def drain(rid,*args,**kwargs):
        result=original_drain(rid,*args,**kwargs)
        assert result['pending']==0 and result['observed_pool_futures']==0
        result['fixed_skip']=control()
        assert result['fixed_skip']['passed']
        return result
    probe.drain_after_response=drain
    def save_control():
        path=Path(os.environ['TTG_PERF_DIR'])/'region-overhead-control.json'
        with path.open('x') as stream:json.dump(control(),stream)
    atexit.register(save_control)
importlib.import_module(plan['control_module']).start(int(os.environ['TTG_PERF_CONTROL_PORT']))
from jaclang.scale.server.native_server import NativeJServer
from jaclang.cli.cli_boot import start_cli
old = NativeJServer.run_server


def loopback(self, *args, **kwargs):
    kwargs['host'] = '127.0.0.1'
    return old(self, *args, **kwargs)


NativeJServer.run_server = loopback
sys.argv = ['jac', 'run', '--serve', '--no-client', '--port', os.environ['TTG_HTTP_PORT'], 'server.jac']
start_cli()
