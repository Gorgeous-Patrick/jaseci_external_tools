"""Opt-in adapter for the frozen post4 combined-payload worker.

Run after inline_rows. This adapter is the only component specific to the
measurement harness. The compiler and decoder consume no benchmark inputs.
"""
import atexit
import hashlib
import json
import os
from pathlib import Path
import threading


def install():
    cfg = Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG'])
    if cfg.name != 'service-config-2.json':
        return
    import inline_rows
    import probe123 as pp
    import shape
    import jaclang.runtime
    # Only the three new modules are absent in the pinned owner-only snapshot.
    root = Path(__file__).resolve().parents[2] / 'jac-ttg/jac/jaclang/runtime'
    jaclang.runtime.__path__.append(str(root))
    try:
        from jaclang.runtime import ttg_call_hops, ttg_flat_pair, ttg_ordered_pair
    finally:
        jaclang.runtime.__path__.remove(str(root))
    from jaclang.data import pgwire
    import bg_prepared, pair_lane, project_pair, time, itertools
    arm=os.environ.get('VW_PAIR_ARM','ordered')
    choices=('ordered','defer','project','both','fields') if arm=='mix' else (arm,)
    n=itertools.count()
    samples=[]
    # Preserve the original idle connection state and cleanup handler.
    pair_lane.lane = bg_prepared.lane
    pair_lane.ENABLED = bg_prepared.ENABLED
    import request_lane, packet_buffer, simple_pair
    if os.environ.get('VW_RECV_BUFFER')=='1':packet_buffer.install(pgwire)
    directed=os.environ.get('VW_EDGE_CONTRACT')=='directed'
    leasing = os.environ.get('VW_REQUEST_LANE')=='1'
    if leasing:
        request_lane.install(pp.ap.BackgroundSQLRun)
    def finish(store,stmts,job):
        if leasing and getattr(local,'limit',None) is not None and local.direct:
            return request_lane.execute(store,stmts,job,pair_lane.finish)
        return pair_lane.finish(store,stmts,job)
    bg_prepared.finish = finish
    bg_prepared.prepare = pair_lane.prepare
    stats = dict(selected=0, decoded=0, physical=0, logical=0, rejected=0)
    sources = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
               for p in map(Path, (__file__, pair_lane.__file__, request_lane.__file__, simple_pair.__file__, packet_buffer.__file__, project_pair.__file__, ttg_ordered_pair.__file__, ttg_flat_pair.__file__, ttg_call_hops.__file__))}
    local = threading.local()
    project, joined, unpack = shape.project, pp.joined, pp.unpack

    previous = pgwire.pgwire_batch_event

    def capture(event):
        if getattr(local, 'limit', None) is not None:
            if event['phase'] == 'send':
                local.batch = event['batch_id']
            elif event['phase'] == 'ready' and event['batch_id'] == local.batch:
                local.ready = event
        return previous(event)

    pgwire.pgwire_batch_event = capture
    namespace = pgwire.PgWireConnection.run_batch.__globals__
    if namespace.get('pgwire_batch_event') is previous:
        namespace['pgwire_batch_event'] = capture

    def specialize(sql, params, mapping, worker=False):
        # Remember the same snapshot-local type map only until joined().
        result = project(sql, params, mapping, worker)
        if worker:
            local.specialized = (result[0], sql, params, mapping)
        return result

    def lower(sql, params, worker, excluded, with_edges=False):
        local.limit = local.batch = local.ready = local.sql = None
        prior = getattr(local, 'specialized', None)
        local.specialized = None
        job = getattr(pp.state, 'job', None)
        if (worker and pp.local_only and pp.lazy and excluded is None
                and not with_edges and job and job.get('call_entry_only')
                and not job.get('call_adaptive')
                and job['tree'].get('traversal') == 'recursive_calls'):
            tree = job['tree']
            gated = bool(job['actor'])
            desc = tree.get('entry_templates', {}).get('gated' if gated else 'open')
            raw, bound, mapping = prior[1:] if prior and prior[0] is sql else (sql,params,None)
            if desc and desc['sql'] == raw and bound.get('row_limit') == job['limit'] + 1:
                if getattr(local,'descriptor',None) is not desc:
                    local.cached={}
                    local.descriptor=desc
                step=next(n)
                name=choices[step%len(choices)]
                local.name=name
                local.seq=step
                local.fields=name=='fields'
                local.direct=name in ('project','both','fields')
                if local.direct:
                    local.source=project_pair.source(job)
                    local.actor=str(bound['actor_uuid']) if gated else None
                    if not local.source or not gated: local.direct=False
                k=(local.direct,local.fields)
                if k not in local.cached:
                    local.cached[k]=(project_pair.compile_projected(tree['rules'],gated,desc,local.fields,directed)
                        if local.direct else ttg_ordered_pair.compile_ordered(tree['rules'],gated,desc))
                query=local.cached[k]
                if query:
                    local.limit=job['limit']
                    stats['selected']+=1
                    local.sql,values=project(query,bound,mapping,True)
                    if os.environ.get('VW_SIMPLE_PAIR')=='1' and local.direct:
                        local.sql,values=simple_pair.render(local.sql,values)
                    return local.sql,values
        return joined(sql, params, worker, excluded, with_edges)

    def split(rows):
        limit = getattr(local, 'limit', None)
        if limit is None:
            return unpack(rows)
        local.limit = None
        try:
            event = local.ready
            local.ready = None
            if event is None:
                raise ValueError('No ready for ordered pair')
            t=time.perf_counter_ns()
            if local.direct:
                stmts=event['statements']
                leased=event['transaction_status']=='T'
                if event.get('simple_query'):
                    assert leased and len(stmts)==1 and event['sync_count']==0
                    stats['simple']=stats.get('simple',0)+1
                if leased:
                    assert leasing and len(stmts) in (1,5,6)
                    target=stmts[-1]
                else:
                    assert event['transaction_status']=='I' and len(stmts) in (7,8)
                    assert stmts[-2]['sql']=='ROLLBACK' and stmts[-1]['sql']=='RESET ALL'
                    target=stmts[-3]
                if (event['phase']!='ready' or event['ready_count']!=1 or target['sql']!=local.sql
                    or any(s['status']!='completed' for s in stmts)
                    or target['command']!='SELECT '+str(len(rows))):
                    raise ValueError('incomplete direct batch')
                normalized=project_pair.reconstruct(rows,limit,target['row_count'],local.source,local.actor,local.fields)
            else:
                count=ttg_ordered_pair.confirmed_count(event,local.sql)
                normalized=ttg_ordered_pair.reconstruct(rows,limit,count)
            t1=time.perf_counter_ns()
            decoder=project_pair.defer if local.name in ('defer','both') else inline_rows.decode
            result=decoder(normalized,pp.parse)
            if arm=='mix':
                samples.append([local.seq,local.name,local.direct,len(rows),len(normalized),event['ready_ns']-event['send_ns'],t1-t,time.perf_counter_ns()-t1])
            stats['direct']=stats.get('direct',0)+int(local.direct)
        except Exception as ex:
            stats['failure'] = type(ex).__name__ + ' ' + str(ex)[:150]
            stats['rejected'] += 1
            raise
        stats['decoded'] += 1
        stats['physical'] += len(rows)
        stats['logical'] += len(normalized)
        return result

    shape.project, pp.joined, pp.unpack = specialize, lower, split

    @atexit.register
    def save():
        with (cfg.parent/'flat-proof.json').open('x') as f:
            json.dump(dict(arm=arm,directed=directed,buffered=os.environ.get('VW_RECV_BUFFER'),leased=leasing,usage=dict(request_lane.counts),outstanding=len(request_lane.active),stats=stats, sources=sources,samples=sorted(samples)), f)
