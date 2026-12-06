"""Source-only original-versus-visit Keycloak attribute trial adapters."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
EXTERNAL=ROOT/'jaseci_external_tools'
EXEC=ROOT/'reproduction/ttg-cost-model-accuracy-20261203/execution'
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(EXEC))
from adapters import Prepared,ref
sys.path.insert(0,str(EXTERNAL))

CASES=('keycloak_attribute_inheritance','keycloak_attribute_visit')

def registry():
    return [f'keycloak-attributes/{variant}/moderate' for variant in ('original','visit')]

def prepare(case_id,directory,seed=42,state_store=None):
    if seed!=42: raise ValueError('Frozen fixture seed is 42')
    family,variant,scale=case_id.split('/')
    if family!='keycloak-attributes' or variant not in ('original','visit') or scale!='moderate':
        raise ValueError('Undeclared visit trial case: '+case_id)
    app='keycloak_attribute_inheritance' if variant=='original' else 'keycloak_attribute_visit'
    module=__import__(f'conditional_business_suite.{app}.prepare',fromlist=['adapter'])
    bound=module.adapter(app,'moderate',seed)
    value=bound.prepare_case(app,'moderate',seed,directory)
    metadata=dict(value['fixture_metadata'],variant=variant)
    extra=['AttributeRead']
    if variant=='visit': extra.append('_GroupValues')
    metadata['catalog_extra_walkers']=extra
    metadata['source_refs']=[ref(Path(value['source_dir'])/'server.jac')]
    return Prepared(dict(case_id=case_id,family='keycloak-attributes',variant=variant,
                         scale='moderate',app=app),Path(value['source_dir']),
        value['environment'],metadata,value['operations'],bound.setup,bound.verify,
        lambda client,op,envelope,context:bound.compare(client,op,envelope,context))
