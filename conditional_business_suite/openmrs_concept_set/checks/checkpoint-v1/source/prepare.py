"""Caller owns authentication, runtime, mode configuration and database."""
import json
from pathlib import Path
import shutil
from daytrader_visit_suite.prepare import Adapter as PhysicalAdapter, ref
from .fixtures import make_fixture, operations
from .oracle import reference, validate_fixture

HERE=Path(__file__).resolve().parent
APP='openmrs_concept_set'
SETUP='''
import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"Concept": Concept, "ConceptMember": ConceptMember},
            {"HasMember": HasMember, "MemberConcept": MemberConcept, "SuiteEntry": SuiteEntry}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
'''


class Adapter(PhysicalAdapter):
    def __init__(self,app=APP,scale='moderate',seed=42):
        if app!=APP:raise ValueError(app)
        self.app,self.scale,self.seed=app,scale,seed
        self.fixture=make_fixture(scale,seed);self.operations=operations()

    def prepare_case(self,app,scale,seed,directory):
        assert (app,scale,seed)==(self.app,self.scale,self.seed)
        validated=validate_fixture(self.fixture)
        directory=Path(directory).resolve();directory.mkdir(parents=True,exist_ok=True)
        if any(directory.iterdir()):raise ValueError('Fresh directory required')
        (directory/'server.jac').write_text((HERE/'app/server.jac').read_text()+SETUP)
        shutil.copyfile(HERE/'app/native_suite.py',directory/'native_suite.py')
        dataset=directory/'dataset';dataset.mkdir()
        path=dataset/'fixture.json';path.write_text(json.dumps(self.fixture,indent=2)+'\n')
        expected={op['op_id']:reference(self.fixture,op) for op in self.operations}
        (directory/'expected.json').write_text(json.dumps(expected,indent=2)+'\n')
        return dict(source_dir=str(directory),environment={'TTG_DATASET':str(dataset)},
            fixture_metadata=dict(self.fixture['metadata'],validated=validated,fixture=ref(path),
                business_source=ref(HERE/'app/server.jac'),oracle=ref(HERE/'oracle.py'),
                provenance=ref(HERE.parent.parent/'conditional_app_candidates/workloads'/APP/'contract.json')),
            operations=self.operations)

    def compare(self,client,operation,envelope,context=None):
        actual=client.one_report(envelope);expected=reference(self.fixture,operation)
        assert actual==expected,'Concept occurrence/order/visited result differs from oracle'
        return dict(passed=True,expanded=len(expected['expanded']),occurrences=len(expected['concepts']))


def adapter(app=APP,scale='moderate',seed=42):return Adapter(app,scale,seed)


def prepare_case(app=APP,scale='moderate',seed=42,directory=None):
    return adapter(app,scale,seed).prepare_case(app,scale,seed,directory)
