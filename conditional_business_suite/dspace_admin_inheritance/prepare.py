"""Standard native adapter; setup and read-only state verification are excluded."""
import json
from pathlib import Path
import shutil
from daytrader_visit_suite.prepare import Adapter as PhysicalAdapter, ref
from .fixtures import make_fixture, operations
from .oracle import reference, validate_fixture

HERE = Path(__file__).resolve().parent
APP = 'dspace_admin_inheritance'
SETUP = '''
import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"AdminBatch": AdminBatch, "Community": Community, "AdminPolicy": AdminPolicy},
            {"ChecksCommunity": ChecksCommunity, "HasPolicy": HasPolicy,
             "ParentCommunity": ParentCommunity, "SuiteEntry": SuiteEntry}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
'''


class Adapter(PhysicalAdapter):
    def __init__(self, app=APP, scale='larger', seed=42):
        assert app == APP
        self.app, self.scale, self.seed = app, scale, seed
        self.fixture, self.operations = make_fixture(scale, seed), operations()

    def prepare_case(self, app, scale, seed, directory):
        assert (app, scale, seed) == (self.app, self.scale, self.seed)
        shape = validate_fixture(self.fixture)
        directory = Path(directory).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        assert not any(directory.iterdir())
        (directory / 'server.jac').write_text((HERE / 'app/server.jac').read_text() + SETUP)
        shutil.copyfile(HERE / 'app/native_suite.py', directory / 'native_suite.py')
        dataset = directory / 'dataset'
        dataset.mkdir()
        path = dataset / 'fixture.json'
        path.write_text(json.dumps(self.fixture, indent=2) + '\n')
        (directory / 'expected.json').write_text(json.dumps(
            {op['op_id']: reference(self.fixture, op) for op in self.operations}, indent=2) + '\n')
        return dict(source_dir=str(directory), environment={'TTG_DATASET': str(dataset)},
            fixture_metadata=dict(self.fixture['metadata'], validated=shape, fixture=ref(path),
                catalog_helper_walkers=['CommunityAdminVisit'], variant='dspace-readonly-single-parent-admin-visit-date-flags-v2',
                business_source=ref(HERE / 'app/server.jac'), oracle=ref(HERE / 'oracle.py'),
                provenance=ref(HERE / 'provenance.json')),
            operations=self.operations)

    def compare(self, client, operation, envelope, context=None):
        actual = client.one_report(envelope)
        assert actual == reference(self.fixture, operation), 'Community ADMIN batch differs from ancestry specification'
        assert all(type(row['admin']) is bool for row in actual['rows'])
        return dict(passed=True, checked_objects=len(actual['rows']))

    def verify(self, client, context, phase):
        actual = client.one_report(client.walker('SuiteInspect', {'mapping': context['mapping']}, phase=phase))
        expected = {n['id']: dict(type=n['type'], fields=n['fields']) for n in self.fixture['nodes']}
        actor = str(context['root']).replace('-', '')
        assert actual['nodes'] == expected and actual['actor'] == actor and actor in actual['root_ids']
        assert sorted((n['key'], n['type'], n['owner']) for n in actual['physical_nodes']) == sorted(
            (n['id'], n['type'], actor) for n in self.fixture['nodes'])
        expected_edges = [dict(e, fields={}, owner=actor, undirected=False) for e in self.fixture['edges']]
        canonical = lambda rows: sorted(json.dumps(r, sort_keys=True) for r in rows)
        assert canonical(actual['edges']) == canonical(expected_edges), 'Full topology/type/fields/owner/direction changed'
        return dict(passed=True, phase=phase, nodes=len(expected), edges=len(expected_edges))


def adapter(app=APP, scale='larger', seed=42):
    return Adapter(app, scale, seed)


def prepare_case(app=APP, scale='larger', seed=42, directory=None):
    return adapter(app, scale, seed).prepare_case(app, scale, seed, directory)
