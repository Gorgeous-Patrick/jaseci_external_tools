"""Stopped task-owned PostgreSQL log analysis; no SQL workload or server changes."""
import base64,gzip,hashlib,json,os,re,statistics
from pathlib import Path
from remote_owned import Remote
E=Path(__file__).resolve().parents[2]/'project-notes/measurements/visitweave-region-wait-fix-20261216'
def main():
 idx=json.loads((E/'main-v2/index.json').read_text());assert idx['status']['pg_status']==3 and not idx['status']['pidfile_exists']
 remote=Remote(E/'owner');record=remote.rpc('duration_gzip',record=False)
 packed=base64.b64decode(record.pop('base64'));assert hashlib.sha256(packed).hexdigest()==record['compressed_sha256']
 raw=gzip.decompress(packed);assert hashlib.sha256(raw).hexdigest()==record['sha256']
 target=E/'private-server-log.gz'
 with os.fdopen(os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(packed)
 dbs={c['database']:c['id'] for c in idx['cells']};values={db:{} for db in dbs};checkpoints=[]
 for line in raw.decode(errors='replace').splitlines():
  fields=line.split('|',4)
  if len(fields)!=5:continue
  _,ts,pid,db,body=fields
  if 'checkpoint starting:' in body or 'checkpoint complete:' in body or 'checkpoints are occurring too frequently' in body:
   checkpoints.append(dict(timestamp=ts,pid=pid,message=body.strip()))
  if db not in dbs:continue
  m=re.search(r'duration: ([0-9.]+) ms\s+(parse|bind|execute|statement)\b',body)
  if m:values[db].setdefault(m[2],[]).append(float(m[1]))
 summary=[]
 for db,phases in values.items():
  summary.append(dict(cell=dbs[db],database=db,phases={phase:dict(n=len(v),sum_ms=sum(v),mean_ms=statistics.mean(v),max_ms=max(v),over_10ms=sum(x>10 for x in v),over_100ms=sum(x>100 for x in v)) for phase,v in phases.items()}))
 out=dict(log_binding={k:v for k,v in record.items() if k!='text'},scope='Entire per-cell DB lifetime including setup/reset/verification; server parse/bind/execute times are NOT application wait or network RTT. No per-workflow attribution.',cells=summary,checkpoints=checkpoints,raw_log_private=str(target))
 (E/'server-diagnostic.json').write_text(json.dumps(out,indent=2));print(json.dumps(dict(cells=len(summary),log_bytes=len(raw),checkpoints=len(checkpoints))))
if __name__=='__main__':main()
