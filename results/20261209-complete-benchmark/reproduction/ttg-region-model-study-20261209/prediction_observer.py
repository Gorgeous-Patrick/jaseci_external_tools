"""Diagnostic only: actual model returns plus completed native trace labels.

No extra estimates, native waits or production changes. Root activations that
precede the first forecast remain unscored. SQL job parameters are independently
retained by the existing job observer. This file is outside E2E capture closure.
"""
import atexit
from functools import wraps
import inspect
import json
import os
from pathlib import Path
import threading


def install(directory, probe, max_events=100000, max_native_rows=400000):
    from jaclang.runtime import ttg_sqlregion as M
    from jaclang.runtime import ttg_call_prediction as C
    from jaclang.runtime import ttg_visit_region_runtime as V
    lock = threading.RLock()
    events, errors, models, traces, revisions = [], [], {}, {}, {}
    seq = 0
    next_identity = 0
    native_rows = 0
    dropped = 0

    def identity(table, obj):
        nonlocal next_identity
        key = id(obj)
        if key not in table or table[key][0] is not obj:
            next_identity += 1
            table[key] = (obj, next_identity)
        return table[key][1]

    def emit(kind, **data):
        nonlocal seq, dropped
        with lock:
            seq += 1
            if len(events) >= max_events:
                dropped += 1
                return seq
            rid, role, _ = probe.binding()
            events.append(dict(sequence=seq, kind=kind, request_id=rid,
                role=role, pid=os.getpid(), **data))
            return seq

    def guarded(fn):
        try:
            return fn()
        except Exception as exc:
            errors.append(dict(kind=type(exc).__name__, message=str(exc)))
            return None

    original_estimate = M.VisitCountModel.estimate
    @wraps(original_estimate)
    def estimate(model, key):
        start_revision = revisions.get(id(model), 0)
        result = original_estimate(model, key)
        guarded(lambda: emit('estimate', model=identity(models, model), key=key,
            samples=result.samples, mean=result.mean, min_samples=model.min_samples,
            window=model.window, max_keys=model.max_keys,
            revision_start=start_revision, revision_end=revisions.get(id(model), 0)))
        return result
    M.VisitCountModel.estimate = estimate

    original_observe = M.VisitCountModel.observe
    @wraps(original_observe)
    def observe(model, key, value):
        result = original_observe(model, key, value)
        revisions[id(model)] = revisions.get(id(model), 0) + 1
        return result
    M.VisitCountModel.observe = observe

    def origin_from_caller(frame):
        # Read existing local facts only; never run a Jac property/resolver.
        anchor = frame.f_locals.get('origin_anchor')
        if anchor is None:
            value = frame.f_locals.get('origin')
            if value is not None:
                anchor = object.__getattribute__(value, '__dict__').get('__jac__')
        if anchor is None:
            scope=frame.f_locals.get('scope')
            if scope is not None and scope.path:anchor=scope.path[-1]
        return str(anchor.id) if anchor is not None else None

    for cls, family in ((C.NativeCallTrace, 'recursive_call'), (V.VisitRegionTrace, 'visit_region')):
        old_init = cls.__init__
        @wraps(old_init)
        def init(trace, *args, _old=old_init, _family=family, **kwargs):
            _old(trace, *args, **kwargs)
            trace._accuracy_entries = []
            guarded(lambda: emit('trace_start', trace=identity(traces, trace),
                family=_family, model=identity(models, trace.model),
                target=getattr(trace, 'target', None),
                key=getattr(trace, 'key', None) if _family == 'recursive_call' else None,
                certificate=(trace.cert['source_digest'] if _family == 'visit_region' else None)))
        cls.__init__ = init
        method = 'enter' if family == 'recursive_call' else 'entry'
        old_entry = getattr(cls, method)
        @wraps(old_entry)
        def entry(trace, *args, _old=old_entry, _family=family, **kwargs):
            before = len(trace.rows)
            caller = inspect.currentframe().f_back
            origin = guarded(lambda: origin_from_caller(caller))
            del caller
            result = _old(trace, *args, **kwargs)
            if len(trace.rows) > before:
                position = guarded(lambda: emit('native_entry', trace=identity(traces, trace),
                    row=before, origin=origin, ability=args[0] if _family == 'visit_region' else None))
                trace._accuracy_entries.append(dict(sequence=position, origin=origin))
            return result
        setattr(cls, method, entry)
        old_finish = cls.finish
        @wraps(old_finish)
        def finish(trace, complete, _old=old_finish, _family=family):
            nonlocal native_rows, dropped
            if getattr(trace, 'closed', False):
                return _old(trace, complete)
            rows = []
            if native_rows + len(trace.rows) > max_native_rows:
                dropped += len(trace.rows)
            else:
                native_rows += len(trace.rows)
                def copy_rows():
                    assert len(trace._accuracy_entries) == len(trace.rows)
                    if _family == 'recursive_call':
                        return [dict(row=i, **trace._accuracy_entries[i],
                            values={trace.key: int(value[0]) if trace.target == 'activation' else value[1]})
                            for i, value in enumerate(trace.rows)]
                    return [dict(row=i, **trace._accuracy_entries[i],
                        values={trace.execution_key(rid): value for rid,value in row.items()},
                        native_insertions=dict(trace.rows[i]))
                        for i, row in enumerate(trace.executions)]
                rows = guarded(copy_rows) or []
            before = emit('trace_finish_begin', trace=identity(traces, trace), complete=bool(complete))
            result = _old(trace, complete)
            guarded(lambda: emit('native_labels', trace=identity(traces, trace), family=_family,
                model=identity(models, trace.model), target=getattr(trace, 'target', None),
                finish_begin=before, result=dict(result), rows=rows))
            # Do not retain entire closed trace/graph objects throughout a process.
            key=id(trace)
            if key in traces:
                traces[key]=(None,traces[key][1])
            return result
        cls.finish = finish

    flushed=False
    def flush():
        nonlocal flushed
        if flushed:return
        flushed=True
        out=Path(directory)/'region-predictions.json'
        data=dict(schema_version=1,pid=os.getpid(),events=events,
            integrity=dict(passed=not errors and not dropped, errors=errors,
                dropped=dropped,native_rows=native_rows,events=len(events)),
            scope='Actual API estimates; strict forecast-before-native-entry pairing; native complete-scope labels; no extra estimates')
        with out.open('x') as stream:
            json.dump(data,stream,separators=(',',':'),allow_nan=False)
    atexit.register(flush)
    return flush
