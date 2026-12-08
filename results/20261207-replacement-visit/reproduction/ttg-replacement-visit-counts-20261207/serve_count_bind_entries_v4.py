"""Native service entrypoint for the Off/Base count-only capture.

Reuses the accepted loopback service and post-response drain control. It does
not install the performance observer; only the T13 logical-access/SQLBlock
count observer is attached.
"""
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
config = json.loads(Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG']).read_text())
plan_ref = config['plan']
plan_path = Path(plan_ref['path']).resolve(strict=True)
assert hashlib.sha256(plan_path.read_bytes()).hexdigest() == plan_ref['sha256']
plan = json.loads(plan_path.read_text())
for path in reversed(plan['python_paths']):
    sys.path.insert(0, path)
sys.path.insert(0, str(HERE))

import jaclang
# The existing continuation drain only sees registered futures. Install the
# exact plan-bound background observer first so submit/complete/pending records
# flow through the already accepted control_module drain path.
background_installers = [
    item for item in plan['observer_installers']
    if item.get('module', '').rsplit('.', 1)[-1] == 'background_observer'
]
if len(background_installers) != 1:
    raise RuntimeError('Count-only plan must bind exactly one accepted background_observer')
background_installer = background_installers[0]
getattr(importlib.import_module(background_installer['module']),
        background_installer.get('function', 'install'))()

# The additive composition loads the original observer unchanged and wraps the
# actual bind method after background instrumentation.
import server_capture_bind_entries_v4 as server_capture
server_capture.install()

# Keep the accepted post-response background drain endpoint; this diagnostic
# does not add a wait inside the business handler.
importlib.import_module(plan['control_module']).start(int(os.environ['TTG_PERF_CONTROL_PORT']))

from jaclang.scale.server.native_server import NativeJServer
from jaclang.cli.cli_boot import start_cli

old_run_server = NativeJServer.run_server


def loopback(self, *args, **kwargs):
    kwargs['host'] = '127.0.0.1'
    return old_run_server(self, *args, **kwargs)


NativeJServer.run_server = loopback
sys.argv = ['jac', 'run', '--serve', '--no-client', '--port',
            os.environ['TTG_HTTP_PORT'], 'server.jac']
try:
    start_cli()
finally:
    server_capture.export_raw()
