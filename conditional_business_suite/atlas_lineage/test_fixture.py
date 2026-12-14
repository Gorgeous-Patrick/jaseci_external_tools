"""Pure checks only; no Jac imports, compilation, database, or native launch."""
from collections import deque
from copy import deepcopy
import random
import unittest

from .fixtures import make_fixture, operations, guid
from .oracle import reference, validate_fixture
from .app.assemble import assemble


def port_fifo_model(fixture, operation):
    """Test-only scheduler model using actual fixture records, never production."""
    nodes = {n['id']: n for n in fixture['nodes']}
    queue, seen, headers, relations = deque([nodes[operation['target_key']]]), set(), [], []
    while queue:
        row = queue.popleft()
        if row['type'] == 'AtlasDataset':
            fields = row['fields']
            if fields['guid'] in seen:
                continue
            seen.add(fields['guid'])
            headers.append(fields)
            for edge in fixture['edges']:
                if edge['type'] == 'AtlasProcessInput' and edge['target'] == row['id']:
                    queue.extend((edge, nodes[edge['source']]))
        elif row['type'] == 'AtlasProcess':
            headers.append(row['fields'])
            for edge in fixture['edges']:
                if edge['type'] == 'AtlasProcessOutput' and edge['source'] == row['id']:
                    queue.extend((edge, nodes[edge['target']]))
        else:
            fields = row['fields']
            a, b = fields['process_guid'], fields['dataset_guid']
            if row['type'] == 'AtlasProcessInput':
                a, b = b, a
            relations.append(dict(fromEntityId=a, toEntityId=b, relationshipId=fields['guid']))
    return assemble(nodes[operation['target_key']]['fields']['guid'], headers, relations)


class AtlasFixtureTests(unittest.TestCase):
    def test_counts_and_independent_dfs_fifo_equivalence(self):
        for scale, counts in (('small', (21, 26, 25)), ('larger', (161, 194, 193))):
            fixture = make_fixture(scale)
            shape = validate_fixture(fixture)
            self.assertEqual((shape['nodes'], shape['edges'], shape['relationships']), counts)
            outputs = {op['op_id']: reference(fixture, op) for op in operations()}
            self.assertEqual(len(outputs['cyclic_root']['guidEntityMap']), counts[0] - 1)
            self.assertEqual(len(outputs['cyclic_root']['relations']), counts[2])
            self.assertLess(len(outputs['alternate_scc']['relations']), counts[2])
            self.assertEqual(outputs['isolated']['guidEntityMap'], {})
            self.assertEqual(outputs['isolated']['relations'], [])
            for op in operations():
                self.assertEqual(port_fifo_model(fixture, op), outputs[op['op_id']])
            # Self-loop survives as its two real process relationships.
            process_key = 'process:8' if scale == 'small' else 'process:64'
            triples = {(r['fromEntityId'], r['toEntityId']) for r in outputs['cyclic_root']['relations']}
            self.assertIn((guid('dataset:main:0'), guid(process_key)), triples)
            self.assertIn((guid(process_key), guid('dataset:main:0')), triples)

    def test_result_ignores_storage_iteration_order(self):
        fixture = make_fixture('small')
        original = [reference(fixture, op) for op in operations()]
        for seed in range(6):
            random.Random(seed).shuffle(fixture['nodes'])
            random.Random(seed + 10).shuffle(fixture['edges'])
            self.assertEqual([reference(fixture, op) for op in operations()], original)
            self.assertEqual([port_fifo_model(fixture, op) for op in operations()], original)

    def test_invalid_identity_and_nonproductive_process_rejected(self):
        fixture = make_fixture('small')
        bad_fk = deepcopy(fixture)
        next(e for e in bad_fk['edges'] if 'fields' in e)['fields']['dataset_guid'] = guid('wrong')
        with self.assertRaises(AssertionError):
            validate_fixture(bad_fk)
        no_output = deepcopy(fixture)
        no_output['edges'] = [e for e in no_output['edges'] if not
            (e['source'] == 'process:0' and e['type'] == 'AtlasProcessOutput')]
        with self.assertRaises(AssertionError):
            validate_fixture(no_output)
        duplicate_guid = deepcopy(fixture)
        edges = [e for e in duplicate_guid['edges'] if 'fields' in e]
        edges[0]['fields']['guid'] = edges[1]['fields']['guid']
        with self.assertRaises(AssertionError):
            validate_fixture(duplicate_guid)

    def test_projected_headers_follow_records_and_no_root_insertion(self):
        fixture = make_fixture('small')
        row = next(n for n in fixture['nodes'] if n['id'] == 'dataset:main:0')
        row['fields']['name'] = 'changed actual header'
        op = operations()[0]
        result = reference(fixture, op)
        self.assertEqual(result['guidEntityMap'][row['fields']['guid']]['name'], 'changed actual header')
        self.assertEqual(port_fifo_model(fixture, op), result)
        self.assertEqual(assemble(guid('dataset:isolated'), [row['fields']], [])['guidEntityMap'], {})


if __name__ == '__main__':
    unittest.main()
