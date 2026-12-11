"""Sixteen-case delivery with explicit Dec8 source compatibility, no extra repeats."""
import csv, hashlib, json, shutil, sys, statistics
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'project-notes/measurements/ttg-visit-region-20261208/delivery-v1'

def ref(p):
 p=Path(p);return dict(path=str(p.resolve()),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def read(r):
 assert ref(r['path'])['sha256']==r['sha256'];return json.loads(Path(r['path']).read_text())
def dump(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n')

def main(new_summary,output):
 output=Path(output);output.mkdir(parents=True,exist_ok=False)
 datasets=[('deep',json.loads((OLD/'deep-performance.json').read_text())),
           ('apps',json.loads((OLD/'apps-performance.json').read_text())),
           ('new',json.loads(Path(new_summary).read_text()))]
 audits=[];allrows=[];processes=[]
 proof=json.loads((OLD/'evidence/compiler-flow-equivalence.json').read_text())
 assert proof['passed'] and all(c['all_checkpoint_fields_equal'] for c in proof['checks'] if 'app' in c)
 for stage,data in datasets:
  index=read(data['index']);plan=read(data['plan'])
  assert index['passed'] and index['source_after_passed'] and not index['cleanup_errors'] and index['guard_error'] is None
  assert index['stopped']['after']['pg_status']==3 and not index['stopped']['after']['pidfile_exists']
  assert all(p['exit_code']==0 for p in index['owned_processes'])
  assert plan['declared']['cold']==1 and plan['declared']['warmup']==2 and plan['declared']['evaluation']==3
  assert plan['fixture_seed']==42 and plan['modes']==['off','base','adaptive']
  freeze=read(plan['source_freeze']);differences=[]
  for row in freeze['files']:
   assert ref(row['snapshot']['path'])['sha256']==row['snapshot']['sha256']==row['live']['sha256']
   current=ref(row['live']['path'])
   if current['sha256']!=row['live']['sha256']:differences.append(dict(before=row['live'],current=current))
  if stage=='apps':
   assert len(differences)==1
   d=differences[0];assert Path(d['before']['path']).name=='ttg_visit_dependencies.py'
   assert d['before']['sha256']==proof['original'] and d['current']['sha256']==proof['candidate']
  else:assert not differences, differences
  expected={'deep':90,'apps':18,'new':36}[stage]
  assert len(index['rows'])==expected
  stage_processes=[]
  for item in index['rows']:
   s=read(item['summary']);assert s['passed'] and s['native_and_physical_oracles_passed'];c=s['cell']
   values={phase:[w['total_http_ms'] for w in s['workflows'] if w['phase']==phase] for phase in ('cold','warmup','evaluation')}
   assert [len(values[p]) for p in ('cold','warmup','evaluation')]==[1,2,3]
   stage_processes.append(dict(case=c['case_id'],mode=c['mode'],repeat=c['repeat'],evaluation_ms=statistics.mean(values['evaluation']),evaluation_vector_ms=values['evaluation'],cold_ms=values['cold'],warmup_ms=values['warmup'],summary=item['summary'],source_stage=stage))
  audits.append(dict(stage=stage,index=data['index'],plan=data['plan'],source_freeze=plan['source_freeze'],
   runtime_differences=differences,compiler_equivalence=ref(OLD/'evidence/compiler-flow-equivalence.json') if differences else None,
   scope='Same captured runtime bytes' if not differences else 'Only conservative branch-alias compiler fix differs; exact app checkpoint output equivalence is separately proved; not identical capture source'))
  for saved in data['rows']:
   modes={}
   for mode in ('off','base','adaptive'):
    sub=sorted([p for p in stage_processes if p['case']==saved['case'] and p['mode']==mode],key=lambda p:p['repeat'])
    assert [p['repeat'] for p in sub]==[0,1,2]
    vals=[p['evaluation_ms'] for p in sub];mean=statistics.mean(vals)
    oldmean=saved['modes'][mode]['mean_ms'] if 'modes' in saved else saved[mode+'_ms']
    assert abs(mean-oldmean)<1e-9
    modes[mode]=dict(mean_ms=mean,process_means_ms=vals,minimum_ms=min(vals),maximum_ms=max(vals))
   allrows.append(dict(case=saved['case'],modes=modes,base_vs_off_pct=100*(modes['base']['mean_ms']/modes['off']['mean_ms']-1),adaptive_vs_off_pct=100*(modes['adaptive']['mean_ms']/modes['off']['mean_ms']-1)))
  processes.extend(stage_processes)
 assert len(allrows)==len({r['case'] for r in allrows})==16 and len(processes)==144
 dump(output/'source-compatibility.json',dict(passed=True,stages=audits,old_captures_preserved=True,retiming_or_extra_repeats=False))
 dump(output/'summary.json',dict(rows=allrows,processes=processes,estimand='For each process, mean of 3 complete evaluation workflow HTTP sums; equal mean of 3 fresh processes per mode. Fixed fixture seed42, clarity1 database and local runtime. Dec8/Dec9 capture stages retain provenance.',source_compatibility=ref(output/'source-compatibility.json')))
 with (output/'performance.csv').open('w') as f:
  w=csv.writer(f);w.writerow(['case','off_ms','base_ms','adaptive_ms','base_vs_off_pct','adaptive_vs_off_pct'])
  for r in allrows:w.writerow([r['case']]+[r['modes'][m]['mean_ms'] for m in ('off','base','adaptive')]+[r['base_vs_off_pct'],r['adaptive_vs_off_pct']])
 dump(output/'manifest.json',dict(source=ref(__file__),files=[ref(p) for p in sorted(output.iterdir())]))
 print(json.dumps(dict(passed=True,cases=16,processes=144,output=str(output))))
if __name__=='__main__':main(*sys.argv[1:])
