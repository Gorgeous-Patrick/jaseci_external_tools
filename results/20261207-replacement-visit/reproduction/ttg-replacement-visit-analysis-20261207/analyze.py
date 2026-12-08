"""Post-stop only: source-verified summaries, process means and wire counts."""
import csv,hashlib,json,statistics,sys
from collections import defaultdict
from pathlib import Path

def ref(p):
 p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def read(r):
 assert ref(r['path'])==r
 return json.loads(Path(r['path']).read_text())
def run(indexpath,out):
 indexpath=Path(indexpath);out=Path(out);index=json.loads(indexpath.read_text())
 assert index['passed'] and index['source_after_passed'] and not index['cleanup_errors'] and index['guard_error'] is None
 assert index['stopped']['after']['pg_status']==3 and not index['stopped']['after']['pidfile_exists']
 assert all(p['exit_code'] is not None for p in index['owned_processes'])
 plan=read(index['plan']);assert len(index['rows'])==len(plan['cells'])==18
 out.mkdir(parents=True,exist_ok=False);processes=[];requests=[];mechanisms=[];catalogs={};archive_refs=[]
 for row in index['rows']:
  s=read(row['summary']);assert s['passed'] and s['native_and_physical_oracles_passed'];c=s['cell']
  case=c['case_id'];mode=c['mode'];rep=c['repeat'];evals=[w for w in s['workflows'] if w['phase']=='evaluation'];assert len(evals)==3
  processes.append(dict(case=case,mode=mode,repeat=rep,evaluation_ms=statistics.mean(w['total_http_ms'] for w in evals),evaluation_vector_ms=[w['total_http_ms'] for w in evals],cold_ms=[w['total_http_ms'] for w in s['workflows'] if w['phase']=='cold'],warmup_ms=[w['total_http_ms'] for w in s['workflows'] if w['phase']=='warmup'],summary=row['summary']))
  cat=read(s['catalog']);catalogs[case]=cat
  rr=defaultdict(dict)
  for item in s['request_role_counts']:rr[str(item['request_id'])][item['role']]=item['counts']
  for w in s['workflows']:
   for req in w['business_requests']:
    requests.append(dict(case=case,mode=mode,repeat=rep,phase=w['phase'],workflow=w['index'],operation=req['operation_id'],request_id=req['request_id'],http_ms=req['http_ms'],role_counts=rr.get(str(req['request_id']),{}),observed_pool_futures=req['post_response_drain'].get('observed_pool_futures')))
  mechanisms.append(dict(case=case,mode=mode,repeat=rep,mechanism=s['mechanism']))
  archive_refs.append(dict(cell=c['cell_id'],archive=row['archive'],release=row['release'],summary=row['summary']))
 rows=[]
 for case in plan['cases']:
  d=dict(case=case,modes={})
  for mode in plan['modes']:
   group=sorted([p for p in processes if p['case']==case and p['mode']==mode],key=lambda p:p['repeat']);assert [p['repeat'] for p in group]==[0,1,2]
   vals=[p['evaluation_ms'] for p in group];d['modes'][mode]=dict(mean_ms=statistics.mean(vals),process_means_ms=vals,min_ms=min(vals),max_ms=max(vals))
  off=d['modes']['off']['mean_ms'];d['base_vs_off_pct']=100*(d['modes']['base']['mean_ms']/off-1);d['adaptive_vs_off_pct']=100*(d['modes']['adaptive']['mean_ms']/off-1)
  d['paired_base_off']=[b/a for a,b in zip(d['modes']['off']['process_means_ms'],d['modes']['base']['process_means_ms'])];d['paired_adaptive_off']=[b/a for a,b in zip(d['modes']['off']['process_means_ms'],d['modes']['adaptive']['process_means_ms'])]
  names={'CostRollup','CostCollect'} if case.startswith('erpnext') else {'PermissionCheck','PermissionVisit'}
  cats=[w for w in catalogs[case]['walkers'] if w['walker'] in names];assert {w['walker'] for w in cats}==names
  d['business_catalog']=dict(walkers=sorted(names),static_templates=sum(len(w['blocks']) for w in cats),static_regions=sum(len(w['regions']) for w in cats),certified_recursive_helpers=sum(len(w['recursive_calls']) for w in cats),dynamic_count_not_measured_in_timing_run=True,per_walker=[dict(walker=w['walker'],static_templates=len(w['blocks']),static_regions=len(w['regions'])) for w in cats])
  rows.append(d)
 result=dict(index=ref(indexpath),plan=index['plan'],estimand=plan['primary'],rows=rows,processes=processes,archives=archive_refs,coverage=dict(accepted_cells=18,business_http=len(requests),workflow_count=sum(len(p['evaluation_vector_ms'])+len(p['cold_ms'])+len(p['warmup_ms']) for p in processes)),limits=['Jac declared semantic subsets, not whole Go/Frappe services','Three independent runtime processes per arm, same constructed fixture','Static compiler templates are not dynamic SQLBlock counts','PG restart is not OS page-cache eviction','Instrumentation included; postresponse drain excluded'])
 (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n');(out/'requests.json').write_text(json.dumps(requests,indent=2)+'\n');(out/'mechanisms.json').write_text(json.dumps(mechanisms,indent=2)+'\n');(out/'catalogs.json').write_text(json.dumps(catalogs,indent=2)+'\n');(out/'index-final.json').write_text(indexpath.read_text());(out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
 with (out/'performance.csv').open('w') as f:
  w=csv.writer(f);w.writerow(['case','Off_ms','Base_ms','Adaptive_ms','Base_vs_Off_pct','Adaptive_vs_Off_pct'])
  for d in rows:w.writerow([d['case']]+[d['modes'][m]['mean_ms'] for m in plan['modes']]+[d['base_vs_off_pct'],d['adaptive_vs_off_pct']])
 with (out/'processes.csv').open('w') as f:
  w=csv.writer(f);w.writerow(['case','mode','repeat','evaluation_workflow_mean_ms','eval0_ms','eval1_ms','eval2_ms'])
  for p in processes:w.writerow([p['case'],p['mode'],p['repeat'],p['evaluation_ms']]+p['evaluation_vector_ms'])
 with (out/'operation-performance.csv').open('w') as f:
  writer=csv.writer(f);writer.writerow(['case','operation','phase','mode','mean_ms','r0_ms','r1_ms','r2_ms','N_processes'])
  for case in plan['cases']:
   for op in sorted({r['operation'] for r in requests if r['case']==case}):
    for phase in ('cold','warmup','evaluation'):
     for mode in plan['modes']:
      values=[statistics.mean(r['http_ms'] for r in requests if r['case']==case and r['operation']==op and r['phase']==phase and r['mode']==mode and r['repeat']==rep) for rep in range(3)]
      writer.writerow([case,op,phase,mode,statistics.mean(values)]+values+[3])
 # One compact chart: process points retained rather than implying confidence intervals.
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 fig,axes=plt.subplots(1,2,figsize=(9,3.4))
 for ax,d in zip(axes,rows):
  means=[d['modes'][m]['mean_ms'] for m in plan['modes']];ax.bar(range(3),means,color=['#858585','#3585bd','#dd873a'],alpha=.8)
  for x,m in enumerate(plan['modes']):
   vals=d['modes'][m]['process_means_ms'];ax.scatter([x-.07,x,x+.07],vals,color='black',s=16,zorder=3)
  ax.set_xticks(range(3),['Off','TTG Base','TTG Adaptive']);ax.set_ylabel('ms / full workflow');ax.set_title('ERPNext cost rollup' if d['case'].startswith('erpnext') else 'OpenFGA fixed-model subset');ax.grid(axis='y',alpha=.2)
 fig.text(.5,.01,'3 processes per arm; bars = mean of process means; dots = all process means',ha='center',fontsize=9);fig.tight_layout(rect=(0,.04,1,1));fig.savefig(out/'e2e.pdf');fig.savefig(out/'e2e.png',dpi=160);plt.close(fig)
 (out/'manifest.json').write_text(json.dumps(dict(passed=True,source=ref(__file__),files=[ref(p) for p in sorted(out.iterdir()) if p.name!='manifest.json']),indent=2)+'\n')
 print((out/'performance.csv').read_text());print(json.dumps(result['coverage']))
if __name__=='__main__':run(*sys.argv[1:])
