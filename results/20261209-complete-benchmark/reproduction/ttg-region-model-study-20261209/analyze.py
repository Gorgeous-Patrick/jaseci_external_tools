"""Stopped-only nine-process diagnostic export, preserving unknown cohorts."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from normalize import normalize
ROOT=Path(__file__).resolve().parents[2]

def ref(p):
 p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def read(r):
 p=Path(r['path']);assert ref(p)['sha256']==r['sha256'];return json.loads(p.read_text())
def run(index_path,output):
 index_path=Path(index_path);index=json.loads(index_path.read_text())
 assert index['passed'] and index['source_after_passed'] and not index['cleanup_errors'] and index['guard_error'] is None
 assert index['stopped']['after']['pg_status']==3 and not index['stopped']['after']['pidfile_exists']
 plan=read(index['plan']);assert len(index['rows'])==len(plan['cells'])==9
 rows=[];coverage=[]
 for item in index['rows']:
  summary=read(item['summary']);assert summary['passed'] and summary['native_and_physical_oracles_passed']
  metadata={r['request_id']:dict(phase=w['phase'],operation=r['operation_id']) for w in summary['workflows'] for r in w['business_requests']}
  ledger=read(summary['prediction_capture']);case=summary['cell']['case_id'];app=case.split('/')[0]
  selected=normalize(ledger,metadata,summary['prediction_capture']['sha256'],app,case)
  rows.extend(selected)
  coverage.append(dict(case=case,repeat=summary['cell']['repeat'],pid=ledger['pid'],requests=len(metadata),
   requests_with_native_labels=len({r['request_id'] for r in selected}),native_rows=len(selected),
   requests_without_native_labels=sorted(set(metadata)-{r['request_id'] for r in selected}),
   summary=item['summary'],ledger=summary['prediction_capture']))
 output=Path(output);output.mkdir(parents=True,exist_ok=False)
 data=dict(schema_version=1,index=ref(index_path),observations=rows,coverage=coverage,
  inference='Only actual forecasts before native activation. Root/preforecast activations retained as unscored; this is a conservative coefficient cohort, not every SQL frontier expectation.')
 (output/'observations.json').write_text(json.dumps(data,separators=(',',':'),allow_nan=False))
 spec=importlib.util.spec_from_file_location('prediction_build',ROOT/'reproduction/ttg-prediction-analysis/build.py');b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
 scores,depths,bins,processes=b.aggregate(b.validate(rows))
 (output/'summary.json').write_text(json.dumps(dict(scores=scores,processes=processes,coverage=coverage),indent=2))
 for name,table in [('score-summary',scores),('process-summary',processes)]:
  if table:b.csv_out(output/(name+'.csv'),table,list(table[0]))
 (output/'manifest.json').write_text(json.dumps(dict(passed=True,index=ref(index_path),source=ref(__file__),files=[ref(p) for p in sorted(output.iterdir())]),indent=2))
 print(json.dumps(dict(passed=True,processes=len(coverage),observations=len(rows),output=str(output))))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('index');p.add_argument('output');a=p.parse_args();run(a.index,a.output)
