"""Independent explicit-stack DFS plus a separate reachability truth check."""
from collections import defaultdict, deque


def validate_fixture(fixture):
    nodes={n['id']:n for n in fixture['nodes']};pairs=set();ordinals=set()
    assert len(nodes)==len(fixture['nodes'])
    for key,n in nodes.items():
        assert n['type']=='Role' and n['fields']['key']==key
        assert n['fields']['ordinal'] not in ordinals;ordinals.add(n['fields']['ordinal'])
        assert 'is_composite' not in n['fields']
    for e in fixture['edges']:
        if e['type']=='SuiteEntry':assert e==dict(source='@actor',type='SuiteEntry',target='role:0')
        else:
            assert e['type']=='Composite' and e['source'] in nodes and e['target'] in nodes
            pair=(e['source'],e['target']);assert pair not in pairs;pairs.add(pair)
    return dict(passed=True,nodes=len(nodes),edges=len(fixture['edges']))


def reachable(fixture,start,target):
    adjacency=defaultdict(set)
    for e in fixture['edges']:
        if e['type']=='Composite':adjacency[e['source']].add(e['target'])
    queue=deque([start]);seen=set()
    while queue:
        key=queue.popleft()
        if key==target:return True
        if key not in seen:seen.add(key);queue.extend(adjacency[key]-seen)
    return False


def reference(fixture,operation):
    nodes={n['id']:n for n in fixture['nodes']};adjacency=defaultdict(list)
    for e in fixture['edges']:
        if e['type']=='Composite':adjacency[e['source']].append(e['target'])
    for children in adjacency.values():children.sort(key=lambda k:nodes[k]['fields']['ordinal'])
    start=operation['target_key'];target=operation['body']['target_role'];visited=[];seen=set();checks=[]
    if start==target:return dict(has_role=True,visited=[],composite_checks=[])
    # Enter frames implement the visited test; next frames test child
    # isComposite BEFORE invoking its recursive helper, exactly as anyMatch.
    stack=[('enter',start,0)];found=False
    while stack and not found:
        kind,key,index=stack.pop()
        if kind=='enter':
            if key in seen:continue
            seen.add(key);visited.append(key);checks.append(key)
            children=adjacency[key]
            if not children:continue
            if target in children:found=True;break
            stack.append(('next',key,0))
        else:
            children=adjacency[key]
            if index==len(children):continue
            child=children[index];checks.append(child)
            stack.append(('next',key,index+1))
            if adjacency[child]:stack.append(('enter',child,0))
    assert found==reachable(fixture,start,target)
    return dict(has_role=found,visited=visited,composite_checks=checks)
