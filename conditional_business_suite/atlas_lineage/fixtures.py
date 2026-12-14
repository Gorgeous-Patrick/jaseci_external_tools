"""Actual Atlas dataset/process and relationship records; no traversal answers."""
import random
import uuid

NAMESPACE = uuid.UUID('46c9c264-247e-4d4c-94a8-7045cedc7dbe')


def guid(key, seed=42):
    return str(uuid.uuid5(NAMESPACE, f'{seed}:{key}'))


def make_fixture(scale='larger', seed=42):
    if scale not in ('small', 'larger') or seed != 42:
        raise ValueError('Declared scales small/larger, seed42 only')
    main_count, alternate_count, extra = (5, 3, 3) if scale == 'small' else (48, 16, 31)
    nodes, edges = [], []

    def entity(key, kind):
        nodes.append(dict(id=key, type=kind, fields=dict(
            key=key, guid=guid(key, seed), type_name='Dataset' if kind == 'AtlasDataset' else 'Process',
            name=key, qualified_name='atlas_fixture/' + key, status='ACTIVE')))

    for group, count in (('main', main_count), ('alternate', alternate_count)):
        for i in range(count):
            entity(f'dataset:{group}:{i}', 'AtlasDataset')
    entity('dataset:isolated', 'AtlasDataset')
    edges.append(dict(source='@actor', type='SuiteEntry', target='dataset:main:0'))
    processes = []

    def process(inputs, outputs):
        key = f'process:{len(processes)}'
        processes.append(key)
        entity(key, 'AtlasProcess')
        for label, datasets in (('input', inputs), ('output', outputs)):
            for i, dataset in enumerate(datasets):
                relation = f'relation:{key}:{label}:{i}'
                edges.append(dict(source=key,
                    type='AtlasProcessInput' if label == 'input' else 'AtlasProcessOutput',
                    target=dataset, fields=dict(key=relation, guid=guid(relation, seed),
                        process_guid=guid(key, seed), dataset_guid=guid(dataset, seed))))

    # Two genuine dataset/process strongly connected components.
    for group, count in (('main', main_count), ('alternate', alternate_count)):
        for i in range(count):
            incoming = [f'dataset:{group}:{i}']
            if group == 'main' and i == 0:
                incoming.append('dataset:main:2')  # A shared process, not a stored shortcut.
            process(incoming, [f'dataset:{group}:{(i + 1) % count}'])
    process(['dataset:main:0'], ['dataset:main:0'])  # Real business self-loop via a process.
    for i in range(extra):
        # Forward branches share endpoints; last branch connects into the second SCC.
        target = 'dataset:alternate:0' if i == extra - 1 else f'dataset:main:{(i + 3) % main_count}'
        process([f'dataset:main:{i % main_count}'], [target])
    rng = random.Random(seed)
    rng.shuffle(nodes)
    rng.shuffle(edges)
    return dict(nodes=nodes, edges=edges, metadata=dict(
        scale=scale, seed=seed, constructed_fixture=True, dataset_count=main_count + alternate_count + 1,
        process_count=len(processes), relationship_rows=sum(e['type'] != 'SuiteEntry' for e in edges),
        direction='OUTPUT', depth=0, depth_semantics='Atlas V2 zero means unbounded hops',
        lineage_using_gremlin=False, lineage_on_demand=False, lineage_max_node_count=9000,
        cycles=True, self_loop=True, shared_process=True, disconnected_empty_root=True,
        cache_scope='Fresh request visited state; native object/query caches remain',
        header_subset=['guid', 'typeName', 'name', 'attributes.qualifiedName', 'status']))


def operations():
    return [dict(op_id=name, walker='AtlasLineageRead', target_key=key, body={}) for name, key in (
        ('cyclic_root', 'dataset:main:0'), ('alternate_scc', 'dataset:alternate:0'),
        ('isolated', 'dataset:isolated'))]
