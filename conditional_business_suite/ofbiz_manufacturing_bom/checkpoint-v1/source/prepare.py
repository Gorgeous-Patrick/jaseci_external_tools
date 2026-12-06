"""Files-only preparation and strict read-only adapter; no runtime configuration."""
import hashlib
import json
from pathlib import Path
import shutil
from .fixtures import make_fixture, operations
from .oracle import reference, validate_fixture
from jaseci_external_tools.deep_visit_suite.prepare import verify as verify_physical

ID = 'ofbiz_manufacturing_bom'
HERE = Path(__file__).resolve().parent


def prepare_case(case_id, scale, seed, directory):
    if case_id != ID:raise ValueError('Wrong bound application ID')
    fixture=make_fixture(scale,seed);validation=validate_fixture(fixture)
    directory=Path(directory).resolve();directory.mkdir(parents=True,exist_ok=True)
    if any(directory.iterdir()):raise ValueError('Prepare requires an empty owned directory')
    for name in ('server.jac','native_seed.py'):shutil.copyfile(HERE/name,directory/name)
    dataset=directory/'dataset';dataset.mkdir()
    (dataset/'fixture.json').write_text(json.dumps(fixture,indent=2)+'\n')
    expected=[dict(operation=op,report=reference(fixture,op)) for op in operations()]
    (directory/'expected.json').write_text(json.dumps(expected,indent=2)+'\n')
    return dict(source_dir=str(directory),environment={'TTG_DATASET':str(dataset)},
        fixture=fixture,fixture_metadata=dict(fixture['metadata'],validation=validation),
        operations=operations(),source_sha256=hashlib.sha256((HERE/'server.jac').read_bytes()).hexdigest())


def setup(client):
    root=client.one_report(client.walker('SuiteRoot',{}))
    mapping=client.one_report(client.walker('SuiteImport',{'roots':{'user:0':root}}))
    return dict(root=root,mapping=mapping,token=client.token)


def assert_typed_equal(actual,expected,path='$'):
    if type(actual) is not type(expected):raise AssertionError('Report type mismatch at '+path)
    if isinstance(expected,dict):
        if set(actual)!=set(expected):raise AssertionError('Report fields mismatch at '+path)
        for key in expected:assert_typed_equal(actual[key],expected[key],path+'.'+key)
    elif isinstance(expected,list):
        if len(actual)!=len(expected):raise AssertionError('Report length mismatch at '+path)
        for i,(a,e) in enumerate(zip(actual,expected)):assert_typed_equal(a,e,path+'['+str(i)+']')
    elif actual!=expected:raise AssertionError('Report value mismatch at '+path)


class Adapter:
    def __init__(self,case_id=ID,scale='moderate',seed=42):
        if case_id!=ID:raise ValueError('Unknown application')
        self.case_id,self.scale,self.seed=case_id,scale,seed
        self.fixture=make_fixture(scale,seed);validate_fixture(self.fixture)
        self.operations=operations()
    def prepare_case(self,case_id,scale,seed,directory):
        if (case_id,scale,seed)!=(self.case_id,self.scale,self.seed):raise ValueError('Bound fixture differs')
        return prepare_case(case_id,scale,seed,directory)
    def setup(self,client):return setup(client)
    def reference(self,operation):return reference(self.fixture,operation)
    def compare(self,client,operation,envelope,context=None):
        assert_typed_equal(client.one_report(envelope),self.reference(operation))
        return dict(passed=True,independent_record_oracle=True,exact_order_and_types=True)
    def verify(self,client,context,phase):return verify_physical(client,context,phase,self.fixture)


def adapter(case_id=ID,scale='moderate',seed=42):return Adapter(case_id,scale,seed)
