"""Exercise the service installer chain without invoking start_cli or any DB."""
import sys, json, importlib, os, threading
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from profile_vw import sha

cfg=Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG'])
plan=json.loads(cfg.read_text())['plan']
assert sha(plan['path'])==plan['sha256']
v=json.loads(Path(plan['path']).read_text())
sys.path[:0]=v['python_paths']
import jaclang
for step in v['observer_installers']:
    getattr(importlib.import_module(step['module']),step.get('function','install'))()
assert not sys._is_gil_enabled()
import shape, owner_inline, probe123, combined_shapes
from jaclang.data.store import PgStore,TxnIsolation
from jaclang.runtime.ttg_access_plan import BackgroundSQLRun
assert BackgroundSQLRun.enqueue.__code__.co_filename.endswith('/prototype/enqueue.py')
store=object.__new__(PgStore)
store._in_txn=True
store._isolation=TxnIsolation.SERIALIZABLE
mem=SimpleNamespace(store=store,_dirty=set(),_deleted=set(),_txn_changed=set())
run=SimpleNamespace(owner=threading.get_ident(),closed=False,pending={},mem=mem,
                    block_wait=True,probability=None,region_prediction=True)
tree={'kind':'output_tree'}
cond=dict(traversal='visit_dependencies',conditional=True,rules=[])
def barrier():
    mem._txn_changed.update(mem._dirty)
    mem._dirty.clear()
mem.read_barrier=barrier
assert not owner_inline.begin(run,tree)
mem._dirty.add(uuid4())
assert owner_inline.begin(run,tree) and not mem._dirty
assert owner_inline.begin(run,cond)
assert not owner_inline.begin(run,dict(cond,rules=[{'edge_visit':True}]))
run.region_prediction=False
assert not owner_inline.begin(run,cond) and owner_inline.begin(run,tree)
run.pending[1]=1
assert not owner_inline.begin(run,tree)
run.pending.clear()
mem._deleted.add(uuid4())
assert not owner_inline.begin(run,tree)
mem._deleted.clear()
store._in_txn=False
assert not owner_inline.begin(run,tree)
def unknown(*args):raise AssertionError('Unrecognized SQL')
classify=combined_shapes.wrap(unknown)
sql='SELECT n1.id, e1.id FROM '+shape.ORIG+'e1.src=f0.id JOIN anchors n1 ON n1.id=e1.dst AND (n1.arch_type = :t OR n1.arch_type IN (SELECT type_name FROM graph_types WHERE ancestor = :t)) ORDER BY f0.ord, e1.seq, e1.id'
for n in (1,2):
    q,p=shape.project(probe123.native_project(sql),dict(origin=[uuid4() for _ in range(n)],t='Node'),{'Node':('Child',)})
    assert ('vw_single' in p)==(n==1) and p['vw_sub_0']=='Child'
    assert classify([q],{})[0]=='combined'
assert classify([shape.project(sql,dict(origin=[uuid4()]),None)[0]],{})[0]=='id'
for prefix in ('SELECT ','SELECT pg_export_snapshot(), '):
    assert classify([prefix+shape.MAPSQL],{})[0]=='control'
cte=probe123.joined('SELECT origin_id,target_id,ord FROM toy ORDER BY origin_id,ord LIMIT 8',{},True,None)[0]
assert classify([cte],{})[0]=='combined'
import runpy
sys.modules['probe_edge']=probe123
runpy.run_path(str(Path(__file__).parent/'edge21/test_edge.py'))
assert classify([shape.project(probe123.native_edges(sql),dict(origin=[uuid4()]),None)[0]],{})[0]=='combined'
import continuation_probe as sink
from jaclang.runtime import ttg_access_plan as ap
ap._post_emit(dict(kind='inline',changed={'example':'not retained'},changed_count=1,published=True))
assert sink.EVENTS[-1]['kind']=='vw_owner_inline' and 'changed' not in sink.EVENTS[-1]
assert not any(e['kind']=='db_protocol_exchange' for e in sink.EVENTS)
receipt=dict(python=sys.version.split()[0],gil=sys._is_gil_enabled(),
             installers=[x['module'] for x in v['observer_installers']],
             admission='simulated dirty/read/conditional/delete/pending/transaction checks',
             sql='simulated single/multi/type projection, IDs, type map, joined CTE')
(cfg.parent/'smoke.json').write_text(json.dumps(receipt,indent=2))
print(receipt)
