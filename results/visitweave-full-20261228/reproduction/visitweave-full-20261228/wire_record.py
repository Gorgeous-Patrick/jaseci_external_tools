"""Only reconstruct columns fixed by this exact, typed, owner-only one-hop SQL."""
from functools import lru_cache
from uuid import UUID
import re
from packed import FULL, LAYOUTS, expand
from scalar_wire import render, START, END, ARRAY_START, ARRAY_END

@lru_cache(128)
def sealed(sql):
    s=' '.join(sql.split())
    if s.startswith(START) and s.endswith(END):
        key='CAST(:vw_single AS uuid)'
        edge_first=False
    elif s.startswith(ARRAY_START) and s.endswith(ARRAY_END):
        key='f0.id'
        edge_first=True
    else:return False
    for a,b in [('src','dst'),('dst','src')]:
        edge=(f"e1.kind = 'EdgeAnchor' AND (e1.{a} = {key} OR (e1.undirected AND e1.{b} = {key})) AND e1.arch_type=:h1et")
        for u,v in [('src','dst'),('dst','src')]:
            node=(f"n1.id = CASE WHEN e1.{u} = {key} THEN e1.{v} ELSE e1.{u} END AND n1.kind = 'NodeAnchor' AND n1.arch_type=:h1n0t")
            left=(ARRAY_START+edge+' JOIN anchors n1 ON ' if edge_first else START)+node
            right=' AND n1.root_id = CAST(:h1amu AS uuid)'+(ARRAY_END if edge_first else ' WHERE '+edge+END)
            if s.startswith(left) and s.endswith(right):
                predicates=s[len(left):-len(right)]
                return bool(re.fullmatch(r"(?: AND n1\.props->'archetype'->'[A-Za-z_]\w*' = to_jsonb\(CAST\(:h1np[0-9]+v AS (?:boolean|integer|bigint|text)\)\))*",predicates,re.ASCII))
    return False

def plan(sql,params):
    if not sql.startswith('SELECT n1.id, e1.id,'): return None
    raw=render(sql,params)
    if raw is None or not sealed(sql) or type(params['h1n0t']) is not str:return None
    _,sep,body=raw.partition(' FROM ')
    if not sep or ' '.join(_.split())!=FULL:return None
    return LAYOUTS['Q']+sep+body, params['h1n0t'], str(UUID(str(params['h1amu'])))

def install():
    import atexit, os, json, time, threading
    from pathlib import Path
    import protocol_observer
    from jaclang.data.pgwire import PgWireConnection as C
    cfg=Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG'])
    if cfg.name!='service-config-2.json':
        C._vw_read_render=staticmethod(render)
        return
    orig=C.run
    state=threading.local()
    stats=dict(queries=0,rows=0,restore_ns=0,scalar_rows=0,scalar=0)
    # Apply the SAME post4 type-census and simple-wire transport to the
    # new projection shape. Never change its select list or order clause.
    import probe123
    from jaclang.data.store import PgStore
    store_rows=PgStore.rows
    select_prefix=re.compile(r"^SELECT (?:n1.id, )?n1.props->'archetype'->'[a-zA-Z][a-zA-Z0-9_]*' FROM unnest\(")
    reuse = os.environ['JAC_QUERY_CACHE_BY_ORIGIN']=='1'
    stats.update(reuse=reuse, partitions=0,partition_rows=0)
    if reuse:
        # Arm B deliberately chooses complete nodes for batches instead of
        # a scalar-only projection. Session owns all cache keys/epochs.
        from jaclang.data import query_planner as qp
        project=qp.try_project
        def choose_projection(q,name,as_set):
            if len(q.origin)>1:return None
            return project(q,name,as_set)
        qp.try_project=choose_projection
    def rows(store,sql,params):
        # Extend post4's joined native read to also return the planner's
        # ordinal. Keep the planner's existing split / publish / invalidation.
        prefix="SELECT n1.id, e1.id, f0.ord FROM "
        mem=getattr(probe123.state, 'mem',None)
        if (reuse and mem is not None and mem.store is store and sql.startswith(prefix)
            and ' JOIN anchors n1 ON ' in sql and sql.endswith(ARRAY_END)
            and probe123.local_only and probe123.lazy and not probe123.state.include_edges):
            projected=FULL+', f0.ord FROM '+sql[len(prefix):]
            data=store_rows(store,projected,params)
            pairs,objs=probe123.decode_native([r[:-1] for r in data])
            for uid,obj in objs.items():
                with mem._raw_lock:
                    if uid not in mem.__mem__ and uid not in mem.__raw_mem__ and uid not in mem._deleted:
                        mem.store_raw(uid,obj)
            stats['partitions']+=1
            stats['partition_rows']+=len(pairs)
            return [(nid,eid,r[-1]) for (nid,eid),r in zip(pairs,data,strict=True)]
        if select_prefix.match(sql):
            with store._lock:
                sql,params=probe123.ap._post_project(store,sql,params)
                return store_rows(store,sql,params)
        return store_rows(store,sql,params)
    PgStore.rows=rows
    def rendered(sql,params):
        ordinal=reuse and sql.startswith(FULL+', f0.ord FROM ')
        packed=plan(sql.replace(FULL+', f0.ord FROM ',FULL+' FROM ',1) if ordinal else sql,params)
        state.pack=packed
        if packed is not None:
            q=packed[0]
            if ordinal:
                q=q.replace(LAYOUTS['Q']+' FROM ',LAYOUTS['Q']+', f0.ord FROM ',1)
                state.pack=('ordinal',*packed[1:])
        elif select_prefix.match(sql):
            cols,_,body=sql.partition(' FROM ')
            tail=ARRAY_END if not body.endswith(ARRAY_END) else ''
            checked=plan(FULL+' FROM '+body+tail,params)
            if checked is None:return
            q=cols+' FROM '+checked[0].partition(' FROM ')[2]
            if tail:q=q.removesuffix(tail)
            state.pack='scalar'
            stats['scalar']+=1
        else:
            q=render(sql,params)
        if q is not None:
            v=protocol_observer.ACTIVE.get()
            if v is not None:
                assert v['sqls']==[sql] and v['send_ns'] is None
                v['sqls']=[q]
        return q
    def run(self,sql,*args,**kw):
        state.pack=None
        try:
            rows=orig(self,sql,*args,**kw)
            if state.pack is None:return rows
            if state.pack=='scalar':
                stats['scalar_rows']+=len(rows)
                return rows
            kind,tp,root=state.pack
            start=time.perf_counter_ns()
            if kind=='ordinal':
                body=expand('Q',[r[:-1] for r in rows],tp,root)
                result=[(*x,r[-1]) for x,r in zip(body,rows,strict=True)]
            else:result=expand('Q',rows,tp,root)
            stats['restore_ns']+=time.perf_counter_ns()-start
            stats['queries']+=1
            stats['rows']+=len(rows)
            return result
        finally:state.pack=None
    C._vw_read_render=staticmethod(rendered)
    C.run=run
    @atexit.register
    def proof():
        with (cfg.parent/'packed-proof.json').open('x') as f:json.dump(stats,f)
