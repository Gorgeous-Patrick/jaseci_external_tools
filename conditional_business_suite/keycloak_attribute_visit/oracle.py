"""Independent flat-row resolver: iterative parent-chain scans, no Jac calls."""
from collections import defaultdict


def validate_fixture(fixture):
    nodes={n['id']:n for n in fixture['nodes']}
    assert len(nodes)==len(fixture['nodes'])
    parents={};owners={};member_orders=set()
    for n in nodes.values():assert n['fields']['key']==n['id']
    for e in fixture['edges']:
        s,t,k=e['source'],e['target'],e['type'];assert t in nodes
        if k=='ParentGroup':
            assert nodes[s]['type']==nodes[t]['type']=='Group' and s not in parents
            parents[s]=t
        elif k=='HasAttribute':
            assert nodes[s]['type'] in ('Group','UserAccount') and nodes[t]['type']=='Attribute'
            assert t not in owners;owners[t]=s
        elif k=='MemberOf':
            assert s=='user:0' and nodes[t]['type']=='Group'
            order=nodes[t]['fields']['port_order'];assert order not in member_orders;member_orders.add(order)
        else:assert e==dict(source='@actor',type='SuiteEntry',target='user:0')
    for start in parents:
        chain=set();key=start
        while key in parents:
            assert key not in chain,'Upstream assumes acyclic group ancestry'
            chain.add(key);key=parents[key]
    for key,n in nodes.items():
        if n['type']=='Group':
            assert parents.get(key)==n['fields']['parent_key'], 'Parent relation differs from real nullable FK'
    assert set(owners)=={k for k,n in nodes.items() if n['type']=='Attribute'}
    return dict(passed=True,nodes=len(nodes),edges=len(fixture['edges']))


def reference(fixture,operation):
    nodes={n['id']:n for n in fixture['nodes']};attrs=defaultdict(list);parents={};groups=[]
    for e in fixture['edges']:
        if e['type']=='HasAttribute':attrs[e['source']].append(e['target'])
        elif e['type']=='ParentGroup':parents[e['source']]=e['target']
        elif e['type']=='MemberOf':groups.append(e['target'])
    name=operation['body']['attribute_name'];aggregate=operation['body']['aggregate']
    def matching(owner):
        return sorted((k for k in attrs[owner] if nodes[k]['fields']['name']==name),
                      key=lambda k:nodes[k]['fields']['position'])
    local=matching('user:0');local_values=[nodes[k]['fields']['value'] for k in local]
    entries=[];reads=[]
    if local_values and not aggregate:
        return dict(values=local_values,collection_kind='list',group_entries=[],
                    parent_reads=[],user_attribute_rows=local)
    values=set(local_values)
    for group in sorted(groups,key=lambda k:nodes[k]['fields']['port_order']):
        current=group;found=set()
        while current is not None:
            entries.append(current)
            found.update(nodes[k]['fields']['value'] for k in matching(current))
            if (found and not aggregate) or current not in parents:break
            reads.append(current);current=parents[current]
        if found:
            values.update(found)
            if not aggregate:break
    return dict(values=sorted(values),collection_kind='set',group_entries=entries,
                parent_reads=reads,user_attribute_rows=local)
