"""Independent finite ancestry specification; no Jac, cache or visit engine."""
from collections import Counter, defaultdict
from .fixtures import ADMIN


def validate_fixture(fixture):
    nodes = {r['id']: r for r in fixture['nodes']}
    assert len(nodes) == len(fixture['nodes'])
    assert all(r['fields']['key'] == r['id'] for r in nodes.values())
    signature = [(e['source'], e['type'], e['target']) for e in fixture['edges']]
    assert len(set(signature)) == len(signature)
    parents, policies, checked = defaultdict(list), Counter(), Counter()
    types = {'HasPolicy': ('Community', 'AdminPolicy'), 'ParentCommunity': ('Community', 'Community'),
             'ChecksCommunity': ('AdminBatch', 'Community'), 'SuiteEntry': ('Root', 'AdminBatch')}
    for e in fixture['edges']:
        s, t, kind = e['source'], e['target'], e['type']
        assert kind in types and t in nodes and (s == '@actor' or s in nodes)
        assert ('Root' if s == '@actor' else nodes[s]['type'], nodes[t]['type']) == types[kind]
        if kind == 'ParentCommunity':
            parents[s].append(t)
        elif kind == 'HasPolicy':
            policies[t] += 1
        elif kind == 'ChecksCommunity':
            checked[s] += 1
    communities = [k for k, r in nodes.items() if r['type'] == 'Community']
    assert len({nodes[k]['fields']['position'] for k in communities}) == len(communities)
    for key in communities:
        assert len(parents[key]) <= 1
        seen, current = set(), key
        while current is not None:
            assert current not in seen, 'Subset requires acyclic single-parent hierarchy'
            seen.add(current)
            current = parents[current][0] if parents[current] else None
    for key, row in nodes.items():
        fields = row['fields']
        if row['type'] == 'AdminPolicy':
            assert policies[key] == 1 and fields['group_id'] is None
            assert isinstance(fields['subject'], str) and fields['subject']
            assert type(fields['action']) is int
            assert all(type(fields[k]) is int for k in ('start_day', 'end_day'))
            assert type(fields['has_start']) is bool and type(fields['has_end']) is bool
            assert fields['has_start'] or fields['start_day'] == 0
            assert fields['has_end'] or fields['end_day'] == 0
        elif row['type'] == 'AdminBatch':
            assert checked[key] > 0
    return dict(nodes=len(nodes), edges=len(signature), communities=len(communities),
                node_types=dict(Counter(r['type'] for r in nodes.values())),
                edge_types=dict(Counter(e['type'] for e in fixture['edges'])))


def reference(fixture, operation):
    validate_fixture(fixture)
    nodes = {r['id']: r for r in fixture['nodes']}
    adjacent = defaultdict(list)
    for edge in fixture['edges']:
        adjacent[(edge['source'], edge['type'])].append(edge['target'])
    targets = sorted(adjacent[(operation['target_key'], 'ChecksCommunity')],
                     key=lambda k: nodes[k]['fields']['position'])
    user, today = operation['body']['user'], operation['body']['today']
    rows = []
    for target in targets:
        current, chain = target, []
        while current is not None:
            chain.append(current)
            p = adjacent[(current, 'ParentCommunity')]
            current = p[0] if p else None
        applicable = [nodes[p]['fields'] for ancestor in chain for p in adjacent[(ancestor, 'HasPolicy')]]
        allowed = any(p['action'] == ADMIN and p['subject'] == user
                      and (not p['has_start'] or p['start_day'] <= today)
                      and (not p['has_end'] or today <= p['end_day']) for p in applicable)
        rows.append({'key': target, 'admin': allowed})
    return {'rows': rows}
