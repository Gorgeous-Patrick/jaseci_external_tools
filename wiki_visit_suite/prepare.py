"""Generic suite adapter; caller owns native runtime, modes, auth and DB lifecycle."""
import hashlib
import json
from pathlib import Path
import shutil
from .fixtures import APP, SCALE, CASE, make_fixture, operations
from .oracle import reference, validate_fixture

HERE = Path(__file__).resolve().parent
SETUP = '''
import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can inspect with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can run with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"WikiUser": WikiUser, "UserGroup": UserGroup,
            "Page": Page, "PageRestriction": PageRestriction, "IPBlock": IPBlock,
            "Text": Text, "Revision": Revision, "Watch": Watch,
            "RecentChange": RecentChange, "Log": Log},
            {"HasRevision": HasRevision, "HasText": HasText}, self.roots);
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


def prepare_case(app, scale, seed, directory):
    fixture = make_fixture(app, scale, seed)
    shape = validate_fixture(fixture)
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError('prepare_case requires an empty owned directory')
    original = HERE / 'app/server.jac'
    (directory / 'server.jac').write_bytes(original.read_bytes() + SETUP.encode())
    for name in ('fixture_loader.py', 'native_suite.py'):
        shutil.copyfile(HERE / 'app' / name, directory / name)
    dataset = directory / 'dataset'; dataset.mkdir()
    fixture_path = dataset / 'fixture.json'
    fixture_path.write_text(json.dumps(fixture, indent=2) + '\n')
    expected = [dict(operation=op, result=reference(fixture, op)[0], proof=reference(fixture, op)[1]) for op in operations()]
    (directory / 'expected.json').write_text(json.dumps(expected, indent=2) + '\n')
    return dict(source_dir=str(directory), environment={'TTG_DATASET': str(dataset)}, fixture=fixture,
                fixture_metadata=dict(fixture['metadata'], validated=shape, fixture=ref(fixture_path),
                    original_business_source=ref(original), append_only_setup=ref(__file__),
                    oracle=ref(HERE / 'oracle/reference.py'), pinned_relational_oracle=ref(HERE / 'oracle/upstream_prepare.py'),
                    provenance=ref(HERE / 'provenance/source-import-v1.json')),
                operations=operations())


def verify(client, context, phase, fixture):
    actual = client.one_report(client.walker('SuiteInspect', {'mapping': context['mapping']}, phase=phase))
    actor = str(context['root']).replace('-', '')
    expected_nodes = {n['id']: dict(type=n['type'], fields=n['fields']) for n in fixture['nodes']}
    if actual['nodes'] != expected_nodes:
        raise AssertionError('Wikipedia full node-field state changed: ' + phase)
    if actual['actor'] != actor or actor not in actual['root_ids']:
        raise AssertionError('Wikipedia authenticated root mismatch')
    physical = sorted((r['key'], r['type'], r['owner']) for r in actual['physical_nodes'])
    expected_physical = sorted((n['id'], n['type'], actor) for n in fixture['nodes'])
    if physical != expected_physical:
        raise AssertionError('Wikipedia extra/missing physical node or owner')
    expected_edges = [dict(e, owner=actor, undirected=False) for e in fixture['edges']]
    expected_edges += [dict(source='@actor', type='GenericEdge', target=n['id'], owner=actor, undirected=False)
                       for n in fixture['nodes']]
    canonical = lambda rows: sorted((r['source'], r['type'], r['target'], r['owner'], r['undirected']) for r in rows)
    if canonical(actual['edges']) != canonical(expected_edges):
        raise AssertionError('Wikipedia full topology/direction/owner mismatch')
    return dict(passed=True, phase=phase, nodes=len(expected_nodes), domain_edges=len(fixture['edges']),
                actor_root_edges=len(fixture['nodes']), total_edges=len(expected_edges), physical_identity=True)


class Adapter:
    def __init__(self, app=APP, scale=SCALE, seed=42):
        self.app, self.scale, self.seed = app, scale, seed
        self.fixture = make_fixture(app, scale, seed)
        self.operations = operations()

    def prepare_case(self, app, scale, seed, directory):
        if (app, scale, seed) != (self.app, self.scale, self.seed):
            raise ValueError('Bound Wikipedia case differs')
        return prepare_case(app, scale, seed, directory)

    def setup(self, client):
        root = client.one_report(client.walker('SuiteRoot', {}, phase='setup'))
        mapping = client.one_report(client.walker('SuiteImport', {'roots': {'user:0': root}}, phase='setup'))
        if set(mapping) != {n['id'] for n in self.fixture['nodes']}:
            raise AssertionError('Import did not return every fixture identity')
        return dict(token=client.token, root=root, mapping=mapping)

    def reference(self, operation):
        return reference(self.fixture, operation)[0]

    def compare(self, client, operation, envelope):
        expected, proof = reference(self.fixture, operation)
        if client.one_report(envelope) != expected:
            raise AssertionError('Wikipedia native report differs from both independent references')
        return dict(passed=True, read_count=5, fixture_path=proof['graph_path'])

    def verify(self, client, context, phase):
        return verify(client, context, phase, self.fixture)


def adapter(app=APP, scale=SCALE, seed=42):
    return Adapter(app, scale, seed)

