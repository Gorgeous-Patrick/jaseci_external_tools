"""Experiment only. Authenticated owner-only, read-only walker endpoints only.
No impersonation or bypass of identity lookup. Never place partial nodes in Session.
"""
import atexit,json,os
from pathlib import Path
from collections import Counter
from uuid import UUID

# Only the standard, persistent, built-in pair is eligible. An unusual pair
# (including missing roots) takes the complete native resolution path.
PROBE="""SELECT a.id FROM anchors a
 WHERE a.id = ANY(CAST(:ids AS uuid[]))
 AND a.kind = 'NodeAnchor' AND a.arch_type = 'Root'
 AND a.props->>'__type__' = 'NodeAnchor'
 AND a.props->>'id' = a.id::text
 AND a.props->'archetype'->>'__type__' = 'Root'
 AND a.props->>'persistent' = 'true'"""
def start(mem,iso,system,actor):
    import probe123,shape
    store=mem.store
    with store._lock:
        if store.in_txn() or actor==system:
            return False
        roots=PROBE.replace('SELECT a.id FROM','SELECT '+probe123.project+' FROM')
        sql=[('BEGIN '+iso.value,{}),("SET LOCAL lock_timeout = '10s'",{}),
             (roots,{'ids':[str(system),str(actor)]}),('SELECT '+shape.MAPSQL,{})]
        try:
            result=store.rows_batch(sql,isolation=iso)
            if (len(result)!=4 or not store.in_txn() or store.txn_isolation() is not iso
                or getattr(store._conn,'_batch_status',None)!='T'):
                raise RuntimeError('incomplete transaction setup')
            rows=result[2]
            if len(rows)==2 and {UUID(str(row[0])) for row in rows}=={system,actor}:
                anchors=[probe123.parse(row) for row in rows]
                store._type_snapshot=(store._conn,shape.decode(result[3][0][0]))
                for row in anchors:
                    mem.store_raw(row.id,row)
                store._vw_request_conn=store._conn
                return True
        except Exception as exc:
            if store.in_txn():
                store.rollback()
            raise RuntimeError('root transaction failed') from exc
        store.rollback()
        return False

def finish(store,native,enabled,release,stats):
    with store._lock:
        conn=getattr(store,'_vw_request_conn',None)
        store._vw_request_conn=None
        if (conn is None or conn is not store._conn or not store.in_txn()
            or not store.use_pool or not enabled()):
            return native(store)
        try:
            result=store.rows_batch([('COMMIT',{}),('DISCARD ALL',{})])
            if (len(result)!=2 or store.in_txn() or store._conn is not conn
                or getattr(conn,'_batch_status',None)!='I'):
                raise RuntimeError('commit/reset did not reach idle')
        except Exception:
            if store._conn is conn:
                store._conn=None
                store._in_txn=False
                store._isolation=None
            conn.close()
            raise
        store._conn=None
        try:
            release(store.conninfo,conn)
        except Exception:
            conn.close()
            raise
        stats['reset']+=1

def attach(stats):
    from jaclang.runtime.context import ExecutionContext as C
    from jaclang.scale.memory.context import JScaleExecutionContext as Parent
    from jaclang.data.store import PgStore,TxnIsolation
    from jaclang.data.pgpool import pool_enabled,release
    from jaclang.compiler.frontend.constant import Constants
    from jaclang.access_policy import OWNER_ONLY
    if not OWNER_ONLY or os.environ['SHAPE']!='1m':
        raise RuntimeError('requires owner-only and transaction-local type map')
    system=UUID(Constants.SUPER_ROOT_UUID)
    aset=C.aset_user_root
    commit,rollback=PgStore.commit,PgStore.rollback
    async def set_actor(ctx,root_id):
        actor=UUID(root_id)
        mem=ctx.mem
        if (isinstance(ctx,Parent) and ctx._parent is None and ctx._system_root is None
           and actor!=system and isinstance(mem.store,PgStore) and not mem.store.in_txn()
           and mem._read_scopes==1 and not mem._active_units and not mem._dirty
           and not mem._deleted and not mem.__mem__ and not mem.__raw_mem__):
            with mem._lock:
                mem.invalidate_query_cache()
                if start(mem,TxnIsolation.SERIALIZABLE,system,actor):
                    stats['pair']+=1
                else:
                    stats['unusual']+=1
        # Native context resolution, object deserialization, ACL and child
        # context initialization are deliberately unchanged.
        return await aset(ctx,root_id)
    def abort(store):
        with store._lock:
            store._vw_request_conn=None
            return rollback(store)
    C.aset_user_root=set_actor
    PgStore.commit=lambda store:finish(store,commit,pool_enabled,release,stats)
    PgStore.rollback=abort

def install():
    cfg=Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG'])
    if cfg.name!='service-config-2.json':return
    stats=Counter()
    attach(stats)
    @atexit.register
    def save():
        with (cfg.parent/'root-proof.json').open('x') as f:json.dump(stats,f)
