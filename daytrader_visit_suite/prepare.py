"""Standard suite adapter; caller owns database/authentication/runtime/modes."""
import hashlib
import json
from pathlib import Path
import shutil
from .fixtures import make_fixture, operations
from .oracle import reference, validate_fixture

HERE = Path(__file__).resolve().parent
SETUP = '''
import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"Holding": Holding, "Quote": Quote},
            {"OwnsHolding": OwnsHolding, "QuotedBy": QuotedBy}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
'''


def ref(path):
    path = Path(path).resolve()
    return dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


class Adapter:
    def __init__(self, app="daytrader", scale="holdings10", seed=42):
        if app != 'daytrader': raise ValueError(app)
        self.app, self.scale, self.seed = app, scale, seed
        self.fixture = make_fixture(scale, seed)
        self.operations = operations()

    def prepare_case(self, app, scale, seed, directory):
        assert (app,scale,seed) == (self.app,self.scale,self.seed)
        shape = validate_fixture(self.fixture)
        directory = Path(directory).resolve(); directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()): raise ValueError('Fresh directory required')
        source = HERE / 'app/server.jac'
        (directory / 'server.jac').write_text(source.read_text() + SETUP)
        shutil.copyfile(HERE / 'app/native_suite.py', directory / 'native_suite.py')
        dataset = directory / 'dataset'; dataset.mkdir()
        fixture_path = dataset / 'fixture.json'
        fixture_path.write_text(json.dumps(self.fixture, indent=2) + '\n')
        (directory / 'expected.json').write_text(json.dumps(reference(self.fixture), indent=2) + '\n')
        return dict(source_dir=str(directory), environment={'TTG_DATASET':str(dataset)},
            fixture_metadata=dict(self.fixture['metadata'], validated=shape,
                fixture=ref(fixture_path), business_source=ref(source),
                oracle=ref(HERE / 'oracle.py'), provenance=ref(HERE / 'provenance/upstream.json')),
            operations=self.operations)

    def setup(self, client):
        root = client.one_report(client.walker('SuiteRoot', {}, phase='setup'))
        mapping = client.one_report(client.walker('SuiteImport', {'roots':{'user:0':root}}, phase='setup'))
        assert set(mapping) == {n['id'] for n in self.fixture['nodes']}
        return dict(root=root, mapping=mapping)

    def compare(self, client, operation, envelope):
        actual = client.one_report(envelope)
        # SQL getHoldings has no ORDER BY. Check exact per-holding content and
        # multiplicity while ignoring database-dependent presentation order.
        actual = dict(actual, rows=sorted(actual['rows'], key=lambda r:r['holding_id']))
        assert actual == reference(self.fixture), 'Portfolio report differs from relational oracle'
        return dict(passed=True, holdings=len(actual['rows']))

    def verify(self, client, context, phase):
        actual = client.one_report(client.walker('SuiteInspect', {'mapping':context['mapping']}, phase=phase))
        expected = {n['id']:dict(type=n['type'],fields=n['fields']) for n in self.fixture['nodes']}
        actor = str(context['root']).replace('-','')
        assert actual['nodes'] == expected and actual['actor'] == actor
        assert actor in actual['root_ids']
        assert sorted((n['key'],n['type'],n['owner']) for n in actual['physical_nodes']) == sorted(
            (n['id'],n['type'],actor) for n in self.fixture['nodes'])
        expected_edges = [dict(e,owner=actor,undirected=False) for e in self.fixture['edges']]
        key = lambda rows: sorted((r['source'],r['type'],r['target'],r['owner'],r['undirected']) for r in rows)
        assert key(actual['edges']) == key(expected_edges), 'Portfolio full topology/owner changed'
        return dict(passed=True, phase=phase, nodes=len(expected), edges=len(expected_edges))


def adapter(app="daytrader", scale="holdings10", seed=42):
    return Adapter(app, scale, seed)
