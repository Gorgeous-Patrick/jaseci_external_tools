"""Lightweight read-only check of the controller, receipts and last job."""
import json,time,sys,os,shutil
from pathlib import Path
f=Path(__file__).resolve().parents[1]
m=f.parents[1]/"project-notes/measurements"
a=m/f.name
d=m/'visitweave-full-deep-20261228'
b=m/'visitweave-dbridge-round2-20261228'
def last(p):
    if not p.is_file():return ''
    with p.open('rb') as raw:
        raw.seek(max(0,p.stat().st_size-8192))
        return (raw.read().decode(errors='replace').strip().splitlines() or [''])[-1]
def counts():
    return tuple(sum(1 for _ in x.glob(y)) for x,y in [(a/'accepted','*.json'),(a/'other-v2','*.json.gz'),(d,'*/done.json'),(b/'jobs','*/done.json'),(a/'supplement','*/closed-*.json'),(b/'supplement/closed','*.json')])
def poll():
    r=json.loads(last(a/'round.jsonl'))
    log=Path(r.get('log',''))
    if 'exit_code' not in r and r['stage'] in ('main-and-deep','extension') and last(a/'progress.jsonl'):
        j=json.loads(last(a/'progress.jsonl'))
        if j.get('log'):log=Path(j['log'])
    progress=counts()
    status=last(log)[:170]
    print(time.ctime(),r['stage'],progress,sum(progress),'/1279',shutil.disk_usage(a).free//2**20,'MiB',status,flush=True)
    return r,progress
if __name__=='__main__':
    r,initial=poll()
    if len(sys.argv)>1:
        tag=r['tag']
        deadline=time.monotonic()+int(sys.argv[1])
        while time.monotonic()<deadline and not (a/('round-'+tag+'.exit')).exists():
            time.sleep(30)
            if sum(counts())-sum(initial)>=50:break
        r,now=poll()
        end=a/('round-'+tag+'.exit')
        if end.exists():print('controller exit',last(end),r['stage'])
