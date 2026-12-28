"""Reuse a read-only imported snapshot exclusively within its exporting run.

A busy slot never queues another worker behind it. Concurrent jobs retain
the original one-shot path. No connection is handed to a different request.
"""
import threading, contextvars
import re
from collections import Counter

guard = threading.Lock()
active = {}
counts = Counter()


class Slot:
    def __init__(self):
        self.idle = None
        self.busy = self.retired = False


def retire(item):
    conn = item[0]
    try:
        before = conn._batch_sequence
        conn.run_batch([('ROLLBACK', {}), ('RESET ALL', {})])
        if conn._batch_status != 'I' or conn._batch_ready_sequence <= before:
            raise RuntimeError('missing idle acknowledgment')
        counts['cleanup'] += 1
    except Exception:
        counts['cleanup_error'] += 1
        raise
    finally:
        conn.close()


def drop(run):
    key = getattr(run, '_reader_key', None)
    if key is None:
        return
    with guard:
        slot = active.pop(key)
        slot.retired = True
        item, slot.idle = slot.idle, None
        run._reader_key = None
    if item:
        from jaclang.runtime.ttg_access_plan import _background_pool
        pool,_ = _background_pool(run.state.workers)
        contextvars.Context().run(pool.submit,item[4].run,retire,item).result(timeout=30)


def install(run):
    original, invalidate = run._snapshot, run.invalidate
    def snapshot(self):
        ok = original(self)
        if ok:
            key = self.state.cache_token, self.snapshot
            if getattr(self, '_reader_key', None) != key:
                drop(self)
                with guard:
                    if key in active:
                        raise RuntimeError('duplicate snapshot owner')
                    self._reader_key = key
                    active[key] = Slot()
        return ok
    def end(self):
        try:
            invalidate(self)
        finally:
            drop(self)
    run._snapshot = snapshot
    run.invalidate = end


def execute(store, statements, job, fallback):
    from jaclang.data import pgpool
    token = job['snapshot']
    key = job['request_id'], token
    sql = [s for s,_ in statements]
    if not (store.use_pool and pgpool.pool_enabled() and store._conn is None and not store._in_txn
            and len(sql) in (5,6) and sql[0].startswith('BEGIN ')
            and sql[1]=="SET LOCAL lock_timeout = '10s'"
            and (sql[2:-3]==['SET TRANSACTION READ ONLY'] or (not sql[2:-3] and 'READ ONLY' in sql[0]))
            and re.fullmatch('[0-9A-Fa-f]+-[0-9A-Fa-f]+-[0-9]+',token)
            and sql[-3]=="SET TRANSACTION SNAPSHOT '"+token+"'"
            and sql[-2]=='SELECT pg_backend_pid()' and not job['cancel'].is_set()):
        return fallback(store,statements,job)
    identity = pgpool.pool_key(store.conninfo),job['actor'],job['root'],job['isolation'],tuple(sql[:-1])
    with guard:
        slot = active.get(key)
        if slot and not slot.busy and (not slot.idle or slot.idle[1]==identity):
            slot.busy=True
            item,slot.idle=slot.idle,None
        else:
            slot=None
    if slot is None:
        counts['fallback']+=1
        return fallback(store,statements,job)
    parked = None
    conn = item[0] if item else None
    try:
        store.use_pool=False
        store._ensure_ready()
        if item:
            if conn._batch_status!='T' or item[2]!=conn._batch_ready_sequence:
                raise RuntimeError('transaction continuity')
            store._conn=conn
            store._in_txn=True
        else:
            conn=store._main()
        before=conn._batch_sequence
        rows = store.rows_batch(statements[-1:] if item else statements)
        if (len(rows)!=(1 if item else len(statements)) or conn._batch_ready_sequence<=before or
            conn._batch_status!='T' or not store._in_txn or store._conn is not conn):
            raise RuntimeError('uncertified snapshot batch')
        if item:
            # Original native job consumes setup metadata by ordinal. Preserve the
            # actual first setup result, including PID. Wire observers see one SELECT.
            setup=item[3]
            counts['reuse']+=1
        else:
            setup=rows[:-1]
            if len(setup[-1])!=1 or len(setup[-1][0])!=1:
                raise RuntimeError('missing backend PID')
            counts['begin']+=1
        parked=conn,identity,conn._batch_ready_sequence,setup,contextvars.copy_context()
        return [*setup,rows[-1]]
    finally:
        store._conn=None
        store._in_txn=False
        with guard:
            slot.busy=False
            if parked and not slot.retired and not job['cancel'].is_set():
                slot.idle,parked=parked,None
                conn=None
        if parked:
            retire(parked)
        elif conn:
            counts['abort']+=1
            conn.close()
