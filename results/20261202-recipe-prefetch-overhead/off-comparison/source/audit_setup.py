"""Verify actual removed statements and first business batch from sealed traces."""
import argparse,gzip,hashlib,json,statistics
from pathlib import Path
def read(p):return json.loads(Path(p).read_text())
def ref(p):p=Path(p).resolve();return {'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
def checked(r):assert ref(r['path'])==r;return Path(r['path'])
def rows(p):
 with gzip.open(p,'rt')if p.suffix=='.gz'else p.open() as f:
  for line in f:yield json.loads(line)
def main(index_path,out):
 idx=read(index_path);assert idx['passed']and idx['source_after_passed'];out=Path(out);assert not out.exists();samples=[]
 for t in idx['rows']:
  seal=read(checked(t['result']['raw']));case=Path(t['result']['raw']['path']).parent
  reqs=[r for r in read(case/'requests.json')if r['phase']=='workflow'];assert len(reqs)==19
  ids={r['request']for r in reqs};statements=[];batches=[]
  for pat,dest in [('*batch-statements.jsonl.gz',statements),('*batches.jsonl.gz',batches)]:
   for path in case.glob(pat):
    assert ref(path)['sha256']==seal['files'][path.name]
    dest.extend(r for r in rows(path)if r.get('role')=='background_prefetch'and r.get('origin_request_id')in ids)
  if t['variant']=='off':
   assert not statements and not batches
   samples.append(dict(trial=t['trial_id'],variant='off',phase=t['phase'],repeat=t['repeat'],background_statements=0,background_batches=0,raw=t['result']['raw']))
   continue
  assert statements and batches
  banned=('SET LOCAL lock_timeout','SET TRANSACTION READ ONLY','SET TRANSACTION SNAPSHOT','SELECT pg_backend_pid()')
  counts={s:sum(r['original_sql'].startswith(s)for r in statements)for s in banned}
  if t['variant']=='fixed':assert all(v==0 for v in counts.values())
  else:assert all(v>0 for v in counts.values())
  first_req=next(r['request']for r in reqs if r['path']=='/walker/PantryBoard')
  first=min((b for b in batches if b['origin_request_id']==first_req),key=lambda b:b['send_ns'])
  ss=sorted((s for s in statements if s['batch_id']==first['batch_id']and s['connection']==first['connection']),key=lambda s:s['statement_index'])
  assert len(ss)==(4 if t['variant']=='fixed'else 8)
  assert ss[0]['original_sql']=='BEGIN ISOLATION LEVEL SERIALIZABLE'
  assert [s['returned_rows']for s in ss[-3:]]==[3,2,0]
  assert all(s['status']=='completed'for s in ss)
  sample=dict(trial=t['trial_id'],variant=t['variant'],phase=t['phase'],repeat=t['repeat'],removed_statement_counts=counts,
   first_batch=dict(statement_count=len(ss),sql=[s['original_sql']for s in ss],rows=[s['returned_rows']for s in ss],send_to_ready_ms=(first['ready_ns']-first['send_ns'])/1e6,batch_id=first['batch_id'],backend_pid=first['backend_pid']),
   HTTP_ms=sum(r['end_ns']-r['start_ns']for r in reqs)/1e6,
   PantryBoard_first_HTTP_ms=next((r['end_ns']-r['start_ns'])/1e6 for r in reqs if r['request']==first_req),raw=t['result']['raw'])
  samples.append(sample)
 result={'passed':True,'index':ref(index_path),'source':ref(__file__),'samples':samples,'limitations':'Single-user fixture correctness only. Four-command removal does NOT preserve imported-snapshot semantics under concurrent writes. Foreground snapshot export deliberately retained. Driver identity comes from actual handshake, same in both variants. First batch times include execution/client decode; not pure RTT or individual control-statement time.'}
 out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(ref(out)))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--index',required=True);p.add_argument('--output',required=True);a=p.parse_args();main(a.index,a.output)
