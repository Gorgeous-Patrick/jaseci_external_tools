"""Read-only controller, app service and disk monitor. Does not signal processes."""
import json,os,time,sys,shutil
from pathlib import Path
from study import D
pid=int(sys.argv[1])
p=Path('/proc')/str(pid)
assert any(x in (p/'cmdline').read_bytes() for x in (b'perform.py',b'resume.py'))
start=(p/'stat').read_text().split()[21]
def stats(q):
    try:
        x=(q/'stat').read_text().split()
        return dict(pid=x[0],state=x[2],comm=x[1],start_ticks=x[21],cpu_ticks=int(x[13])+int(x[14]),threads=x[19],rss_pages=x[23])
    except FileNotFoundError:return None
with (D/f'monitor-{pid}.jsonl').open('x')as out:
    while True:
        s=stats(p)
        if not s or s['start_ticks']!=start:break
        try: children=[stats(p.parent/q)for q in (p/'task'/str(pid)/'children').read_text().split()]
        except FileNotFoundError:children=[]
        events=[json.loads(l)for l in (D/'events.jsonl').read_text().splitlines()if l.endswith('}')]
        row=dict(ts=time.time(),controller=s,children=children,disk_free=shutil.disk_usage(D).free,latest=events[-1],accepted=sum('accepted'in e and 'pilot'not in e['accepted']for e in events))
        print(json.dumps(row),file=out,flush=True)
        time.sleep(6)
    print('PID no longer active; check parent exit')
