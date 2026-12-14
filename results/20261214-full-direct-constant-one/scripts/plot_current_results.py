"""Update data using the paper's existing plot functions and visual styles."""
import argparse,csv,hashlib,importlib.util,inspect,json,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'evidence/2026-12-09-complete-benchmark'
MAIN=DATA/'ttg-complete-benchmark-20261209'
DIAG=DATA/'ttg-keycloak-base-diagnosis-20261209'
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def main(output, e2e_only=False):
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 e2e=load('paper_original_e2e',ROOT/'scripts/plot_e2e.py')
 output.mkdir(parents=True,exist_ok=True)
 labels=dict(e2e.CORE12)
 labels.update({'openmrs_concept_set/larger':'OpenMRS (1,533 nodes)','keycloak_attribute_inheritance/larger':'Keycloak','erpnext_cost_rollup/larger':'ERPNext','openfga_check/larger':'OpenFGA'})
 labels.update(json.loads((ROOT/'evidence/current-case-labels.json').read_text()))
 with (ROOT/'evidence/e2e-workflows.csv').open() as f: rows=list(csv.DictReader(f))
 by={(r['case_id'],r['mode']):r for r in rows}
 assert len(rows)==len(by)==len(labels)*3 and {r['case_id'] for r in rows}==set(labels)
 records=[]
 for case,label in labels.items():
  for mode,name,_ in e2e.MODES:
   r=by[case,name]
   records.append(dict(case_id=case,application=label,mode=name,**{k:float(r[k]) for k in ['mean_ms','min_process_mean_ms','max_process_mean_ms']}))
 # The original plot is unchanged: absolute milliseconds, vertical bars,
 # original palette, three-process min/max whiskers and label placement.
 for ext in ['pdf','png','svg']:e2e.plot(records,output/('e2e-workflows.'+ext))
 if e2e_only:
  print(json.dumps(dict(passed=True,cases=len(labels),scope='E2E only; existing paper style',output=str(output))))
  return
 access=load('paper_original_access',ROOT/'scripts/plot_access_fusion.py')
 prediction=load('paper_original_prediction',ROOT/'scripts/plot_recursive_predictions.py')
 with (ROOT/'evidence/current-access-fusion.csv').open() as f: count=list(csv.DictReader(f))
 cb={r['case']:r for r in count};assert len(count)==len(labels) and set(cb)==set(labels)
 # Update data field/legend semantics only; original geometry and palette.
 access.SERIES=[('native_accesses','Native accesses','#48677e'),('intra_effective_units','Within-call groups + singletons','#78a89a'),('dynamic_effective_units','Dynamic blocks + singletons','#bd602f')]
 with tempfile.TemporaryDirectory(prefix='ttg-original-style-') as tmp:
  tmp=Path(tmp);table=tmp/'counts.csv';lp=tmp/'labels.csv'
  with table.open('w') as f:
   w=csv.DictWriter(f,fieldnames=['case']+[x[0] for x in access.SERIES]);w.writeheader()
   for case in labels:
    r=cb[case];assert int(r['intra_unknown_accesses'])==int(r['dynamic_unknown_accesses'])==0
    w.writerow(dict(case=case,**{k:r[k] for k,_,_ in access.SERIES}))
  with lp.open('w') as f:
   w=csv.writer(f);w.writerow(['case','label']);w.writerows(labels.items())
  # Same original count plot; only prevent text collisions for 16 labels.
  count_src=inspect.getsource(access.plot)
  count_src=count_src.replace('    for index, (column, name, color) in enumerate(SERIES):', '    all_labels = []\n    for index, (column, name, color) in enumerate(SERIES):')
  count_src=count_src.replace('        # Leave a small gap', '        all_labels.extend(labels_on_bars)\n        # Leave a small gap')
  collision='''    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    placed = []
    for label in sorted(all_labels, key=lambda item: item.xy[1]):
        bounds = label.get_window_extent(renderer).expanded(1.08, 1.18)
        for prior in sorted(placed, key=lambda box: box.y1):
            if bounds.overlaps(prior):
                shift = prior.y1 - bounds.y0 + 1
                label.set_y(label.get_position()[1] + shift * 72 / fig.dpi)
                bounds = bounds.translated(0, shift)
        placed.append(bounds)
'''
  count_src=count_src.replace('    output.parent.mkdir',collision+'    output.parent.mkdir')
  count_ns=dict(access.__dict__);exec(compile(count_src,str(ROOT/'scripts/plot_access_fusion.py'),'exec'),count_ns)
  for ext in ['pdf','png','svg']:count_ns['plot'](table,lp,output/('access-fusion.'+ext))
 # Reuse the exact old aggregate plot body; only data-key and metric-label
 # literals change because the new diagnostic measures counts, not probability.
 src=inspect.getsource(prediction.plot_aggregate)
 src=src.replace('"brier"','"mse"').replace('"constant_one_brier"','"constant1_mse"').replace('Brier score (lower is better)','Count MSE (lower is better)')
 namespace=dict(prediction.__dict__);exec(compile(src,str(ROOT/'scripts/plot_recursive_predictions.py'),'exec'),namespace)
 raw=list(csv.DictReader((ROOT/'evidence/current-count-prediction-summary.csv').open()))
 names={'openmrs_concept_set':'OpenMRS\nlarger','keycloak_attribute_inheritance':'Keycloak\nlarger','openfga_check':'OpenFGA\nlarger','dspace_admin_inheritance':'DSpace\nlarger'}
 rows=[dict(label=names[r['app']],mse=float(r['count_mse']),constant1_mse=float(r['constant1_mse'])) for r in raw]
 assert len(rows)==4
 namespace['plot_aggregate'](rows,output/'recursive-call-prediction.pdf')
 namespace['plot_aggregate'](rows,output/'recursive-call-prediction.svg')
 namespace['plot_aggregate'](rows,output/'recursive-call-prediction.png')
 print(json.dumps(dict(passed=True,cases=len(labels),style='original paper plot functions; data/metric labels only',output=str(output))))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,default=ROOT/'figures');p.add_argument('--e2e-only',action='store_true');args=p.parse_args();main(args.output_dir,args.e2e_only)
