"""Constructed distributions declared before timing, not production frequencies."""
import random

ADMIN = 11
USER = 'eperson:fixture-user'
TODAY = 100


def operations():
    return [dict(op_id=name, target_key='batch:' + name, walker='AdminBatchRead',
                 body={'user': USER, 'today': TODAY})
            for name in ('mostly_local', 'deep_grant', 'all_miss')]


def make_fixture(scale='larger', seed=42):
    if scale not in ('small', 'larger') or seed != 42:
        raise ValueError('Declared small/larger, seed42 only')
    width, rare, controls, depth = (16, 1, 3, 3) if scale == 'small' else (64, 2, 8, 4)
    nodes, edges = [], []
    position = 0

    def node(key, kind, **fields):
        nodes.append(dict(id=key, type=kind, fields=dict(key=key, **fields)))

    def edge(source, kind, target):
        edges.append(dict(source=source, type=kind, target=target))

    def community(key, grant=False, invalid=None):
        nonlocal position
        node(key, 'Community', name=key, position=position)
        position += 1
        # One policy row per community. No inflated fanout to burden baseline.
        subject = USER if grant or invalid else 'eperson:other-user'
        start, end = (None, None)
        if grant and position % 3 == 0:
            start, end = TODAY, TODAY  # Both endpoints inclusive upstream.
        if invalid == 'expired':
            end = TODAY - 1
        elif invalid == 'future':
            start = TODAY + 1
        policy = 'policy:' + key
        node(policy, 'AdminPolicy', action=ADMIN, subject=subject, group_id=None,
             has_start=start is not None, start_day=start if start is not None else 0,
             has_end=end is not None, end_day=end if end is not None else 0)
        edge(key, 'HasPolicy', policy)

    for op in operations():
        node(op['target_key'], 'AdminBatch', name=op['op_id'])
        edge('@actor', 'SuiteEntry', op['target_key'])
    community('community:local:parent', grant=True)
    for i in range(width):
        key = f'community:local:{i}'
        community(key, grant=i < width-rare)
        edge('batch:mostly_local', 'ChecksCommunity', key)
        # Every target has a real parent, including those that short-circuit.
        edge(key, 'ParentCommunity', 'community:local:parent')
    for name in ('deep_grant', 'all_miss'):
        root = f'community:{name}:root'
        community(root, grant=name == 'deep_grant', invalid='expired' if name == 'all_miss' else None)
        for branch in range(controls):
            previous = None
            for level in range(depth):
                key = f'community:{name}:{branch}:{level}'
                community(key, invalid='future' if name == 'all_miss' and level == 1 else None)
                if previous is None:
                    edge('batch:' + name, 'ChecksCommunity', key)
                else:
                    edge(previous, 'ParentCommunity', key)
                previous = key
            edge(previous, 'ParentCommunity', root)
    rng = random.Random(seed)
    rng.shuffle(nodes)
    rng.shuffle(edges)
    return dict(nodes=nodes, edges=edges, metadata=dict(
        generator='dspace-community-admin-v1', scale=scale, seed=seed,
        constructed_distribution=True, production_frequency_claim=False,
        mostly_local_targets=width, mostly_local_direct_grants=width-rare,
        mostly_local_initial_fallbacks=rare, control_targets=controls, control_parent_hops=depth,
        logical_today=TODAY, user=USER, system_admin=False, read_only_context=True,
        policy_rows_per_community=1, nodes=len(nodes), edges=len(edges)))
