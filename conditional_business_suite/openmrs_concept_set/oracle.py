"""Independent iterative relational-row oracle, not a Jac traversal emulator."""
from collections import defaultdict


def validate_fixture(fixture):
    nodes={n['id']:n for n in fixture['nodes']}
    assert len(nodes)==len(fixture['nodes'])
    parents=defaultdict(list);children=defaultdict(list)
    for e in fixture['edges']:
        assert e['target'] in nodes and (e['source']=='@actor' or e['source'] in nodes)
        if e['type']=='HasMember':
            assert nodes[e['source']]['type']=='Concept' and nodes[e['target']]['type']=='ConceptMember'
            parents[e['target']].append(e['source'])
        elif e['type']=='MemberConcept':
            assert nodes[e['source']]['type']=='ConceptMember' and nodes[e['target']]['type']=='Concept'
            children[e['source']].append(e['target'])
        else: assert e==dict(source='@actor',type='SuiteEntry',target='set:0')
    weights=defaultdict(set)
    for key,n in nodes.items():
        assert n['fields']['key']==key
        if n['type']=='ConceptMember':
            assert len(parents[key])==len(children[key])==1
            parent=parents[key][0];weight=n['fields']['sort_weight']
            assert weight not in weights[parent], 'Tied DAO order is outside exact-order fixture subset'
            weights[parent].add(weight)
        else:
            assert n['type']=='Concept' and type(n['fields']['is_set']) is bool
    return dict(passed=True,nodes=len(nodes),edges=len(fixture['edges']))


def reference(fixture, operation):
    nodes={n['id']:n for n in fixture['nodes']};rows=defaultdict(list);targets={}
    for e in fixture['edges']:
        if e['type']=='HasMember':rows[e['source']].append(e['target'])
        if e['type']=='MemberConcept':targets[e['source']]=e['target']
    result=[];expanded=[];members=[];seen=set()
    # Stack events append an occurrence BEFORE possibly expanding its child.
    stack=[('expand',operation['target_key'])]
    while stack:
        kind,key=stack.pop()
        if kind=='member':
            child=targets[key];members.append(key);result.append(child)
            if nodes[child]['fields']['is_set']:stack.append(('expand',child))
        elif key not in seen:
            seen.add(key);expanded.append(key)
            ordered=sorted(rows[key],key=lambda r:nodes[r]['fields']['sort_weight'])
            stack.extend(('member',r) for r in reversed(ordered))
    return dict(concepts=result,expanded=expanded,member_rows=members,membership_lookups=len(expanded))
