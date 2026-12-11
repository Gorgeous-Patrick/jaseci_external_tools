"""Stopped-only compact evidence; no raw SQL, runtime or native imports."""
import csv
import hashlib
import json
from pathlib import Path
import statistics as st
import sys
from collections import defaultdict

def ref(p):
 p=Path(p);return dict(path=str(p.resolve()),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def read(r):
 p=Path(r['path']);assert ref(p)['sha256']==r['sha256'];return json.loads(p.read_text())
def run(index,output):
 ip=Path(index);idx=json.loads(ip.read_text());assert idx['passed'] and idx['source_after_passed'] and not idx['cleanup_errors'] and idx['guard_error'] is None
 assert idx['stopped']['after']['pg_status']==3 and not idx['stopped']['after']['pidfile_exists']
 processes=[];inputs=[]
 for row in idx['rows']:
  s=read(row['summary']);c=s['cell']
  if c['case_id']!='keycloak_attribute_inheritance/larger':continue
  assert s['passed'] and s['native_and_physical_oracles_passed'];inputs.append(row['summary'])
  by_op=defaultdict(list)
  for w in s['workflows']:
   if w['phase']!='evaluation':continue
   for request in w['business_requests']:
    rid=request['request_id'];counts={r['role']:r['counts'] for r in s['request_role_counts'] if r['request_id']==rid}
    scopes=[r for r in s['mechanism']['scopes'] if r['request_id']==rid]
    data=dict(http_ms=request['http_ms'],FG_SENT=counts.get('foreground',{}).get('SENT',0),FG_Ready=counts.get('foreground',{}).get('Ready',0),BG_SENT=counts.get('background_prefetch',{}).get('SENT',0),BG_Ready=counts.get('background_prefetch',{}).get('Ready',0),jobs=None,snapshot_exports=None)
    if len(scopes)==1:
     data['jobs']=scopes[0]['counts'].get('enqueued');data['snapshot_exports']=scopes[0]['counts'].get('snapshot_exports')
    elif c['mode']=='off' and not scopes:data['jobs']=0;data['snapshot_exports']=0
    by_op[request['operation_id']].append(data)
  for op,values in by_op.items():
   assert len(values)==3
   processes.append(dict(mode=c['mode'],repeat=c['repeat'],operation=op,**{k:st.mean(v[k] for v in values) if all(v[k] is not None for v in values) else None for k in values[0]}))
 assert len(inputs)==9
 output=Path(output);output.mkdir(parents=True,exist_ok=False)
 rows=[]
 for op in sorted({r['operation'] for r in processes}):
  for mode in ('off','base','adaptive'):
   p=[r for r in processes if r['operation']==op and r['mode']==mode];assert sorted(r['repeat'] for r in p)==[0,1,2]
   rows.append(dict(operation=op,mode=mode,**{k:st.mean(v[k] for v in p) if all(v[k] is not None for v in p) else None for k in ('http_ms','FG_SENT','FG_Ready','BG_SENT','BG_Ready','jobs','snapshot_exports')}))
 (output/'evidence.json').write_text(json.dumps(dict(index=ref(ip),inputs=inputs,rows=rows,processes=processes,units='Each metric: per-process mean over 3 evaluation requests for this operation, then equal mean of 3 processes. SENT is statement count; Ready is protocol completion, neither is a direct measured network RTT.'),indent=2))
 with (output/'operations.csv').open('w') as f:
  w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
 (output/'manifest.json').write_text(json.dumps(dict(passed=True,source=ref(__file__),files=[ref(p) for p in sorted(output.iterdir())]),indent=2))
 print(json.dumps(dict(passed=True,operations=len(rows)//3,output=str(output))))
if __name__=='__main__':run(*sys.argv[1:])
