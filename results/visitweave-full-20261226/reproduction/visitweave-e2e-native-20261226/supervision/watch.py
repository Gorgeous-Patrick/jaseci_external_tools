"""Run the E2E controller durably. Only the controller accepts or releases data."""
import sys, subprocess, json, os, time, hashlib, shutil
from pathlib import Path
from datetime import datetime, timezone

os.umask(0o077)
directory = Path(__file__).resolve().parents[1]
root = directory.parents[1]
out = root / 'project-notes' / 'measurements' / directory.name
tag = sys.argv[1]
assert tag.isalnum() and __debug__
os.chdir(root)
plan = out / 'plan-menus-first.json'
digest = hashlib.sha256(plan.read_bytes()).hexdigest()
assert digest == '0d2efb5d41968f91f104ae5d97e8df33d2fdfeaa858774f33afe84ba0f2fd4a1'
schedule = json.loads(plan.read_text())
order = [schedule['items'][i] for i in schedule['order']]
log = out / (tag+'.log')
def now():
    return datetime.now(timezone.utc).isoformat()

def save(name,data):
    with (out/name).open('x') as f:
        json.dump(data,f,indent=2)

command = [sys.executable,'-B','-u',str(directory/'run.py'),'run',tag]
with log.open('xb') as stream:
    p = subprocess.Popen(command,stdout=stream,stderr=subprocess.STDOUT)
    start = time.monotonic()
    save(tag+'-start.json', dict(time=now(),command=command,pid=p.pid,supervisor=os.getpid(),
          ticks=Path(f'/proc/{p.pid}/stat').read_text().split()[21],plan_sha256=digest,log=str(log)))
    while True:
        code = p.poll()
        done = {x.stem for x in (out/'accepted').glob('*.json')}
        pilot = sum(x['stage']=='pilot' for x in order if x['key'] in done)
        next_item = next((x for x in order if x['key'] not in done),None)
        row = dict(time=now(),pid=p.pid,elapsed=round(time.monotonic()-start),accepted=len(done),
                   pilot=pilot,main=len(done)-pilot,next_unaccepted=next_item and next_item['key'],
                   free=shutil.disk_usage(out).free,exit_code=code)
        with (out/(tag+'-monitor.jsonl')).open('a') as f:
            print(json.dumps(row),file=f)
        if code is not None:
            break
        try:
            p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            pass
    passed = code == 0 and pilot == 84 and len(done)==336 and (out/'complete.json').exists()
    if passed:
        receipt = json.loads((out/'complete.json').read_text())
        passed = (receipt['passed'] and receipt['plan']['sha256']==digest and
                  len(set(receipt['archive_shas']))==336 and
                  all(hashlib.sha256(Path(f['path']).read_bytes()).hexdigest()==f['sha256'] for f in receipt['files']))
    save(tag+'-stopped.json',dict(row,passed=passed))
    sys.exit(0 if passed else (code or 1))
