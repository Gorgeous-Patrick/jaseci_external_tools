"""Thin files-only interface; caller owns runtime/config/auth/server/PG."""
import hashlib
import json
from pathlib import Path
import shutil
from .catalog import CATALOG,operations
from .fixtures import make_fixture
from .oracle import reference,depth_evidence,validate_fixture

SUITE=Path(__file__).resolve().parent


def prepare_case(app,scale,seed,directory):
    fixture=make_fixture(app,scale,seed);evidence=validate_fixture(fixture)
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    if any(directory.iterdir()):raise ValueError('prepare_case requires an empty owned directory')
    source=SUITE/'apps'/app/'server.jac'
    shutil.copyfile(source,directory/'server.jac');shutil.copyfile(SUITE/'native_seed.py',directory/'native_seed.py')
    dataset=directory/'dataset';dataset.mkdir()
    (dataset/'fixture.json').write_text(json.dumps(fixture,indent=2)+'\n')
    (directory/'expected.json').write_text(json.dumps([dict(operation=op,report=reference(fixture,op))for op in operations(app)],indent=2)+'\n')
    return dict(source_dir=str(directory.resolve()),fixture=fixture,
        fixture_metadata=dict(**fixture['metadata'],depth=evidence),operations=operations(app),
        environment={'TTG_DATASET':str(dataset.resolve())},
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())


def setup(client):
    root=client.one_report(client.walker('SuiteRoot',{}))
    mapping=client.one_report(client.walker('SuiteImport',{'roots':{'user:0':root}}))
    return dict(token=client.token,mapping=mapping,root=root)


def compare(fixture,operation,envelope,client):
    actual=client.one_report(envelope);expected=reference(fixture,operation)
    if actual!=expected:raise AssertionError('Exact native deep-visit report differs from independent oracle')
    return depth_evidence(fixture,actual)


def verify(client,context,phase,fixture):
    actual=client.one_report(client.walker('SuiteInspect',{'mapping':context['mapping']}))
    expected_nodes={n['id']:{'type':n['type'],'fields':n['fields']}for n in fixture['nodes']}
    if actual['nodes']!=expected_nodes:raise AssertionError('Native fields differ during '+phase)
    actor=str(context['root']).replace('-','')
    if actual['actor']!=actor or actor not in actual['root_ids']:raise AssertionError('Authenticated root differs during '+phase)
    physical=sorted((r['key'],r['type'],r['owner'])for r in actual['physical_nodes'])
    expected_physical=sorted((n['id'],n['type'],actor)for n in fixture['nodes'])
    if physical!=expected_physical:raise AssertionError('Unexpected/missing native domain node or owner during '+phase)
    expected_edges=[dict(e,undirected=False,owner=actor)for e in fixture['edges']]
    expected_edges.append(dict(source='@actor',target=fixture['entry'],type='GenericEdge',undirected=False,owner=actor))
    canonical=lambda edges:sorted((e['source'],e['type'],e['target'],e['undirected'],e['owner'])for e in edges)
    if canonical(actual['edges'])!=canonical(expected_edges):raise AssertionError('Native topology/direction/owner differs during '+phase)
    return dict(passed=True,phase=phase,nodes=len(expected_nodes),domain_edges=len(fixture['edges']),
                actor_root_links=1,total_edges=len(expected_edges),owners_verified=True,directions_verified=True)


class Adapter:
    """One bound case for the generic study runner; no global active case."""
    def __init__(self,app,scale='moderate',seed=42):
        self.app=app;self.scale=scale;self.seed=seed
        self.fixture=make_fixture(app,scale,seed)
        self.operations=operations(app)

    def prepare_case(self,app,scale,seed,directory):
        if (app,scale,seed)!=(self.app,self.scale,self.seed):raise ValueError('Bound case differs')
        return prepare_case(app,scale,seed,directory)

    def setup(self,client):return setup(client)
    def reference(self,operation):return reference(self.fixture,operation)
    def compare(self,client,operation,envelope):return compare(self.fixture,operation,envelope,client)
    def verify(self,client,context,phase):return verify(client,context,phase,self.fixture)


def adapter(app,scale='moderate',seed=42):return Adapter(app,scale,seed)
