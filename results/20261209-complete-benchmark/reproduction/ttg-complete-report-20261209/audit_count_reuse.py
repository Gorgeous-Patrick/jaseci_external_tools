"""Reuse historical dynamic observations only with exact current input/catalog identity."""
import csv,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'project-notes/measurements/ttg-complete-experiment-20261207/count-delivery-v1'
def ref(p):
 p=Path(p);return dict(path=str(p.resolve()),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def read(r):
 assert ref(r['path'])['sha256']==r['sha256'];return json.loads(Path(r['path']).read_text())
def main(performance,output):
 perf=json.loads(Path(performance).read_text());old=json.loads((OLD/'evidence-index.json').read_text())
 csvrows={r['case_id']:r for r in csv.DictReader((OLD/'dynamic-counts.csv').open())}
 rows=[];proofs=[]
 for row in old['rows']:
  case=row['case_id']
  if not (case.startswith('deep/') or case in ('jdrive255','daytrader/holdings100')):continue
  additive=None
  if case=='jdrive255':
   additive=read(row['refs']['receipt']);assert additive['passed'] and additive['fixture_and_operation_pair_match']
   sr=additive['base_summary_ref'];cr=additive['catalog_ref']
  else:sr=row['original_summary'];cr=row['refs']['catalog']
  historical=read(sr);catalog=read(cr);wf=historical['workflow']
  assert historical['native_and_physical_oracles_passed'] and wf['correctness_passed']
  if additive is None:assert historical['passed'] and wf['complete']
  selected=[p for p in perf['processes'] if p['case']==case and p['mode']=='base']
  assert sorted(p['repeat'] for p in selected)==[0,1,2]
  current_refs=[]
  for process in selected:
   s=read(process['summary']);current=read(s['catalog']);source=s['source'];app=Path(source['source_dir'])
   assert s['passed'] and s['native_and_physical_oracles_passed']
   fixture=app/'dataset/fixture.json'
   assert ref(fixture)['sha256']==wf['fixture_sha256']
   operations=[dict(operation_id=f'{case}::op-{i:02d}',source_op_id=o.get('op_id'),ordinal=i,walker=o['walker'],body=o.get('body',{}),target_key=o.get('target_key')) for i,o in enumerate(source['operations'])]
   fingerprint=hashlib.sha256(json.dumps(dict(case_id=case,fixture_sha256=wf['fixture_sha256'],operations=operations),sort_keys=True,separators=(',',':')).encode()).hexdigest()
   assert fingerprint==wf['input_fingerprint'],case
   for old_source in wf['business_source_refs']:
    assert ref(app/Path(old_source['path']).name)['sha256']==old_source['sha256']
   project=lambda c:{w['walker']:dict(catalog_sha256=w['catalog_sha256'],descriptors=[b['descriptor'] for b in w['blocks']],regions=w['regions'],recursive_calls=w['recursive_calls']) for w in c['walkers'] if w['walker_role']=='business_entry'}
   assert project(catalog)==project(current),case
   current_refs.append(dict(summary=process['summary'],catalog=s['catalog'],fixture=ref(fixture)))
  result=dict(csvrows[case]);result['reuse_status']='historical_dynamic_capture_current_input_source_catalog_compatible';rows.append(result)
  proofs.append(dict(case=case,historical_summary=sr,historical_catalog=cr,historical_mapping=row['refs'],current=current_refs,
   fixture_sha256=wf['fixture_sha256'],input_fingerprint=wf['input_fingerprint'],business_source_bytes_equal=True,catalog_descriptors_and_hashes_equal=True,
   historical_controller_failure_preserved=additive.get('historical_failure') if additive else None,
   scope='Reuse actual historical native Access and demand-linked dynamic groups. Not a new count capture, not a static catalog count, not proof of byte-identical whole runtime. Current performance observations remain separate.'))
 assert len(rows)==12
 output=Path(output);output.mkdir(parents=True,exist_ok=False)
 (output/'reuse.json').write_text(json.dumps(dict(passed=True,rows=rows,proofs=proofs),indent=2))
 (output/'manifest.json').write_text(json.dumps(dict(source=ref(__file__),performance=ref(performance),historical_inventory=ref(OLD/'evidence-index.json'),historical_counts=ref(OLD/'dynamic-counts.csv'),files=[ref(output/'reuse.json')]),indent=2))
 print(json.dumps(dict(passed=True,cases=len(rows),output=str(output))))
if __name__=='__main__':main(*sys.argv[1:])
