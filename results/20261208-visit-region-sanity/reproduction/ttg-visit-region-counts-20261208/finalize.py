"""Post-stop actual dynamic counts; retain original capped registry separately."""
import csv,hashlib,importlib.util,json,sys
from collections import Counter
from pathlib import Path
import analyze_bind_entries as entries
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def ref(p):
 p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def read(r):
 assert ref(r['path'])==r;return json.loads(Path(r['path']).read_text())
def write(p,d):
 with Path(p).open('x') as f:json.dump(d,f,indent=2);f.write('\n')
 return ref(p)
def run(indexpath,out):
 ip=Path(indexpath);idx=json.loads(ip.read_text());assert idx['passed'] and idx['source_after_passed'] and not idx['cleanup_errors'] and idx['guard_error'] is None
 assert idx['final_status']['pg_status']==3 and not idx['final_status']['pidfile_exists'] and idx['tunnel_exit']==0
 assert len(idx['rows'])==4
 out=Path(out);out.mkdir(parents=True,exist_ok=False)
 spec=importlib.util.spec_from_file_location('strict_intra',ROOT/'reproduction/ttg-complete-report-20261207/infer_intra_dynamic.py');intra=importlib.util.module_from_spec(spec);spec.loader.exec_module(intra)
 result=[];docs={}
 for cell in idx['rows']:
  s=read(cell['summary']);assert s['passed'];ctl=s['workflow'];assert ctl['complete']
  raw=read(ctl['raw_capture_ref']);assert raw['dropped']==0 and raw['bind_attempt_capture_passed']
  acc=[e for e in raw['events'] if e['kind']=='native_access' and e.get('workflow_id')==ctl['workflow_id']]
  assert acc and all(a['status']=='returned' for a in acc)
  docs[(cell['case_id'],cell['policy_mode'])]=(cell,s,raw,acc)
 for case in sorted({x[0] for x in docs}):
  oc,os,ow,oa=docs[(case,'off')];bc,bs,bw,ba=docs[(case,'base')]
  catref=bs['compiled_catalog'];catalog=read(catref);wid=bs['workflow']['workflow_id']
  d=entries.derive(bw,catalog,catalog_ref=catref,source_ref=catalog['source_ref'],workflow_id=wid)
  wf=dict(workflow_id=wid,complete=True,native_capture_complete=True,block_capture_complete=True,block_evidence_basis='complete passive bind stream + exact native demand/compiler proofs; registry unchanged')
  ir=intra.derive(wf,ba,d['groups'],d['templates'],d['member_proofs'])
  name=case.replace('/','-')
  dr=write(out/(name+'-entries.json'),d);itr=write(out/(name+'-intra.json'),ir)
  vector=lambda rows:[(a['operation_id'],a['read_site_id'],a['status']) for a in rows]
  same=vector(oa)==vector(ba)
  row=dict(case=case,off_native_accesses=len(oa),base_native_accesses=len(ba),off_base_read_sequence_equal=same,dynamic_sqlblocks=len(d['groups']) if not d['unknowns'] else None,dynamic_sqlblock_unknowns=d['unknowns'],uncovered_accesses=len(d['uncovered_access_ids']),intra_groups=ir['intra_groups'],intra_singletons=ir['intra_uncovered_accesses'],intra_unknown_accesses=ir['intra_unknown_accesses'],intra_effective_units=ir['intra_effective_units'],inter_effective_units=(len(d['groups'])+len(d['uncovered_access_ids']) if not d['unknowns'] else None),operation_counts_off=dict(Counter(a['operation_id'] for a in oa)),operation_counts_base=dict(Counter(a['operation_id'] for a in ba)),refs=dict(off_summary=oc['summary'],base_summary=bc['summary'],entries=dr,intra=itr),evidence='Dynamic native executions plus compiler-source proofs; includes singleton fallback. Not a static template count or measured intraprocedural SQL runtime.')
  result.append(row)
 write(out/'counts.json',dict(passed=True,index=ref(ip),rows=result,scope='One separate full workflow per case/mode; uninstrumented performance measured separately; Off registry absence is not zero blocks.'))
 fields=['case','off_native_accesses','base_native_accesses','off_base_read_sequence_equal','intra_groups','intra_singletons','intra_unknown_accesses','intra_effective_units','dynamic_sqlblocks','uncovered_accesses','inter_effective_units']
 with (out/'counts.csv').open('x') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(result)
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 fig,axes=plt.subplots(1,2,figsize=(10,3.8))
 for ax,r in zip(axes,result):
  vals=[r['off_native_accesses'],r['intra_effective_units'],r['inter_effective_units']]
  peak=max(v for v in vals if v is not None)
  colors=['#888888','#3585bd','#dd873a']
  for x,v in enumerate(vals):
   if v is None:ax.text(x,peak*.1,'Unknown',ha='center')
   else:
    fallback=0 if x==0 else (r['intra_singletons'] if x==1 else r['uncovered_accesses'])
    ax.bar(x,v-fallback,color=colors[x])
    if fallback:ax.bar(x,fallback,bottom=v-fallback,color='#eeeeee',edgecolor=colors[x],hatch='///')
    ax.text(x,v+peak*.02,str(v),ha='center')
  ax.set_xticks([0,1,2],['Native\nAccess','Strict intra\nunits','Inter block\nunits']);ax.set_ylim(0,peak*1.25);ax.set_ylabel('Dynamic units / full workflow');ax.set_title('ERPNext' if r['case'].startswith('erp') else 'OpenFGA')
  ax.text(.5,.94,f"{r['dynamic_sqlblocks']} proven blocks + {r['uncovered_accesses']} singleton fallbacks",transform=ax.transAxes,ha='center',fontsize=9)
 fig.text(.5,.01,'Hatched = uncovered singleton reads. Intra is a conservative observed partition, not a timed alternative.',ha='center',fontsize=9);fig.tight_layout(rect=(0,.05,1,1));fig.savefig(out/'dynamic-counts.pdf');fig.savefig(out/'dynamic-counts.png',dpi=170);plt.close(fig)
 write(out/'manifest.json',dict(passed=True,source=ref(__file__),files=[ref(p) for p in sorted(out.iterdir())]))
 print((out/'counts.csv').read_text())
if __name__=='__main__':run(*sys.argv[1:])
