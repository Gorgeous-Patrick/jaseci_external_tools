"""Experimental, call-local preparation for validated visit result publication."""
from itertools import chain
from operator import itemgetter
from uuid import UUID

_pair = itemgetter(0, 1)
_first = itemgetter(0)


def key_factory(descriptor, fixed, bind, freeze, *, enable):
    """One factory per rule, actor and visit_paths call, never shared across jobs."""
    def full(origins):
        native = bind(descriptor, dict(fixed, origin=origins))
        return freeze('pairs', native.sql, native.params, 1)
    if not enable:
        return full
    # Only the compiled origin:text[] slot can vary here. In this pinned
    # binder, freezing a tuple of exact str values is the identity by value.
    parts = None
    def key(origins):
        nonlocal parts
        if type(origins) is not tuple or any(type(x) is not str for x in origins):
            return full(origins)
        if parts is None:
            sample = full(origins)
            compiled = descriptor.get('_compiled')
            if compiled is None or 'origin' in compiled.nonnegative_slots:
                return sample
            slots = [t.name for n,t in compiled.slots if n == 'origin']
            if slots != ['text[]'] or sample[:2] != ('pairs',1):
                return sample
            params = sample[3]
            indices = [i for i,(name,_) in enumerate(params) if name == 'origin']
            if len(indices) != 1 or params[indices[0]][1] != origins:
                return sample
            i = indices[0]
            parts = (sample[2],params[:i],params[i+1:])
            return sample
        sql,left,right = parts
        return ('pairs',1,sql,left+(('origin',origins),)+right)
    return key


def batch(pairs,rid,projected,properties,order_field,budget,text,*,single=False):
    # Deduplicate only parent origins, preserving first encounter order.
    # Duplicated target/edge pairs remain exactly as returned by the DB.
    if len(pairs) < (1 if single else 2):
        return None
    origins = list(dict.fromkeys(map(_first,pairs)))
    if not single and len(origins)<2:
        return None
    parts=[]
    for uid in origins:
        group=projected.get((uid,rid))
        if group is None:
            return None
        budget-=len(group)
        if budget<0:
            return None
        parts.append(group)
    if order_field:
        origins.sort(key=lambda uid:properties[uid][order_field])
        parts=[projected[uid,rid] for uid in origins]
    return tuple(map(text,origins)),tuple(chain.from_iterable(parts))


def visit_paths(job,rows,*,keys,shape):
    from jaclang.runtime.ttg_visit_region_rows import validate_visit_rows
    from jaclang.runtime.ttg_templates import bind_template
    from jaclang.data.query_planner import _query_cache_key
    from jaclang.runtime.ttg_visit_region_runtime import _batch_alias,_filtered_probe_keys
    cert=job['tree'];inputs={k:job['walker'][k] for k in cert['self_inputs']}
    batches = {b['origin_rule'] for b in cert.get('native_batches',())}
    props = {} if batches or cert.get('probe_edge_type') else None
    budget = job['limit']
    groups,source_types=validate_visit_rows(cert,rows,job['graph_bindings'],job['origin'],inputs,job['limit'],
        properties=props,probe_stop=job.get('probe_stop'))
    puts,ids,seen=[],[],set(job['excluded']);mode='gated' if job['actor'] else 'open'
    native_rules=cert['native_rules'][mode]
    plans={}
    if shape:
        projected={k:tuple(map(_pair,ps)) for k,ps in groups.items()}
        texts={uid:str(uid) for uid in source_types}
        def text(uid):
            val=texts.get(uid)
            return val if val is not None else str(uid)
        def alias(ps,rid,field,budget,*,single=False):
            return batch(ps,rid,projected,props,field,budget,text,single=single)
    else:
        text=str
        def alias(ps,rid,field,budget,*,single=False):
            return _batch_alias(ps,rid,groups,props,field,budget,single=single)
    for (source,rid),pairs in groups.items():
        if rid>=len(cert['rules']):
            continue
        rule=cert['rules'][rid]
        plan=plans.get(rid)
        if plan is None:
            descriptor=native_rules[str(rid)]
            values={};predicates=[]
            for j,(field,op,v,kind) in enumerate(rule['predicates']):
                actual=inputs[v[1]] if v[0]=='input' else v[1]
                values[f'h1np{j}v']=actual;predicates.append((field,op,actual))
            for name,_,_ in descriptor['slots']:
                if name!='origin' and name not in values:values[name]=job['actor']
            make=key_factory(descriptor,values,bind_template,_query_cache_key,enable=True) if keys else None
            plan=(descriptor,values,predicates,make)
            if keys:plans[rid]=plan
        descriptor,values,predicates,make=plan
        if keys:
            key=make((text(source),))
        else:
            values['origin']=(text(source),)
            native=bind_template(descriptor,values)
            key=_query_cache_key('pairs',native.sql,native.params,1)
        raw=projected[source,rid] if shape else tuple((p[0],p[1]) for p in pairs)
        puts.append((key,(raw,())))
        if rid in batches:
            merged=alias(pairs,rid,rule.get('native_sort'),budget)
            if merged is not None:
                origins,combined=merged
                budget-=len(combined)
                if keys:
                    alias_key=make(origins)
                else:
                    probe=bind_template(descriptor,dict(values,origin=origins))
                    alias_key=_query_cache_key('pairs',probe.sql,probe.params,1)
                puts.append((alias_key,(combined,())))
        if pairs and 'edge_probe' in rule:
            pid=rule['edge_probe']['rule_id']
            merged=alias(pairs,pid,rule.get('native_sort'),budget,single=True)
            if merged is not None:
                origins,combined=merged
                budget-=len(combined)
                make_probe=plans.get(('probe',pid))
                if make_probe is None:
                    desc=native_rules[str(pid)]
                    args={n:job['actor'] for n,_,_ in desc['slots'] if n!='origin'}
                    make_probe=key_factory(desc,args,bind_template,_query_cache_key,enable=keys)
                    if keys:plans['probe',pid]=make_probe
                puts.append((make_probe(origins),(combined,())))
                for pair in combined:
                    for uid in pair:
                        if uid not in seen:ids.append(uid);seen.add(uid)
        for uid,_ in raw:
            if uid not in seen:ids.append(uid);seen.add(uid)
        if rule.get('edge_visit'):
            for _,uid in raw:
                if uid not in seen:ids.append(uid);seen.add(uid)
    if cert.get('probe_edge_type') and groups:
        primary=cert['rules'][0]
        if any(r==primary['rule_id'] for _,r in groups):
            puts.extend(_filtered_probe_keys(primary,groups,props,descriptor,values,predicates,budget))
    if len(ids)>job['limit']:raise ValueError('Visit payload limit')
    return dict(puts=puts,ids=ids,coverage=list(source_types),source_types=source_types,path_count=len(groups),profile_paths=[])
