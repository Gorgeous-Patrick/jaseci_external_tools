"""Lab-only owner-connection SQLRegion after native write, no cross-write cache reuse."""
from threading import get_ident
from concurrent.futures import Future
from jaclang.data.store import PgStore,TxnIsolation
import jaclang.runtime.ttg_access_plan as ap
from probe123 import joined,unpack
def stable(run):
 m=run.mem
 return (get_ident()==run.owner and not run.closed and not run.pending
         and type(m.store) is PgStore and m.store.in_txn()
         and m.store.txn_isolation() is TxnIsolation.SERIALIZABLE
         and not m._deleted and not m._dirty and bool(m._txn_changed))

def begin(run,tree):
 if not tree or not run.block_wait or run.probability is not None:return False
 simple=tree.get('kind')=='output_tree' and tree.get('traversal') is None
 conditional=tree.get('traversal')=='visit_dependencies' and tree.get('conditional') and run.region_prediction
 if not (simple or conditional) or any(r.get('edge_visit') or 'edge_probe' in r for r in tree.get('rules',())):return False
 m=run.mem
 if not (m._dirty or m._txn_changed) or m._deleted or run.pending:return False
 if type(m.store) is not PgStore or not m.store.in_txn() or m.store.txn_isolation() is not TxnIsolation.SERIALIZABLE:return False
 m.read_barrier()
 return stable(run)

def execute(run,job,record,epoch):
 m=run.mem
 with m._lock:
  if not stable(run) or epoch is not m._query_cache:return
  store=m.store
  conn=store._conn
  compiled=ap._background_tree_query(job)
  query,params=ap._post_project(store,compiled.sql,compiled.params)
  query,params=joined(query,params,True,None)
  rows=store.rows(query,params)
  paths,objects=unpack(rows)
  result=ap._background_tree_paths(store,job,rows=paths)
  if result.get('declined') or result.get('overflow'):
   ap._post_emit(dict(kind='inline_declined',reason=str(result.get('declined'))))
   return
  if not stable(run) or epoch is not m._query_cache or store._conn is not conn:return
  loaded={uid:objects[uid] for uid in result['ids']}
  result.update(loaded=loaded,tree=True)
  result.setdefault('path_count',len(result['coverage']))
  # Use normal owner validation, capacity, type/epoch checks and publication.
  # Only wrap an already completed result for drain(). No worker is submitted.
  future=Future()
  future.set_result(result)
  prev=run.counts['completed']
  run.pending[future]=record
  run.drain()
  ok=run.counts['completed']==prev+1
  # Diagnostic only; no field name used by admission or the query.
  changed={uid.hex:objects[uid].props.get('archetype',{}) for uid in m._txn_changed if uid in objects}
  ap._post_emit(dict(kind='inline',published=ok,changed_count=len(m._txn_changed),changed_in_targets=sum(uid in objects for uid in m._txn_changed),traversal=job['tree'].get('traversal','output_tree'),changed=changed,returned=len(rows),
   unique=len(objects),loaded=len(loaded),paths=result['path_count'],puts=len(result['puts']),
   estimator=job.get('sqlregion_estimator'),means=job.get('visit_means'),samples=job.get('visit_samples'),
   seen_subquery='graph_types' in query))

