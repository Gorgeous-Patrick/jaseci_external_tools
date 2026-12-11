from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
for p in (ROOT,ROOT/'reproduction/ttg-cost-model-accuracy-20261203/execution',ROOT/'jaseci_external_tools'):
 sys.path.insert(0,str(p))
from adapters import Prepared,ref
CASES=['erpnext_cost_rollup/larger','openfga_check/larger','openmrs_concept_set/larger','keycloak_attribute_inheritance/larger']
def prepare(case_id,directory,seed=42,state_store=None):
 if case_id in ('jdrive255','daytrader/holdings100'):
  import importlib.util
  path=ROOT/'reproduction/ttg-conditional-ablation-remaining-20261206/suite_adapters.py'
  spec=importlib.util.spec_from_file_location('_dec6_remaining_adapter',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  return module.prepare(case_id,directory,seed,state_store)
 if case_id.startswith('deep/'):
  from adapters import prepare as existing_prepare
  return existing_prepare(case_id,directory,seed,state_store=state_store)
 assert case_id in CASES and seed==42
 app,scale=case_id.split('/')
 module=__import__('conditional_business_suite.'+app+'.prepare',fromlist=['adapter']);bound=module.adapter(app,scale,seed)
 raw=bound.prepare_case(app,scale,seed,directory)
 return Prepared(dict(case_id=case_id,family=app,scale=scale,classification='candidate_semantic_port'),Path(raw['source_dir']),raw['environment'],raw['fixture_metadata'],raw['operations'],bound.setup,bound.verify,lambda client,op,envelope,context:bound.compare(client,op,envelope,context))
