"""Utilization diagnostics only: reconcile physical inner batch and decoded outer result."""
from uuid import UUID


def inspect_batch(job, statements, results):
    """The native worker still sees ordered paths; the transport also returns objects."""
    n = 5 if job['isolation'] == 'serializable' else 4
    sql = [q[0] for q in statements]
    if (not job.get('tree') or len(sql) != len(results) or sql[n-1] != 'SELECT pg_backend_pid()'
            or sql[n+1:] not in (['ROLLBACK'], ['ROLLBACK','RESET ALL'], ['ROLLBACK','DISCARD ALL'])
            or not sql[n].startswith('WITH vw_paths AS MATERIALIZED (')
            or 'SELECT p.*,a.id, a.kind,' not in sql[n] or any(results[n+1:])):
        raise ValueError('unexpected joined transport')
    paths, physically_loaded, seen = [], {}, set()
    if 'picked_edges AS (' in sql[n]:
        from probe123 import unpack_edges
        paths, anchors = unpack_edges(results[n])
        for i, row in enumerate(results[n]):
            for start in (-24, -12):
                uid = row[start]
                if uid is not None:
                    physically_loaded[str(UUID(str(uid)))] = i
        if set(physically_loaded) != {str(k) for k in anchors}:
            raise ValueError('edge payload inventory')
        return paths, physically_loaded
    for i, row in enumerate(results[n]):
        path = tuple(row[:-13])
        if len(path) not in (11,12,15) or row[-13] != i+1:
            raise ValueError('joined shape/order')
        paths.append(path)
        uid = row[-12]
        if uid is not None:
            if UUID(str(uid)) != UUID(str(path[1])) or uid in seen or row[-11] != 'NodeAnchor':
                raise ValueError('payload target is not the first occurrence')
            physically_loaded[str(uid)] = i
        elif any(x is not None for x in row[-12:]):
            raise ValueError('partial outer join')
        if path[1] is not None:
            seen.add(path[1])
    return paths, physically_loaded


def install():
    from utilization_observer import Observer
    batch, fetched = Observer._record_batch, Observer.fetched

    def record(self,state,args,kwargs,result):
        stmts = args[0] if args else kwargs['statements']
        if any(q[0].startswith('WITH vw_paths AS MATERIALIZED (') for q in stmts):
            def record_physical():
                if 'joined_copies' in state:
                    raise ValueError('duplicate combined batch')
                paths, objects = inspect_batch(state['job'], stmts, result)
                state['joined_paths'] = paths
                copies = state['joined_copies'] = {}
                for uid, index in objects.items():
                    identity = ('payload',state['validity'],uid)
                    copies[uid] = fetched(self,state['scope'],'payload',identity,
                        job_id=state['job_id'],batch='combined',member=index)
            self._safe(state['scope'],record_physical,unit='all')
            return
        if 'joined_paths' in state:
            if state.pop('joined_paths') != list(result[-1]):
                raise ValueError('joined relation row mismatch')
        # Existing certificate, alias, multiplicity and validity checks run exactly once.
        return batch(self,state,args,kwargs,result)

    def reuse(self,scope,unit,identity,*,job_id,batch,member):
        state = self._worker.get()
        if unit=='payload' and batch=='load_full' and state and 'joined_copies' in state:
            if job_id != state['job_id'] or identity != ('payload',state['validity'],member):
                raise ValueError('mismatched payload provenance')
            return state['joined_copies'][member]
        return fetched(self,scope,unit,identity,job_id=job_id,batch=batch,member=member)
    Observer._record_batch = record
    Observer.fetched = reuse
