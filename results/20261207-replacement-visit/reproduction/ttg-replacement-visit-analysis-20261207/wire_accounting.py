"""Post-stop wire/work amplification: equal process means, all eval vectors."""
import csv,hashlib,json,statistics,sys
from collections import defaultdict
from pathlib import Path
p=Path(sys.argv[1]);out=Path(sys.argv[2]);data=json.loads(p.read_text());wf=defaultdict(lambda:defaultdict(float))
for x in data:
 if x['phase']!='evaluation':continue
 k=(x['case'],x['mode'],x['repeat'],x['workflow']);wf[k]['observed_futures']+=x['observed_pool_futures'];wf[k]['http_ms']+=x['http_ms']
 for role,counts in x['role_counts'].items():
  for metric,value in counts.items():wf[k][role+':'+metric]+=value
processes=[];rows=[]
for case in sorted({k[0] for k in wf}):
 for mode in ['off','base','adaptive']:
  ps=[]
  for rep in range(3):
   ws=[v for k,v in wf.items() if k[:3]==(case,mode,rep)];assert len(ws)==3
   fields={k for w in ws for k in w};m={k:statistics.mean(w.get(k,0) for w in ws) for k in fields}
   ps.append(m);processes.append(dict(case=case,mode=mode,repeat=rep,means=m,workflow_vectors=ws))
  fields={k for m in ps for k in m};means={k:statistics.mean(m.get(k,0) for m in ps) for k in fields}
  rows.append(dict(case=case,mode=mode,means=means,N_processes=3))
r=dict(input=dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()),rows=rows,processes=processes,scope='Actual protocol SENT/Ready and observed background Futures per full evaluation workflow. Equal mean of three process means. Not independent HTTP samples or a CPU causal decomposition.')
(out/'wire-accounting.json').write_text(json.dumps(r,indent=2)+'\n')
fields=['observed_futures','foreground:SENT','foreground:Ready','foreground:purpose:ordinary_path','foreground:purpose:payload','background_prefetch:SENT','background_prefetch:Ready','background_prefetch:purpose:ordinary_path','background_prefetch:purpose:emitted_batch_path','background_prefetch:purpose:payload']
with (out/'wire-accounting.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['case','mode','N_processes']+fields)
 for row in rows:w.writerow([row['case'],row['mode'],3]+[row['means'].get(k,0) for k in fields])
print((out/'wire-accounting.csv').read_text())
