"""Verify the shareable result tables with only Python's standard library."""
import csv
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

p = Path(__file__).resolve().parent
m = json.loads((p/'manifest.json').read_text())
for path, sha in m['files'].items():
    assert hashlib.sha256((p/path).read_bytes()).hexdigest()==sha, path
def table(file):
    with (p/(file+'.csv')).open() as f:
        return list(csv.DictReader(f))
group = defaultdict(list)
pids = {}
requests = table('requests')
assert len(requests)==1350
for row in requests:
    k = row['app'], row['mode'], int(row['repeat'])
    assert pids.setdefault(k,row['pid'])==row['pid']
    w = int(row['workflow'])
    assert row['phase']==['cold','warmup','warmup','evaluation','evaluation','evaluation'][w]
    assert int(row['ready'])==int(row['fg_ready'])+int(row['bg_ready'])
    group[k,w].append(row)
assert len(set(pids.values()))==len(pids)==45 and len(group)==270
for wf in group.values():
    assert [r['operation'] for r in wf]==['guest','staff','partner','public_menu','one_level']
def get(app,mode,metric,op=None):
    return [mean(sum(float(r[metric]) for r in group[(app,mode,i),w] if not op or r['operation']==op)
                 for w in (3,4,5)) for i in range(3)]
for name, n in [('comparison',5), ('operation-comparison',25)]:
    rows = table(name)
    assert len(rows)==n
    for r in rows:
        a=r['app']
        op=r.get('operation')
        def vector(mode,field='http_ms'):
            return get(a,mode,field,op)
        def check(k,v):
            assert math.isclose(float(r[k]),v,abs_tol=1e-7), (a,op,k,v)
        for mode, col in [('off','off'),('adaptive','adaptive'),('adaptive-one','one')]:
            check(col,mean(vector(mode)))
            if mode!='off':
                for suffix,field in [('ready','ready'),('payload','payloads'),('wait','wait_ms')]:
                    check(col+'_'+suffix,mean(vector(mode,field)))
        l,c=vector('adaptive'),vector('adaptive-one')
        check('reduction_pct',100*(1-mean(l)/mean(c)))
        for i in range(3):
            check('paired_pct_'+str(i),100*(1-l[i]/c[i]))
        if not op:
            print(a,'Off %.2f  Adaptive %.2f  Constant-one %.2f  Adaptive saving %+.2f%%' %
                  (mean(vector('off')),mean(l),mean(c),float(r['reduction_pct'])))
print('OK: %d hashed files, 45 processes, 1350 requests, 5 workflow and 25 operation comparisons.' % len(m['files']))
