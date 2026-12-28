"""Separate diagnostic only. No clock from this process enters E2E comparisons."""
import contextvars
import functools
import json
import os
import sys
from pathlib import Path
from types import FunctionType


def install():
    import continuation_probe
    from jaclang.data import query_planner as planner
    config = Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG'])
    if config.name != 'service-config-2.json':
        return
    capture = config.parent / 'demands.jsonl'
    owner = contextvars.ContextVar('outer_graph_query', default=False)

    def observe(name, old):
        @functools.wraps(old)
        def dispatch(mem, *args, **kw):
            request, role, _ = continuation_probe.binding()
            if not request or role != 'foreground' or owner.get():
                return old(mem, *args, **kw)
            token = owner.set(True)
            try:
                offset = 1 if name == '_sql_pairs' else 0
                q = args[offset] if len(args)>offset else kw['q']
                frame = sys._getframe(1)
                site = None
                while frame:
                    file = Path(frame.f_code.co_filename)
                    if file.name in ('server.jac','server.impl.jac'):
                        site = [file.name,frame.f_code.co_name,frame.f_lineno]
                        break
                    frame = frame.f_back
                del frame
                def label(typ):
                    return getattr(typ,'__name__',None)
                hops = [[label(h.edge),label(h.nd), h.dir] for h in q.hops]
                row = dict(pid=os.getpid(),request=request,site=site,seam=name,
                           origin_ids=[str(object.__getattribute__(arch,'__jac__').id) for arch in q.origin],
                           origins=len(q.origin),hops=hops)
                result = old(mem, *args, **kw)
                with capture.open('a') as f:
                    print(json.dumps(row,separators=(',',':')), file=f)
                return result
            finally:
                owner.reset(token)
        return dispatch

    # field_set enters try_project before resolve_query. Count successful
    # projections (including the empty set and hits) once. On fallback the
    # unmodified resolver records the Access. No traffic or scheduling here.
    project=planner.try_project
    @functools.wraps(project)
    def projected(q,name,as_set):
        result=project(q,name,as_set)
        if result is not None:
            assert as_set and name=='parent_id'
            observe('terminal_set',lambda mem,q:result)(None,q)
        return result
    planner.try_project=projected
    for name in ('resolve_query','resolve_query_edges','resolve_query_prefix',
                 'resolve_query_count','resolve_query_exists','_sql_pairs'):
        old = getattr(planner, name)
        new = observe(name, old)
        setattr(planner, name, new)
        for value in list(vars(planner).values()):
            if type(value) is FunctionType and value.__globals__.get(name) is old:
                value.__globals__[name] = new
