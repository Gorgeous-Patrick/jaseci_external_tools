"""Standard native suite adapter; fixture and oracle are independent of mode."""
import json, math, shutil
from pathlib import Path
from daytrader_visit_suite.prepare import Adapter as PhysicalAdapter, ref
from .fixtures import make_fixture, operations
from .oracle import reference, validate_fixture
HERE=Path(__file__).resolve().parent
APP='openfga_check'
SETUP='\nimport from native_suite { import_graph, inspect_graph }\nwalker SuiteRoot { can identify with Root entry { report jid(here); } }\nwalker SuiteImport {\n has roots: dict;\n can load with Root entry {\n  if [-->] { raise ValueError("Fixture root is not empty"); }\n  report import_graph({"PermissionObject": PermissionObject, "DirectGrant": DirectGrant, "UsersetTuple": UsersetTuple}, {"HasGrant": HasGrant, "HasUserset": HasUserset, "TupleTarget": TupleTarget, "SuiteEntry": SuiteEntry}, self.roots);\n }\n}\nwalker SuiteInspect { has mapping: dict; can inspect with Root entry { report inspect_graph(self.mapping); } }\n'
class Adapter(PhysicalAdapter):
 def __init__(self,app=APP,scale='larger',seed=42):
  assert app==APP
  self.app,self.scale,self.seed=app,scale,seed
  self.fixture=make_fixture(scale,seed); self.operations=operations()
 def prepare_case(self,app,scale,seed,directory):
  assert (app,scale,seed)==(self.app,self.scale,self.seed)
  validated=validate_fixture(self.fixture)
  directory=Path(directory).resolve();directory.mkdir(parents=True,exist_ok=True)
  assert not any(directory.iterdir())
  (directory/'server.jac').write_text((HERE/'app/server.jac').read_text()+SETUP)
  shutil.copyfile(HERE/'app/native_suite.py',directory/'native_suite.py')
  dataset=directory/'dataset';dataset.mkdir()
  path=dataset/'fixture.json';path.write_text(json.dumps(self.fixture,indent=2)+'\n')
  (directory/'expected.json').write_text(json.dumps({o['op_id']:reference(self.fixture,o) for o in self.operations},indent=2)+'\n')
  return dict(source_dir=str(directory),environment={'TTG_DATASET':str(dataset)},
   fixture_metadata=dict(self.fixture['metadata'],validated=validated,fixture=ref(path),catalog_helper_walkers=['PermissionVisit'],variant='visit-assemble-v2',
    business_source=ref(HERE/'app/server.jac'),oracle=ref(HERE/'oracle.py'),provenance=ref(HERE/'provenance.json')),
   operations=self.operations)
 def compare(self,client,operation,envelope,context=None):
  actual=client.one_report(envelope);expected=reference(self.fixture,operation)
  assert set(actual)==set(expected), (actual,expected)
  for key in expected:
   if type(expected[key]) is float:
    assert math.isclose(actual[key],expected[key],rel_tol=1e-12,abs_tol=1e-9),(actual,expected)
   else: assert type(actual[key]) is type(expected[key]) and actual[key]==expected[key],(actual,expected)
  return dict(passed=True)
def adapter(app=APP,scale='larger',seed=42):return Adapter(app,scale,seed)
def prepare_case(app=APP,scale='larger',seed=42,directory=None):return adapter(app,scale,seed).prepare_case(app,scale,seed,directory)
