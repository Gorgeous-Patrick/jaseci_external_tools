"""Thin source-only adapters for the remaining Dec6 stage.

No Jac/runtime imports occur in this module. It delegates fixture creation,
strict state checks and business comparison to the already-owned app suites.
The root binds the case list and cell counts after the Deep stage stops.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EXEC = ROOT / 'reproduction/ttg-cost-model-accuracy-20261203/execution'
EXTERNAL = ROOT / 'jaseci_external_tools'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(EXEC))
from adapters import Prepared, ref
sys.path.insert(0, str(EXTERNAL))


def registry():
    return ['jdrive255', 'daytrader/holdings100'] + [
        'conditional-business/ofbiz_manufacturing_bom',
        'conditional-business/odoo_phantom_bom',
        'conditional-business/openmrs_concept_set',
        'conditional-business/keycloak_attribute_inheritance',
        'conditional-business/keycloak_composite_roles']


def linked_list_registry():
    return ['conditional-list/p99', 'conditional-list/p90']


def _deep(case_id, directory, seed):
    from deep_visit_suite import adapter
    _, app, scale = case_id.split('/')
    bound = adapter(app, scale, seed)
    value = bound.prepare_case(app, scale, seed, directory)
    meta = dict(value['fixture_metadata'], family='deep',
                fixture=ref(Path(directory)/'dataset/fixture.json'),
                expected=ref(Path(directory)/'expected.json'),
                source=ref(Path(directory)/'server.jac'),
                native_seed=ref(Path(directory)/'native_seed.py'))
    context = bound.setup
    def setup(client):
        result = context(client)
        result.pop('token', None)
        return result
    return Prepared(dict(case_id=case_id, family='deep', app=app, scale=scale),
        Path(directory), value['environment'], meta, value['operations'], setup,
        bound.verify, lambda client, op, envelope, ctx: bound.compare(client,op,envelope))


def _daytrader(case_id, directory, seed):
    from daytrader_visit_suite import adapter
    _, scale = case_id.split('/', 1)
    bound = adapter('daytrader', scale, seed)
    value = bound.prepare_case('daytrader', scale, seed, directory)
    return Prepared(dict(case_id=case_id,family='daytrader',scale=scale),Path(directory),
        value['environment'],value['fixture_metadata'],value['operations'],
        bound.setup,bound.verify,
        lambda client,op,envelope,ctx:bound.compare(client,op,envelope))


def _conditional_list(case_id, directory, seed):
    from conditional_list_suite import Adapter
    scale = case_id.rsplit('/',1)[1]
    bound = Adapter(scale,seed)
    value = bound.prepare_case('conditional-list',scale,seed,directory)
    return Prepared(dict(case_id=case_id,family='conditional-list',scale=scale),Path(directory),
        value['environment'],value['fixture_metadata'],value['operations'],
        bound.setup,bound.verify,
        lambda client,op,envelope,ctx:bound.compare(client,op,envelope))


def _business(case_id, directory, seed):
    _, app = case_id.split('/',1)
    module = __import__(f'conditional_business_suite.{app}.prepare', fromlist=['adapter'])
    bound = module.adapter(app,'moderate',seed)
    value = bound.prepare_case(app,'moderate',seed,directory)
    return Prepared(dict(case_id=case_id,family='conditional-business',app=app,scale='moderate'),
        Path(directory),value['environment'],value['fixture_metadata'],value['operations'],
        bound.setup,bound.verify,
        lambda client,op,envelope,ctx:bound.compare(client,op,envelope,ctx))


def _jdrive(case_id, directory, seed):
    from adapters import prepare as prior_prepare
    case = 'jdrive255'
    value = prior_prepare(case,directory,seed=seed)
    value.case = dict(case_id=case_id,family='jdrive',scale='255')
    return value


def prepare(case_id, directory, seed=42, state_store=None):
    directory=Path(directory).resolve()
    assert not directory.exists(), 'Fresh stage-owned source directory required'
    if case_id.startswith('deep/'):
        return _deep(case_id,directory,seed)
    if case_id.startswith('daytrader/'):
        return _daytrader(case_id,directory,seed)
    if case_id.startswith('conditional-list/'):
        return _conditional_list(case_id,directory,seed)
    if case_id.startswith('conditional-business/'):
        return _business(case_id,directory,seed)
    if case_id == 'jdrive255':
        return _jdrive(case_id,directory,seed)
    raise ValueError('Undeclared remaining-stage case: '+case_id)
