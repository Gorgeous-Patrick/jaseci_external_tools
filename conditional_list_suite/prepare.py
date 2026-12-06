"""Fixed seeded conditions; independent traversal oracle and full-state check."""
import json
from pathlib import Path
import random
import shutil
from daytrader_visit_suite.prepare import Adapter as PhysicalAdapter, ref

HERE = Path(__file__).resolve().parent
SETUP = '''
import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"RegionLink": RegionLink}, {"RegionNext": RegionNext}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
'''


def fixture(continuation, seed=42, size=512):
    rng=random.Random(seed)
    nodes=[dict(id=f'n{i}',type='RegionLink',fields=dict(value=i+1,
        continue_walk=i+1<size and rng.random()<continuation)) for i in range(size)]
    edges=[dict(source=f'n{i}',target=f'n{i+1}',type='RegionNext') for i in range(size-1)]
    return dict(nodes=nodes,edges=edges,metadata=dict(seed=seed,size=size,
        continuation_parameter=continuation,parameter_is_not_empirical_model=True))


def oracle(data, start):
    nodes={n['id']:n for n in data['nodes']}
    successors={e['source']:e['target'] for e in data['edges']}
    current=start; total=0; reports=[]; seen=set()
    while current is not None:
        assert current not in seen
        seen.add(current);fields=nodes[current]['fields']
        total+=fields['value'];reports.append(total)
        current=successors.get(current) if fields['continue_walk'] else None
    return reports


class Adapter(PhysicalAdapter):
    def __init__(self, scale='p99', seed=42):
        self.scale=scale;self.seed=seed
        self.fixture=fixture({'p99':.99,'p90':.90}[scale],seed)
        self.operations=[dict(op_id='start'+str(i),walker='ConditionalList',body={},target_key='n'+str(i))
                         for i in (0,128,256,384)]

    def prepare_case(self, app, scale, seed, directory):
        directory=Path(directory);directory.mkdir(parents=True)
        assert not any(directory.iterdir())
        (directory/'server.jac').write_text((HERE/'app/server.jac').read_text()+SETUP)
        shutil.copyfile(HERE/'app/native_suite.py',directory/'native_suite.py')
        dataset=directory/'dataset';dataset.mkdir()
        (dataset/'fixture.json').write_text(json.dumps(self.fixture,indent=2)+'\n')
        return dict(environment={'TTG_DATASET':str(dataset)}, fixture_metadata=dict(
            self.fixture['metadata'],business_source=ref(HERE/'app/server.jac'),
            fixture=ref(dataset/'fixture.json'), expected_lengths={o['op_id']:len(oracle(self.fixture,o['target_key'])) for o in self.operations}),
            operations=self.operations)

    def compare(self, client, operation, envelope):
        value=envelope.get('data',envelope);value=value.get('result',value)
        assert value['reports']==oracle(self.fixture,operation['target_key'])
        return dict(passed=True)
