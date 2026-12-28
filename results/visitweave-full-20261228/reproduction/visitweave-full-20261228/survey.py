from pathlib import Path
import json,hashlib,functools,sys
D=Path(__file__).resolve().parent
M=D.parents[1]/'project-notes/measurements'
P=M/'visitweave-large-db-supplemental-20261216'
def read(p):return json.loads(Path(p).read_text())
def get(x):
 assert sha(x['path'])==x['sha256'],x['path']
 return read(x['path'])
@functools.lru_cache(None)
def sha(p):
 p=Path(p)
 return hashlib.sha256(p.read_bytes()).hexdigest()if p.is_file() else None
s=read(P/'measurement-main-v5/schedule-index-final.json')
if __name__=='__main__':
 bad=set()
 for i,c in enumerate(s['completed'][:33]):
  d=get(c['index']);v=get(d['plan'])
  for r in v['sources']:
   if sha(r['path'])!=r['sha256']:bad.add(r['path'])
  if i in (5,23,30):
   print(i,v['cell_timeout_s'],v['request_timeout_s'],v['image']['owner'])
   print(v['versions'].keys(),get(v['versions']['two_dbtime_log_on'])['environment']['TTG_RUNTIME_SOURCE'])
   print(list(d['completed'][0].keys()))
 print(len(bad),'stale files',sorted(bad)[:8])
