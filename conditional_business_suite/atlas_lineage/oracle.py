"""Independent upstream-style iterative DFS over actual fixture records.

No importer mapping, Jac object, application assembler, cached answer or
precomputed reachability is used. Sets/maps are normalized only in the result.
"""
from collections import defaultdict
import uuid


def validate_fixture(fixture):
    nodes = {row['id']: row for row in fixture['nodes']}
    assert len(nodes) == len(fixture['nodes'])
    assert len(nodes) <= 512, 'Declared dataset/process node budget'
    guids = {n['fields']['guid'] for n in nodes.values()}
    assert len(guids) == len(nodes)
    inputs, outputs = defaultdict(list), defaultdict(list)
    signatures, relation_guids = set(), set()
    suite_entries = 0
    for edge in fixture['edges']:
        signature = edge['source'], edge['type'], edge['target']
        assert signature not in signatures, 'One relationship per process/type/dataset'
        signatures.add(signature)
        if edge['type'] == 'SuiteEntry':
            assert edge == dict(source='@actor', type='SuiteEntry', target='dataset:main:0')
            suite_entries += 1
            continue
        assert edge['type'] in ('AtlasProcessInput', 'AtlasProcessOutput')
        assert edge['source'] in nodes and edge['target'] in nodes
        assert nodes[edge['source']]['type'] == 'AtlasProcess'
        assert nodes[edge['target']]['type'] == 'AtlasDataset'
        fields = edge['fields']
        assert set(fields) == {'key', 'guid', 'process_guid', 'dataset_guid'}
        assert str(uuid.UUID(fields['guid'])) == fields['guid']
        assert fields['guid'] not in guids | relation_guids
        relation_guids.add(fields['guid'])
        assert fields['process_guid'] == nodes[edge['source']]['fields']['guid']
        assert fields['dataset_guid'] == nodes[edge['target']]['fields']['guid']
        (inputs if edge['type'] == 'AtlasProcessInput' else outputs)[edge['source']].append(edge)
    assert suite_entries == 1
    for key, node in nodes.items():
        fields = node['fields']
        assert fields['key'] == key and str(uuid.UUID(fields['guid'])) == fields['guid']
        assert node['type'] in ('AtlasDataset', 'AtlasProcess')
        assert set(fields) == {'key', 'guid', 'type_name', 'name', 'qualified_name', 'status'}
        assert fields['type_name'] == ('Dataset' if node['type'] == 'AtlasDataset' else 'Process')
        assert fields['status'] == 'ACTIVE'
        if node['type'] == 'AtlasProcess':
            assert inputs[key] and outputs[key], 'Declared subset requires productive processes'
    assert len(relation_guids) < 1024 < 9000, 'Atlas relation cap must remain inactive'
    return dict(passed=True, nodes=len(nodes), edges=len(fixture['edges']), relationships=len(relation_guids))


def reference(fixture, operation):
    validate_fixture(fixture)
    assert operation['walker'] == 'AtlasLineageRead' and operation['body'] == {}
    nodes = {n['id']: n for n in fixture['nodes']}
    root = operation['target_key']
    assert nodes[root]['type'] == 'AtlasDataset'
    incoming, outgoing = defaultdict(list), defaultdict(list)
    for edge in fixture['edges']:
        if edge['type'] == 'AtlasProcessInput':
            incoming[edge['target']].append(edge)
        elif edge['type'] == 'AtlasProcessOutput':
            outgoing[edge['source']].append(edge)
    seen, relations, included = {root}, set(), set()

    def pairs(dataset):
        for input_edge in incoming[dataset]:
            process = input_edge['source']
            for output_edge in outgoing[process]:
                yield input_edge, process, output_edge, output_edge['target']

    # Iterator frames emulate upstream DFS: emit both edges before recursive descent.
    stack = [(root, iter(pairs(root)))]
    while stack:
        dataset, iterator = stack[-1]
        pair = next(iterator, None)
        if pair is None:
            stack.pop()
            continue
        input_edge, process, output_edge, target = pair
        d, p, t = (nodes[k]['fields']['guid'] for k in (dataset, process, target))
        relations.add((d, p, input_edge['fields']['guid']))
        relations.add((p, t, output_edge['fields']['guid']))
        included.update((dataset, process, target))
        if target not in seen:
            seen.add(target)
            stack.append((target, iter(pairs(target))))
    headers = {}
    for key in included:
        row = nodes[key]['fields']
        headers[row['guid']] = dict(guid=row['guid'], typeName=row['type_name'], name=row['name'],
            attributes=dict(qualifiedName=row['qualified_name']), status=row['status'])
    return dict(baseEntityGuid=nodes[root]['fields']['guid'], lineageDirection='OUTPUT', lineageDepth=0,
        guidEntityMap={key: headers[key] for key in sorted(headers)},
        relations=[dict(fromEntityId=a, toEntityId=b, relationshipId=r) for a, b, r in sorted(relations)])
