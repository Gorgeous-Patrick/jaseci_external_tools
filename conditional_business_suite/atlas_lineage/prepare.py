"""Standard native adapter; preparation imports no Jac and opens no database."""
import json
import shutil
from pathlib import Path
from daytrader_visit_suite.prepare import Adapter as PhysicalAdapter, ref
from .fixtures import make_fixture, operations
from .oracle import reference, validate_fixture

HERE = Path(__file__).resolve().parent
APP = 'atlas_lineage'
SETUP = '''
import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"AtlasDataset": AtlasDataset, "AtlasProcess": AtlasProcess},
            {"AtlasProcessInput": AtlasProcessInput, "AtlasProcessOutput": AtlasProcessOutput,
             "SuiteEntry": SuiteEntry}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
'''


class Adapter(PhysicalAdapter):
    def __init__(self, app=APP, scale='larger', seed=42):
        if app != APP:
            raise ValueError(app)
        self.app, self.scale, self.seed = app, scale, seed
        self.fixture = make_fixture(scale, seed)
        self.operations = operations()

    def prepare_case(self, app, scale, seed, directory):
        assert (app, scale, seed) == (self.app, self.scale, self.seed)
        validated = validate_fixture(self.fixture)
        directory = Path(directory).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()):
            raise ValueError('Fresh directory required')
        (directory / 'server.jac').write_text((HERE / 'app/server.jac').read_text() + SETUP)
        for name in ('native_suite.py', 'assemble.py'):
            shutil.copyfile(HERE / 'app' / name, directory / name)
        dataset = directory / 'dataset'
        dataset.mkdir()
        path = dataset / 'fixture.json'
        path.write_text(json.dumps(self.fixture, indent=2) + '\n')
        (directory / 'expected.json').write_text(json.dumps(
            {op['op_id']: reference(self.fixture, op) for op in self.operations}, indent=2) + '\n')
        return dict(source_dir=str(directory), environment={'TTG_DATASET': str(dataset)},
            fixture_metadata=dict(self.fixture['metadata'], validated=validated, fixture=ref(path),
                catalog_helper_walkers=['AtlasLineageCollect'], variant='atlas-v2-output-unbounded-typed-edge-visits-v1',
                business_source=ref(HERE / 'app/server.jac'), oracle=ref(HERE / 'oracle.py'),
                provenance=ref(HERE / 'provenance.json')),
            operations=self.operations)

    def verify(self, client, context, phase):
        actual = client.one_report(client.walker('SuiteInspect', {'mapping': context['mapping']}, phase=phase))
        expected = {n['id']: dict(type=n['type'], fields=n['fields']) for n in self.fixture['nodes']}
        actor = str(context['root']).replace('-', '')
        assert actual['nodes'] == expected and actual['actor'] == actor
        assert actor in actual['root_ids']
        assert sorted((n['key'], n['type'], n['owner']) for n in actual['physical_nodes']) == sorted(
            (n['id'], n['type'], actor) for n in self.fixture['nodes'])
        expected_edges = [dict(e, fields=e.get('fields', {}), owner=actor, undirected=False)
                          for e in self.fixture['edges']]
        canonical = lambda rows: sorted(json.dumps(r, sort_keys=True) for r in rows)
        assert canonical(actual['edges']) == canonical(expected_edges), 'Full topology/relationship fields/owner changed'
        return dict(passed=True, phase=phase, nodes=len(expected), edges=len(expected_edges))

    def compare(self, client, operation, envelope, context=None):
        actual = client.one_report(envelope)
        expected = reference(self.fixture, operation)
        assert actual == expected, 'Atlas lineage node map or directed relation set differs'
        return dict(passed=True, entities=len(actual['guidEntityMap']), relations=len(actual['relations']))


def adapter(app=APP, scale='larger', seed=42):
    return Adapter(app, scale, seed)


def prepare_case(app=APP, scale='larger', seed=42, directory=None):
    return adapter(app, scale, seed).prepare_case(app, scale, seed, directory)
