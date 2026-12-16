"""255-Folder fixture for the UNCHANGED real JDrive VisibleFolderTree walker.

Setup only: balanced binary heap, two fixed trashed subtree roots, seed-controlled
names. No Jac/runtime imports, native UUID generation, sleeps or business work.
The oracle derives FIFO traversal/depth from supplied edges, then sorts report
paths as the business handler does. Counts are oracle evidence until checked
against the actual native report by the performance owner.
"""
from collections import Counter, deque
from hashlib import sha256
from pathlib import Path
from random import Random
from uuid import UUID


FOLDER_COUNT = 255
DEFAULT_SEED = 42
TRASHED_SUBTREE_ROOTS = (7, 12)
BUSINESS_SOURCE_SHA256 = {
    'server.jac': '10a7f455d7ad63c44a05e7b3667d76f017f717968e6a89bae76cdcccd5859942',
    'server.impl.jac': '0ffa9c18875036ed0eeabd40e59d94c076db7ea36601ed405be36477c2dac731',
}


def business_source_refs():
    root = Path(__file__).resolve().parents[2]
    source = root / 'reproduction/ttg-app-performance/suite-final-20261030-v1/originals/jdrive'
    refs = []
    for name, expected in BUSINESS_SOURCE_SHA256.items():
        path = source / name
        actual = sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError('Frozen real JDrive business source drift: '+name)
        refs.append(dict(path=str(path), sha256=actual))
    return refs


def jdrive_fixture(seed=DEFAULT_SEED, *, trashed_roots=TRASHED_SUBTREE_ROOTS):
    """Return importer-compatible full graph, never just the visible projection.

    Default control is fixed before timing: indices7 and12 at depth3 are
    trashed; all60 descendants below them remain untrashed physical nodes.
    All policies/repeats use seed42 and this exact control. UUIDs come solely
    from each fresh native importer, never from this fixture.
    """
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError('seed must be a uint32 integer')
    if type(trashed_roots) is not tuple or len(set(trashed_roots)) != len(trashed_roots):
        raise ValueError('trashed_roots must be a unique immutable tuple')
    if any(type(i) is not int or not 1 <= i < FOLDER_COUNT for i in trashed_roots):
        raise ValueError('only non-root existing folders may be trashed')
    rng = Random(seed)
    nodes = [dict(id=f'folder:{i}', type='Folder', fields=dict(
        name=f'folder-{rng.getrandbits(32):08x}-{i:03d}', created_at='', updated_at='',
        trashed=i in trashed_roots)) for i in range(FOLDER_COUNT)]
    edges = [dict(source='@actor', target='folder:0', type='Contains')]
    edges.extend(dict(source=f'folder:{(i-1)//2}', target=f'folder:{i}', type='Contains')
                 for i in range(1, FOLDER_COUNT))
    return dict(nodes=nodes, edges=edges, fixture_control=dict(
        seed=seed, total_folders=FOLDER_COUNT, topology='balanced_binary',
        trashed_subtree_roots=[f'folder:{i}' for i in trashed_roots],
        source='real unchanged JDrive VisibleFolderTree'))


def _graph(fixture):
    nodes = {}
    for row in fixture['nodes']:
        if row['id'] in nodes or row['type'] != 'Folder':
            raise ValueError('Duplicate/non-Folder fixture node')
        fields = row['fields']
        if set(fields) != {'name','created_at','updated_at','trashed'}:
            raise ValueError('Incomplete/extra Folder fields')
        if any(type(fields[n]) is not str for n in ('name','created_at','updated_at')) or type(fields['trashed']) is not bool:
            raise ValueError('Invalid native Folder field types')
        nodes[row['id']] = fields
    adjacent, parents = {key:[] for key in nodes}, Counter()
    attachments = []
    for edge in fixture['edges']:
        source, target = edge['source'], edge['target']
        if edge['type'] != 'Contains' or target not in nodes:
            raise ValueError('Unexpected containment topology')
        if source == '@actor':
            attachments.append(target)
        elif source in nodes:
            adjacent[source].append(target); parents[target] += 1
        else:
            raise ValueError('Unknown edge endpoint')
    if attachments != ['folder:0'] or parents['folder:0']:
        raise ValueError('Exact actor->folder:0 attachment required')
    if any(parents[key] != 1 for key in nodes if key != 'folder:0'):
        raise ValueError('Full fixture must be a rooted tree, no missing/duplicate parents')
    return nodes, adjacent


def _walk(nodes, adjacent, *, visible):
    queue = deque([('folder:0', 0, nodes['folder:0']['name'])])
    visited, result = set(), []
    while queue:
        key, depth, path = queue.popleft()
        if key in visited:
            raise ValueError('Repeated node/cycle in fixture')
        visited.add(key); result.append((key, depth, path))
        for child in adjacent[key]:
            if not visible or not nodes[child]['trashed']:
                queue.append((child, depth+1, path+'/'+nodes[child]['name']))
    return result


def jdrive_expected(fixture, mapping):
    """Exact original business report plus separate edge-derived FIFO evidence.

    walker_origin_keys is the ordered logical-ID FIFO list; unique_folder_origins
    is its count. max_depth counts containment edges from the starting Folder
    (depth0), excluding actorRoot. Native mapping may change on every workflow.
    """
    nodes, adjacent = _graph(fixture)
    full = _walk(nodes, adjacent, visible=False)
    if len(full) != len(nodes):
        raise ValueError('Disconnected/unreachable physical fixture nodes')
    if set(mapping) != set(nodes) or len(set(mapping.values())) != len(nodes):
        raise ValueError('Exact one-to-one fresh native mapping required')
    for value in mapping.values():
        if type(value) is not str or UUID(value).hex != value:
            raise ValueError('Expected native32-hex UUID mapping')
    fifo = _walk(nodes, adjacent, visible=True)
    entries = [dict(id=mapping[key], name=nodes[key]['name'], depth=depth, path=path)
               for key,depth,path in fifo]
    entries.sort(key=lambda entry:entry['path'])
    visible_ids = {key for key,_,_ in fifo}
    pruned = [key for key,_,_ in full if key not in visible_ids]
    leaves = [key for key,_,_ in fifo if not any(not nodes[c]['trashed'] for c in adjacent[key])]
    return dict(reports=[dict(id=mapping['folder:0'], entries=entries)],
        walker_origin_keys=[key for key,_,_ in fifo],
        actual_edge_derived_origins=[key for key,_,_ in fifo],
        unique_folder_origins=len(fifo), max_depth=max(depth for _,depth,_ in fifo),
        full_folder_count=len(nodes), full_edge_count=len(fixture['edges']),
        full_max_depth=max(depth for _,depth,_ in full),
        trashed_count=sum(row['trashed'] for row in nodes.values()),
        pruned_count=len(pruned), pruned_keys=pruned,
        visible_terminal_origins=leaves,
        depth_scope='Folder depth0; edges on actual fixture paths, actorRoot excluded')


def self_check():
    """Small pure controls, not a compiler/native acceptance or timed workload."""
    fixture = jdrive_fixture()
    mapping = {node['id']:UUID(int=i+1).hex for i,node in enumerate(fixture['nodes'])}
    expected = jdrive_expected(fixture,mapping)
    assert len(fixture['nodes']) == len(fixture['edges']) == 255
    assert (expected['unique_folder_origins'],expected['pruned_count'],expected['trashed_count']) == (193,62,2)
    assert expected['max_depth'] == expected['full_max_depth'] == 7
    assert len(expected['visible_terminal_origins']) == 96
    assert fixture == jdrive_fixture(42)
    assert fixture != jdrive_fixture(43)
    assert jdrive_expected(jdrive_fixture(42,trashed_roots=()),mapping)['unique_folder_origins'] == 255
    assert [e['path'] for e in expected['reports'][0]['entries']] == sorted(e['path'] for e in expected['reports'][0]['entries'])
    assert set(expected['walker_origin_keys']).isdisjoint(expected['pruned_keys'])
    assert 'folder:7' in expected['pruned_keys'] and 'folder:12' in expected['pruned_keys']
    assert any(not node['fields']['trashed'] and node['id'] in expected['pruned_keys'] for node in fixture['nodes'])
    return dict(passed=True,folders=255,contains_edges=255,visible=193,trashed=2,
                pruned=62,visible_max_depth=7,visible_terminal_origins=96,
                business_sources=business_source_refs())


if __name__ == '__main__':
    import json
    print(json.dumps(self_check(),indent=2))
