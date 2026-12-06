"""Unchanged Deep business/fixture/oracle; no configuration or runtime imports."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'reproduction/ttg-cost-model-accuracy-20261203/execution'))
from adapters import Prepared, ref
sys.path.insert(0, str(ROOT / 'jaseci_external_tools'))
from deep_visit_suite import adapter
from deep_visit_suite.catalog import catalog


def registry():
    result = [f"deep/{row['app']}/larger" for row in catalog()]
    assert len(result) == len(set(result)) == 10
    return result


def prepare(case_id, directory, seed=42, state_store=None):
    assert case_id in registry() and seed == 42
    _, app, scale = case_id.split('/')
    directory = Path(directory).resolve()
    assert not directory.exists()
    bound = adapter(app, scale, seed)
    p = bound.prepare_case(app, scale, seed, directory)
    metadata = dict(p['fixture_metadata'], family='deep',
                    fixture=ref(directory / 'dataset/fixture.json'),
                    expected=ref(directory / 'expected.json'),
                    source=ref(directory / 'server.jac'),
                    native_seed=ref(directory / 'native_seed.py'))

    def setup(client):
        context = bound.setup(client)
        context.pop('token', None)
        return context

    return Prepared(dict(case_id=case_id, family='deep', app=app, scale=scale),
                    directory, p['environment'], metadata, p['operations'],
                    setup, bound.verify,
                    lambda client, op, envelope, context: bound.compare(client, op, envelope))
