"""Read only the stopped SSD study log; retain exact evidence identity."""
import json
import shlex
import subprocess
from pathlib import Path
from remote_owned import Remote, ssh

HERE = Path(__file__).resolve().parent
E = HERE.parents[1] / 'project-notes/measurements/visitweave-region-wait-fix-20261216'
index = json.loads((E / 'ssd-final1/index.json').read_text())
assert index['passed'] and index['source_after_passed'] and not index['cleanup_errors']
assert index['status']['pg_status'] == 3 and not index['status']['pidfile_exists']
remote = Remote(E / 'owner-ssd-v2')
assert remote.rpc('status')['pg_status'] == 3
cells = [{k: c[k] for k in ('id', 'database', 'started', 'elapsed_s')} for c in index['cells']]
r = remote.reservation
args = ['python3', '-', r['remote_root'], r['owner'], json.dumps(cells)]
proc = subprocess.run(ssh() + [shlex.join(args)], input=(HERE / 'read_commit_log.py').read_text(),
                      text=True, capture_output=True, timeout=180)
assert proc.returncode == 0, proc.stderr
value = json.loads(proc.stdout)
assert value['passed'] and len(value['cells']) == 72
out = E / 'ssd-commit-log-v1.json'
with out.open('x') as stream:
    stream.write(proc.stdout)
print(json.dumps(dict(path=str(out), commits=sum(c['commits'] for c in value['cells'].values()),
                      maximum_ms=max(c['commit_max_ms'] for c in value['cells'].values()),
                      over_100ms=sum(c['over_100ms'] for c in value['cells'].values()),
                      over_1000ms=sum(c['over_1000ms'] for c in value['cells'].values()),
                      log_bytes=value['log_bytes'])))
