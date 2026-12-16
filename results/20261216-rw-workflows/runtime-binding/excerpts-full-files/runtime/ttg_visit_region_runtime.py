"""Binding, publication and native transition feedback for visit dependency plans."""
import builtins
import hashlib
import json
import sys
from uuid import UUID


def bind_visit(cert, graph, wlk, mem, scope):
    from jaclang.runtime.ttg_access_plan import _background_safe_node_type
    from jaclang.runtime.ttg_continuation import continuation_type, _plain_scalar_field
    from jaclang.runtime.ttg_dependencies import _trace_entry_handlers, _trace_node_effects, TraceEffects, _trace_safe_storage
    from jaclang.runtime.archetype import Archetype, EdgeArchetype
    from jaclang.data.ttg_acl import standard_node_access
    if not _trace_safe_storage(type(wlk)) or type(wlk).__getattribute__ is not object.__getattribute__ or type(wlk).__setattr__ is not Archetype.__setattr__:
        raise ValueError('Custom visit walker storage')
    namespace=vars(sys.modules[type(wlk).__module__]);bi=namespace.get('__builtins__',builtins)
    for name in cert['builtins']:
        inherited=bi.get(name) if type(bi)is dict else getattr(bi,name,None)
        if namespace.get(name,inherited)is not getattr(builtins,name):raise ValueError('Visit builtin shadowed')
    types,bindings={},{}
    primitives={'str':str,'int':int,'bool':bool,'float':float}
    edge_names={h['source_type'] for h in cert.get('edge_handlers',[])}
    for name,fields in cert['primitive_fields'].items():
        typ=continuation_type(wlk,name)
        if name in edge_names:
            from jaclang.runtime.ttg_access_plan import _background_static_attribute
            safe_edge=(type(typ)is type and EdgeArchetype in typ.__mro__ and _trace_safe_storage(typ)
                and _background_static_attribute(typ,'__getattribute__') is _background_static_attribute(Archetype,'__getattribute__'))
            if not safe_edge or typ.__setattr__ is not Archetype.__setattr__:raise ValueError('Custom visit edge storage')
            Archetype.require_standard_access(typ)
        elif typ is None or not _background_safe_node_type(typ) or typ.__setattr__ is not Archetype.__setattr__ or not standard_node_access(typ):raise ValueError('Custom visit node storage/ACL')
        if getattr(typ,'_jac_exit_funcs_',()):raise ValueError('Visit node exit effects')
        for field,kind in fields.items():
            if not _plain_scalar_field(typ,field,(primitives[kind],kind)):raise ValueError('Visit node field descriptor/type')
        types[name]=typ;bindings[name]=dict(module=typ.__module__,fields=fields)
    for h in cert['handlers']+cert.get('edge_handlers',[]):
        effect=TraceEffects();actual=_trace_entry_handlers(graph,types[h['source_type']],effect)
        _trace_node_effects(graph,types[h['source_type']],effect)
        if effect.unknown or actual!=[h['ability']]:raise ValueError('Visit dispatch changed')
    if getattr(type(wlk),'_jac_exit_funcs_',()):raise ValueError('Visit walker exit effects')
    for name,kind in cert['self_inputs'].items():
        if not _plain_scalar_field(type(wlk),name,(primitives[kind],kind)) or type(vars(wlk).get(name))is not primitives[kind]:raise ValueError('Visit scalar input descriptor/type')
    # No arbitrary application objects or graph-owned mutable storage in the
    # private workspace. The only node-valued maps are compiler-proved memo
    # fields, required empty at the first submission of this walker scope.
    containers=set();seen=set()
    def private(value):
        if type(value)in(str,int,float,bool,type(None)):return
        if type(value)not in(dict,list,tuple,set):raise ValueError('Custom visit private value')
        if id(value)in seen:return
        seen.add(id(value));containers.add(id(value))
        if len(seen)>10000:raise ValueError('Visit ownership bound')
        if type(value)is dict:
            for k,v in value.items():private(k);private(v)
        else:
            for v in value:private(v)
    for name in cert['private_fields']:
        for base in type(wlk).__mro__:
            v=vars(base).get(name)
            if v is not None and (hasattr(type(v),'__get__') or hasattr(type(v),'__set__')):raise ValueError('Visit private descriptor')
        value=vars(wlk).get(name)
        if name in cert['memo_fields'] and (type(value)is not dict or value):raise ValueError('Visit memo must start empty')
        if any(d['container']==name for d in cert['dedup_fields']) and (type(value)is not set or value):raise ValueError('Visit dedup must start empty')
        private(value)
    seen=set();work=list(mem.__mem__.values())+[scope]
    work.extend(v for k,v in vars(wlk).items() if k not in cert['private_fields'])
    while work:
        v=work.pop()
        if id(v)in containers:raise ValueError('Private visit state aliases graph/queue')
        if v is wlk or id(v)in seen:continue
        seen.add(id(v))
        if len(seen)>50000:raise ValueError('Visit graph ownership bound')
        if type(v)is dict:work.extend(v.values())
        elif type(v)in(list,tuple,set):work.extend(v)
        elif hasattr(type(v),'__dict__'):
            try:attrs=object.__getattribute__(v,'__dict__')
            except (AttributeError,TypeError):continue
            if type(attrs)is dict:work.extend(attrs.values())
    from jaclang.runtime.ttg_frontier import template_type_matches
    for rule in cert['rules']:
        if not template_type_matches(continuation_type(wlk,rule['hops'][0][0]),rule['hops'][0][0]):raise ValueError('Visit edge binding changed')
    if getattr(mem.store,'promotions',None):raise ValueError('Visit promoted fields unsupported')
    return bindings,{},types


def validate_cached_visit_sources(mem,source,fields,identities):
    from jaclang.runtime.archetype import NodeAnchor
    primitive={'str':str,'bool':bool,'int':int,'float':float}
    for uid in identities:
        cached=mem.__mem__.get(uid)
        if cached is None or not cached.is_populated():continue
        if type(cached)is not NodeAnchor or type(cached.archetype)is not source or vars(cached.archetype).get('__jac__')is not cached:raise ValueError('Visit cached node identity differs')
        if any(type(vars(cached.archetype).get(k))is not primitive[t] for k,t in fields.items()):raise ValueError('Visit cached node field type differs')


def visit_paths(job,rows):
    from jaclang.runtime.ttg_visit_region_rows import validate_visit_rows
    from jaclang.runtime.ttg_templates import bind_template
    from jaclang.data.query_planner import _query_cache_key
    cert=job['tree'];inputs={k:job['walker'][k] for k in cert['self_inputs']}
    groups,source_types=validate_visit_rows(cert,rows,job['graph_bindings'],job['origin'],inputs,job['limit'])
    puts,ids,seen=[],[],set(job['excluded']);mode='gated' if job['actor'] else 'open'
    for (source,rid),pairs in groups.items():
        rule=cert['rules'][rid];descriptor=cert['native_rules'][mode][str(rid)]
        values={'origin':(str(source),)};predicates=[]
        for j,(field,op,v,kind) in enumerate(rule['predicates']):
            actual=inputs[v[1]] if v[0]=='input' else v[1]
            values[f'h1np{j}v']=actual;predicates.append((field,op,actual))
        for name,_,_ in descriptor['slots']:
            if name not in values:values[name]=job['actor']
        native=bind_template(descriptor,values);key=_query_cache_key('pairs',native.sql,native.params,1)
        raw=tuple((p[0],p[1]) for p in pairs);puts.append((key,(raw,())))
        for uid,_ in raw:
            if uid not in seen:ids.append(uid);seen.add(uid)
        if rule.get('edge_visit'):
            for _,uid in raw:
                if uid not in seen:ids.append(uid);seen.add(uid)
    if len(ids)>job['limit']:raise ValueError('Visit payload limit')
    return dict(puts=puts,ids=ids,coverage=list(source_types),source_types=source_types,path_count=len(groups),profile_paths=[])


class VisitRegionTrace:
    """One sample per actual source activation and outgoing visit site.

    Missing visits count zero only on successful scope completion. Worker rows
    never train. Different block transitions use different source-bound keys.
    """
    def __init__(self,cert,model,context,limit=4096):
        self.cert,self.model,self.context,self.limit=cert,model,context,limit
        self.rows=[];self.executions=[];self.active=None;self.active_executions=None;self.pending=None;self.valid=True
    def key(self,rid):return self.cert['source_digest']+':'+str(rid)+':'+self.context
    def execution_key(self,rid):return self.key(rid)+':native_site_executions'
    def entry(self,ability):
        if self.pending is not None:self.valid=False
        if len(self.rows)>=self.limit:self.valid=False;self.active=None;return
        self.active={v['rule_id']:0 for v in self.cert['visits'] if v['ability']==ability}
        self.active_executions=dict(self.active)
        self.rows.append(self.active)
        self.executions.append(self.active_executions)
    def inserted(self,count):
        if self.pending is not None or type(count)is not int or not 0<=count<=4096:self.valid=False;return
        self.pending=count
    def confirm(self,rid):
        if self.active is None or rid not in self.active or self.pending is None:self.valid=False
        else:
            self.active[rid]+=self.pending
            self.active_executions[rid]+=1
            if self.active[rid]>4096 or self.active_executions[rid]>4096:self.valid=False
        self.pending=None
    def finish(self,complete):
        valid=complete and self.valid and self.pending is None
        if valid:
            for row in self.rows:
                for rid,count in row.items():self.model.observe(self.key(rid),count)
            for row in self.executions:
                for rid,count in row.items():self.model.observe(self.execution_key(rid),count)
        result=dict(activations=len(self.rows),trained=sum(map(len,self.rows)) if valid else 0,censored=not valid,
                    native_insertions=sum(sum(row.values()) for row in self.rows),
                    native_site_executions=sum(sum(row.values()) for row in self.executions),
                    transitions=[dict(rule_id=v['rule_id'],key=self.key(v['rule_id']),
                        execution_key=self.execution_key(v['rule_id'])) for v in self.cert['visits']])
        self.rows.clear();self.executions.clear();return result


def context_key(cert,walker):
    return hashlib.sha256(json.dumps({k:walker[k] for k in cert['model_inputs']},sort_keys=True,separators=(',',':')).encode()).hexdigest()


def install_visit_catalog(plan,regions,graph=None):
    """Keep block templates and conditional region composition distinct."""
    seen=set()
    for cert in regions.get('regions',{}).values():
        if cert.get('traversal')!='visit_dependencies' or id(cert)in seen:continue
        seen.add(id(cert));identity=cert['source_digest'];abilities={h['ability'] for h in cert['handlers']}
        # Preserve the legacy trace barrier: a proven query-list visit does
        # not license legacy symbolic evaluation of that local variable.
        # This separate map only requests an AFTER-native-insertion hook.
        if graph is not None:
            points=plan.setdefault('visit_dependency_points',{})
            for visit in cert['visits']:
                events=[e for e in graph.events if e.ability==visit['ability']
                        and e.line==visit['line'] and e.column==visit['column']
                        and e.kind in ('visit','barrier')]
                if len(events)!=1:raise ValueError('Certified visit checkpoint is ambiguous')
                points[str(events[0].id)]=visit['rule_id']
        programs=plan['background_sql']['programs']
        keys=[k for k in programs if k.split(':',1)[0] in abilities]
        for bid,descriptor in list(plan['sql_blocks'].items()):
            if descriptor.get('ability')in abilities:plan['sql_blocks'].pop(bid)
        for key in keys:programs[key].pop('sql_block_id',None)
        def member(r):
            return dict(member_id=str(r['rule_id']),native_shape_key=identity+':'+str(r['rule_id']),required=True,
                        ability=r['ability'],line=r['line'],column=r['column'],rule_id=r['rule_id'])
        if not cert['conditional']:
            bid='visit-block:'+identity[:24];cert['sql_block_id']=bid
            plan['sql_blocks'][bid]=dict(block_id=bid,source_key=identity,kind='output_tree',
                members=[member(r) for r in cert['rules']],member_ids=[str(r['rule_id']) for r in cert['rules']],
                program_keys=keys,certificate_key=identity,ability=cert['ability'],abilities=sorted(abilities))
            for key in keys:programs[key]['sql_block_id']=bid
        else:
            blocks=[]
            for r in cert['rules']:
                bid='visit-block:'+identity[:24]+':'+str(r['rule_id']);blocks.append(bid)
                plan['sql_blocks'][bid]=dict(block_id=bid,source_key=identity,kind='finite',members=[member(r)],
                    member_ids=[str(r['rule_id'])],program_keys=[],certificate_key=identity,ability=r['ability'],conditional_entry=True)
            transitions=[]
            for v in cert['visits']:
                for r in cert['rules']:
                    if r['source_type']==v['target']:
                        transitions.append(dict(source=blocks[v['rule_id']],target=blocks[r['rule_id']],
                            origin_rule=v['rule_id'],kind='visit',possible=True))
            for h in cert['handlers']:
                rs=[r for r in cert['rules'] if r['ability']==h['ability']]
                for left,right in zip(rs,rs[1:]):
                    transitions.append(dict(source=blocks[left['rule_id']],target=blocks[right['rule_id']],
                        origin_rule=None,kind='same_origin_control',possible=True))
            rid='visit-region:'+identity[:24];cert['region_id']=rid
            plan['sql_regions'][rid]=dict(region_id=rid,kind='conditional_visit_graph',block_ids=blocks,
                transitions=transitions,entry_block=blocks[0],certificate_key=identity,
                semantics='Complete path publication only; native guards/order unchanged; expected native insertion counts gate future origins in SQL')
