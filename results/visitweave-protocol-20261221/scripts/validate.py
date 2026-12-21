"""Offline acceptance checks in addition to fold.py's event and SQL validation."""
import csv, json
from pathlib import Path
from collections import Counter
here=Path(__file__).resolve().parent
h=here.parents[1]/'project-notes/measurements'/here.name
assert (h/'exit').read_text().strip()=='0'
events=[json.loads(l)for l in (h/'progress.jsonl').read_text().splitlines()]
accepted=[e for e in events if e['event']=='accepted']
schedule=json.loads((h/'schedule.json').read_text())
assert [e['tag'] for e in accepted]==[s['tag'] for s in schedule]
assert all(e['exit']==0 for e in accepted)
assert [s['arm'] for s in schedule]==['unnamed']*36+['named']*36
life=[json.loads(l)for l in (h/'lifecycle.jsonl').read_text().splitlines()]
started={(e['app'],e['pid'])for e in life if e['action']=='start'}
stopped={(e['app'],e['pid'])for e in life if e.get('stopped')}
assert started==stopped and len(started)==6
assert [e['other_clients']for e in life if e['action']=='idle']==[0]*6
with (h/'results/requests.csv').open() as f: rows=list(csv.DictReader(f))
assert len(rows)==2160
counts=Counter()
for r in rows:
 if int(r['w'])<3:continue
 used=sum(int(r[k]) for k in ('reuse','js_reuse','bg_reuse'))
 total=int(r['calls'])
 assert used==int(r['reused_target'])==total-int(r['target_parse'])
 if r['arm']=='unnamed':assert used==0
 elif r['mode']in ('seq','ref'):assert used==total
 else:assert int(r['discard'])==1 and int(r['first'])<=int(r['target_parse'])
 counts[r['arm']]+=total
assert counts['unnamed']==counts['named']>0
print('OK',len(accepted),'processes,',len(started),'dedicated DB cycles incl pilot, eval target executions',dict(counts))
