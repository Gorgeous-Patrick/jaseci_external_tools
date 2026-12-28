"""Fail-closed complete-path validation for multi-type visit read worklists."""
import json
from math import isfinite
from uuid import UUID


def validate_visit_rows(cert, rows, bindings, origin, inputs, max_rows, *, properties=None, probe_stop=None):
    from jaclang.runtime.ttg_visit_guards import guard_value
    if not rows or len(rows)>max_rows:raise ValueError('Visit region row bound')
    origin=UUID(str(origin));rules={r['rule_id']:r for r in cert['rules']}
    expected={h['source_type']:{r['rule_id'] for r in cert['rules'] if r['source_type']==h['source_type']} for h in cert['handlers']}
    if any(not r for r in expected.values()):raise ValueError('Handler without a read proof')
    primitives={'str':str,'bool':bool,'int':int,'float':float}
    groups,identities,arities,empty,sources={},{},{},set(),{}
    markers=set()
    probes={r['edge_probe']['rule_id']:r['rule_id'] for r in cert['rules'] if 'edge_probe' in r}
    for rid,parent in probes.items():
        rules[rid]=rules[parent]['edge_probe']
    edge_proof=bool(cert.get('edge_handlers') or probes)
    edge_names={h['source_type'] for h in cert.get('edge_handlers',[])}
    if probes:
        edge_names.add(cert['probe_edge_type'])
    # Scoped to one validation. Never use a UID alone as proof of identity.
    node_ids = {}
    def node_id(value):
        if type(value) is UUID:
            return value
        if type(value) is not str:
            return UUID(str(value))
        parsed = node_ids.get(value)
        if parsed is None:
            parsed = node_ids[value] = UUID(value)
        return parsed

    # Only immutable wire text can match. Keep the full archetype for
    # predicate checks, including any fields outside the identity projection.
    validated = {}
    def identity(uid,name,module,raw):
        if name not in bindings or module!=bindings[name]['module']:raise ValueError('Visit dispatch/module differs')
        if type(raw) is str:
            prev = validated.get(uid)
            if prev is not None and prev[0] == name and prev[1] == module and prev[2] == raw:
                return prev[3]
            p = json.loads(raw)
        else:
            p = raw
        if type(p)is not dict or type(p.get('archetype'))is not dict:raise ValueError('Missing visit properties')
        p=p['archetype']
        for field,typ in bindings[name]['fields'].items():
            if typ=='list[str]':
                if type(p.get(field)) is not list or any(type(v) is not str for v in p[field]):
                    raise ValueError('Visit string list differs')
                continue
            if type(p.get(field))is not primitives.get(typ):raise ValueError('Visit field type differs')
            if typ=='float' and not isfinite(p[field]):raise ValueError('Nonfinite visit field')
        # Compare only the exact proof fields, not arbitrary graph payloads.
        current=(name,module,{f:p[f] for f in bindings[name]['fields']})
        if uid in identities and identities[uid]!=current:raise ValueError('Conflicting visit node identity')
        identities[uid]=current
        if type(raw) is str:
            validated[uid] = (name, module, raw, p)
        return p
    for row in rows:
        if len(row)!=(15 if edge_proof else 12) or type(row[11])is not int:raise ValueError('Visit row shape/rule')
        if row[11]==-1 and cert.get('origin_markers'):
            uid=node_id(row[0])
            if uid in markers or row[9] not in expected or any(v is not None for v in row[1:7]) or row[8] is not None or any(v is not None for v in row[12:]):
                raise ValueError('Invalid visit origin marker')
            markers.add(uid);identity(uid,row[9],row[10],row[7]);sources[uid]=row[9]
            continue
        if row[11] not in rules:raise ValueError('Visit row shape/rule')
        uid=node_id(row[0]);rid=row[11];rule=rules[rid]
        if row[9]!=rule['source_type']:raise ValueError('Visit source type differs')
        identity(uid,row[9],row[10],row[7])
        if rid not in probes:
            sources[uid]=row[9]
        key=(uid,rid);pairs=groups.setdefault(key,[])
        if row[1] is None:
            if key in arities or key in empty or any(x is not None for x in row[2:7]) or row[8]is not None or any(v is not None for v in row[12:]):raise ValueError('Invalid explicit empty visit path')
            empty.add(key);arities[key]=0;continue
        if key in empty:raise ValueError('Mixed empty visit path')
        target,edge=node_id(row[1]),UUID(str(row[2]))
        if (rule['hops'][0][1] is not None and row[3]!=rule['hops'][0][1]) or (rule['hops'][0][1] is None and row[3] not in expected):raise ValueError('Visit target type differs')
        props=identity(target,row[3],row[4],row[8])
        if edge_proof:
            if row[12]!=rule['hops'][0][0] or row[12] not in edge_names:
                raise ValueError('Visit edge type differs')
            identity(edge,row[12],row[13],row[14])
        if type(row[5])is not int or type(row[6])is not int or row[5]!=len(pairs)+1 or row[6]<=0:raise ValueError('Visit ordinal/arity')
        if arities.setdefault(key,row[6])!=row[6]:raise ValueError('Changing visit arity')
        for field,op,value,typ in rule['predicates']:
            val=inputs[value[1]] if value[0]=='input' else value[1]
            if op!='==' or type(val)is not primitives[typ] or props[field]!=val:raise ValueError('Visit query predicate differs')
        pairs.append((target,edge,row[3],row[4]))
    if origin not in sources or sources[origin]!=cert['source_type']:raise ValueError('Visit seed missing')
    for key,pairs in groups.items():
        if len(pairs)!=arities[key]:raise ValueError('Incomplete visit path')
        if 'exact_arity' in rules[key[1]] and len(pairs)!=rules[key[1]]['exact_arity']:raise ValueError('Native cardinality guard would fail')
    if cert.get('origin_markers') and markers!=set(sources):raise ValueError('Missing visit origin marker')
    for rid,parent in probes.items():
        if probe_stop is None:
            wanted={pair[0] for (_,r),pairs in groups.items() if r==parent for pair in pairs}
        else:
            # Mirror the SQL worklist's first-reach depth. An absent probe
            # at the cutoff must never become a cached negative answer.
            wanted, visited, frontier = set(), {origin}, {origin}
            for _ in range(probe_stop):
                targets = {pair[0] for uid in frontier for pair in groups.get((uid,parent),())}
                wanted.update(targets)
                frontier = (targets - visited).intersection(sources)
                if not frontier:
                    break
                visited.update(frontier)
        if {uid for uid,r in groups if r==rid}!=wanted:
            raise ValueError('Edge probe origin set differs from complete frontier')
    # Index once, after the original arity and probe checks. A source with
    # all guards false can have an origin marker and no applicable rules.
    actual_by_source = {}
    for source, rid in groups:
        if rid not in probes:
            actual_by_source.setdefault(source, set()).add(rid)
    for uid,name in sources.items():
        selected={rid for rid in expected[name] if all(guard_value(g,identities[uid][2],uid,inputs,groups,identities)
            for g in rules[rid].get('source_guards',()))}
        if actual_by_source.get(uid, set())!=selected:raise ValueError('Missing or false-guard visit rule branch')
    edges={uid:[] for uid in sources}
    for (uid,rid),pairs in groups.items():
        if rules[rid]['traversal']:
            edges[uid].extend(t for t,*_ in pairs)
    reached={origin};pending=[origin]
    while pending:
        for target in edges[pending.pop()]:
            if target not in sources:
                if not cert['conditional']:raise ValueError('Deterministic visit closure incomplete')
                continue  # No path/empty proof is published for pruned origins.
            if target not in reached:reached.add(target);pending.append(target)
    if reached!=set(sources):raise ValueError('Disconnected visit origin')
    for item in cert['dedup_fields']+list(cert['memo_fields'].values()):
        field=item.get('field',item.get('key_field'));seen={}
        for uid,(name,module,props) in identities.items():
            if name!=item['source_type']:continue
            key=props[field]
            if key in seen and seen[key]!=uid:raise ValueError('Private memo/dedup key is not unique')
            seen[key]=uid
    if properties is not None:
        properties.update((uid,entry[2]) for uid,entry in identities.items())
    return {k:tuple(v) for k,v in groups.items()},sources
