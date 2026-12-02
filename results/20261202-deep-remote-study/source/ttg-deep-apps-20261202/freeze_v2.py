"""Immutable source, twenty deterministic fixtures/oracles and expected depth."""
from pathlib import Path
import hashlib
import importlib.util
import json
import shutil
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
from deep_visit_suite import catalog,make_fixture,operations,reference,validate_fixture
SUITE=ROOT/'jaseci_external_tools/deep_visit_suite'
OWN=ROOT/'reproduction/ttg-deep-apps-20261202'
E=ROOT/'project-notes/measurements/ttg-deep-apps-20261202'

def ref(p):return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def write(p,value):p.write_text(json.dumps(value,indent=2)+'\n')

checks=json.loads((E/'check-v2.json').read_text());assert checks['passed']
assert 'Ran 8 tests' in (E/'pure-v2.log').read_text() and (E/'pure-v2.log').read_text().rstrip().endswith('OK')
checkpoint=E/'checkpoint-v2';checkpoint.mkdir(exist_ok=False)
sources=checkpoint/'source';sources.mkdir()
paths=list(SUITE.glob('*.py'))+[SUITE/'CONTRACT.md']+list(SUITE.glob('apps/*/server.jac'))+list(OWN.glob('*.py'))
source_rows=[]
for p in sorted(paths):
 relative=p.relative_to(ROOT);q=sources/relative;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,q)
 source_rows.append(dict(original=ref(p),copy=ref(q)))
spec=importlib.util.spec_from_file_location('deep_offline_source_writer',OWN/'write_apps.py')
writer=importlib.util.module_from_spec(spec);spec.loader.exec_module(writer)
fixtures=checkpoint/'fixtures';fixtures.mkdir();rows=[]
for c in catalog():
 app=c['app'];assert (SUITE/'apps'/app/'server.jac').read_text()==writer.source(app,{k:v for k,v in c.items()if k!='app'})
 for scale in ('moderate','larger'):
  f=make_fixture(app,scale,42);evidence=validate_fixture(f)
  p=fixtures/(app+'-'+scale+'.json');write(p,f)
  expected=fixtures/(app+'-'+scale+'-expected.json')
  write(expected,[dict(operation=op,report=reference(f,op))for op in operations(app)])
  rows.append(dict(app=app,scale=scale,seed=42,fixture=ref(p),expected=ref(expected),
    metadata=f['metadata'],depth=evidence,business_HTTP=3,
    native_status='pending; retain unsupported/failure/zero-activation/slow outcomes'))
write(checkpoint/'catalog.json',dict(apps=catalog(),cases=rows,selection='Fixed ten; no timing-based selection',sizes='Proposed moderate/larger; native correctness/capacity precedes timing freeze'))
manifest=dict(passed=True,kind='Deep10 source/oracle checkpoint, not native/timing acceptance',
 catalog=ref(checkpoint/'catalog.json'),sources=source_rows,case_count=len(rows),app_count=10,
 source_checks=ref(E/'check-v2.json'),pure_checks=ref(E/'pure-v2.log'),
 source_check_logs=[ref(Path(r['log']))for r in checks['checks']],
 preserved_initial_check=ref(E/'check-v1.json'),runtime_manifest=checks['runtime_manifest'],
 previous_checkpoint=ref(E/'checkpoint-v1/manifest.json'),delta='Inspection+verification only: authenticated root attachment, all physical domain nodes, direction and owner checks; fake-store positive/negative tests. All Jac business sources and fixtures/oracles unchanged.',runtime_or_existing_app_suite_edits=False,DB_jobs=0,native_depth_evidence='pending t3 actual native report; fixtures contain expectation only',
 API='from deep_visit_suite import adapter; a=adapter(app,scale,42); a.prepare_case(app,scale,42,directory); a.setup(client); a.operations; a.reference(op); a.compare(client,op,envelope); a.verify(client,context,phase)')
write(checkpoint/'manifest.json',manifest)
print(json.dumps(dict(manifest=ref(checkpoint/'manifest.json'),catalog=manifest['catalog'])))
