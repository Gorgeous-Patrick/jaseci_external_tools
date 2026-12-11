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
if os.environ.get('TTG_PERF_SERVER_GENERATION') == '2':
    import prediction_observer
    import continuation_probe
    prediction_observer.install(Path(os.environ['TTG_PERF_DIR']), continuation_probe)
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
