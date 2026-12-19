"""Read-only replay of saved Off protocol classifications, no DB."""
import json,csv,gzip,hashlib,collections
from pathlib import Path
A=Path(__file__).resolve().parents[1];E=A/'evidence'
H=A.parent/'project-notes/measurements/visitweave-full-20261219'
read=lambda name:json.loads((E/name).read_bytes())
counts=list(csv.DictReader((E/'exchanges-process.csv').open()))
data=[];files={}
for k,b in read('bindings.json').items():
 app=b['app'];per_op=collections.defaultdict(list)
 for p in sorted((H/'review_protocol').glob(('e2e-'+app+'-main-*-off' if k in ('CT','T3') else app+'-main-*')+'.json.gz')):
  raw=p.read_bytes();d=json.loads(gzip.decompress(raw))
  if d['cell']['arm']!='jac-off':continue
  assert d['passed'] and d['cell']['app']==app
  rep=d['cell']['repeat'];files[p.name]=hashlib.sha256(raw).hexdigest()
  x,=[z for z in counts if z['app']==app and z['arm']=='jac-off' and z['repeat']==str(rep)]
  r=[i for i in d['requests'] if i['phase']=='evaluation']
  assert len({i['workflow'] for i in r})==8
  fields=['id','payload','combined','control','write','ready_messages','sql_statements_sent','sql_error','sql_skipped']
  for f in fields:assert sum(i.get(f,0) for i in r)==8*float(x[f]),(k,f)
  for i in r:
   assert i['foreground']==i['ready_messages'] and i['sql_error']==i['sql_skipped']==0
   per_op[i['operation_id']].append(tuple(i.get(f,0) for f in fields))
 for op,values in per_op.items():
  assert len(values)==24
  for key,v in collections.Counter(values).items():
   data.append(dict(code=k,app=app,operation=op,occurrences=v,**dict(zip(fields,key))))
assert len(files)==24 and sum(z['occurrences'] for z in data)==696
with (E/'off-protocol-by-operation.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=data[0]);w.writeheader();w.writerows(data)
(E/'off-protocol-inputs.json').write_text(json.dumps(files,indent=2)+'\n')
print(len(files),len(data))
