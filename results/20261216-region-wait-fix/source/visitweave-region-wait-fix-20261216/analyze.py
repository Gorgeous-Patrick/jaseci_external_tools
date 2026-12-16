"""Saved accepted before/after results only; keep all repeats and phases."""
import csv,json,statistics,hashlib
from pathlib import Path
E=Path(__file__).resolve().parents[2]/'project-notes/measurements/visitweave-region-wait-fix-20261216'
def main():
 index=json.loads((E/'main-v2/index.json').read_text())
 completion=json.loads((E/'main-v2-completion.json').read_text())
 assert completion['passed'] and completion['measurement_passed'] and completion['eventual_lifecycle_passed'] and index['source_after_passed']
 assert hashlib.sha256((E/'main-v2/index.json').read_bytes()).hexdigest()==completion['index']['sha256']
 assert len(index['cells'])==72
 out=E/'delivery-v1';out.mkdir(exist_ok=False)
 processes=[];requests=[];mechanism=[]
 for cell in index['cells']:
  v=json.loads(Path(cell['result']).read_text());assert v['passed']
  meta={k:cell[k] for k in ('app','mode','version','repeat')}
  evals=[r['workflow_ms'] for r in v['results'] if r['phase']=='eval'];assert len(evals)==3
  processes.append(meta|dict(mean_ms=statistics.mean(evals),samples=evals,result=cell['result']))
  for r in v['results']:
   requests.append(meta|{k:r[k] for k in ('index','phase','workflow_ms','reset_ms')})
   for i,op in enumerate(r['operations']):
    bg=op['prefetch'].get('fusion',{}).get('background_sql',{})
    mechanism.append(meta|dict(workflow=r['index'],phase=r['phase'],operation=i,counters=bg,drain_ms=op['drain_ms'],commit_ms=op['commit_ms']))
 rows=[]
 for app in dict.fromkeys(p['app'] for p in processes):
  for mode in ('off','base','adaptive'):
   vals={version:[p['mean_ms'] for p in sorted(processes,key=lambda p:p['repeat']) if p['app']==app and p['mode']==mode and p['version']==version] for version in ('before','after')}
   b,a=statistics.mean(vals['before']),statistics.mean(vals['after'])
   rows.append(dict(app=app,mode=mode,before_ms=b,after_ms=a,change_percent=100*(a/b-1),within_5_percent=a/b<=1.05,before_min=min(vals['before']),before_max=max(vals['before']),after_min=min(vals['after']),after_max=max(vals['after']),before_processes=vals['before'],after_processes=vals['after'],paired_ratios=[y/x for x,y in zip(vals['before'],vals['after'])]))
 def save(name,value):(out/name).write_text(json.dumps(value,indent=2))
 save('summary.json',rows);save('processes.json',processes);save('requests.json',requests);save('mechanism.json',mechanism)
 for name,values in [('summary.csv',rows),('processes.csv',processes),('requests.csv',requests)]:
  with (out/name).open('w') as f:
   w=csv.DictWriter(f,fieldnames=list(values[0]));w.writeheader();w.writerows(values)
 save('manifest.json',dict(inputs=[dict(path=str(E/'main-v2/index.json'),sha256=hashlib.sha256((E/'main-v2/index.json').read_bytes()).hexdigest())],files=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(out.iterdir())]))
 print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
