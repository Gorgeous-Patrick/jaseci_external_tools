import copy
import importlib.util
from pathlib import Path
import random
import unittest
from .fixtures import ADMIN, USER, make_fixture, operations
from .oracle import reference, validate_fixture
from .upstream_model import ReadOnlyContext, run


class DSpaceSubsetTests(unittest.TestCase):
    def test_date_encoding_preserves_original_business_fixture(self):
        source = Path(__file__).resolve().parents[3] / 'reproduction/visitweave-dspace-20261214/original-source-v1/fixtures.py'
        spec = importlib.util.spec_from_file_location('_original_dspace_fixture', source)
        original = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(original)
        for scale in ('small', 'larger'):
            decoded = copy.deepcopy(make_fixture(scale))
            for node in decoded['nodes']:
                if node['type'] == 'AdminPolicy':
                    fields = node['fields']
                    fields['start_day'] = fields['start_day'] if fields.pop('has_start') else None
                    fields['end_day'] = fields['end_day'] if fields.pop('has_end') else None
            self.assertEqual(decoded, original.make_fixture(scale))

    def test_constructed_shapes_and_independent_output(self):
        for scale in ('small', 'larger'):
            fixture = make_fixture(scale)
            validate_fixture(fixture)
            for op in operations():
                expected = reference(fixture, op)
                recursive, a = run(fixture, op)
                visited, b = run(fixture, op, visit_model=True)
                self.assertEqual(expected, recursive)
                self.assertEqual(expected, visited)
                self.assertEqual(a.cache, b.cache)
                self.assertEqual(a.trace, b.trace)
                self.assertEqual(expected, run(fixture, op)[0])  # Fresh request context.
                self.assertTrue(all(r['admin'] == (op['op_id'] != 'all_miss') for r in expected['rows']))

    def test_storage_orders(self):
        for seed in range(6):
            fixture = make_fixture()
            random.Random(seed).shuffle(fixture['nodes'])
            random.Random(seed + 12).shuffle(fixture['edges'])
            for op in operations():
                self.assertEqual(reference(fixture, op), run(fixture, op, visit_model=True)[0])

    def test_low_branch_declared_before_timing(self):
        fixture = make_fixture()
        _, context = run(fixture, operations()[0])
        self.assertEqual(sum(k == 'policies' for k, _ in context.trace), 65)
        self.assertEqual(sum(k == 'parent' for k, _ in context.trace), 2)
        self.assertEqual(sum(k == 'cache' for k, _ in context.trace), 1)
        self.assertEqual(fixture['metadata']['mostly_local_initial_fallbacks'], 2)

    def test_cache_true_and_false_and_request_reset(self):
        fixture = make_fixture()
        for op in operations()[1:]:
            _, context = run(fixture, op)
            self.assertEqual(sum(k == 'cache' for k, _ in context.trace), 7)
            key = next(k for k, _, _ in context.cache)
            old = len(context.trace)
            self.assertEqual(context.is_admin(key), context.cache[context.cache_key(key)])
            self.assertEqual(context.trace[old:], [('cache', key)])
            fresh = ReadOnlyContext(fixture, USER, 100)
            self.assertEqual(fresh.cache, {})

    def test_date_boundaries_subject_and_action(self):
        fixture = make_fixture('small')
        key = 'community:local:parent'
        policy = next(n['fields'] for n in fixture['nodes'] if n['id'] == 'policy:' + key)
        policy.update(has_start=True, start_day=100, has_end=True, end_day=100)
        for today, expected in ((99, False), (100, True), (101, False)):
            self.assertEqual(ReadOnlyContext(fixture, USER, today).is_admin(key), expected)
        policy.update(has_start=False, start_day=0, has_end=False, end_day=0)
        self.assertTrue(ReadOnlyContext(fixture, USER, 100).is_admin(key))
        policy.update(has_start=True, start_day=0)
        self.assertFalse(ReadOnlyContext(fixture, USER, -1).is_admin(key))
        self.assertTrue(ReadOnlyContext(fixture, USER, 0).is_admin(key))
        policy.update(has_start=False, start_day=0, has_end=True, end_day=0)
        self.assertTrue(ReadOnlyContext(fixture, USER, 0).is_admin(key))
        self.assertFalse(ReadOnlyContext(fixture, USER, 1).is_admin(key))
        policy.update(has_end=False, end_day=0)
        self.assertFalse(ReadOnlyContext(fixture, 'eperson:unrelated', 100).is_admin(key))
        policy['action'] = ADMIN - 1
        self.assertFalse(ReadOnlyContext(fixture, USER, 100).is_admin(key))

    def test_topology_declines(self):
        fixture = make_fixture('small')
        bad = copy.deepcopy(fixture)
        bad['edges'].append(dict(source='community:local:parent', type='ParentCommunity', target='community:local:0'))
        with self.assertRaises(AssertionError): validate_fixture(bad)
        bad = copy.deepcopy(fixture)
        bad['edges'].append(dict(source='community:local:0', type='ParentCommunity', target='community:deep_grant:root'))
        with self.assertRaises(AssertionError): validate_fixture(bad)
        bad = copy.deepcopy(fixture)
        bad['edges'].append(copy.deepcopy(bad['edges'][0]))
        with self.assertRaises(AssertionError): validate_fixture(bad)
        bad = copy.deepcopy(fixture)
        next(n for n in bad['nodes'] if n['type'] == 'AdminPolicy')['fields']['group_id'] = 'group:excluded'
        with self.assertRaises(AssertionError): validate_fixture(bad)


if __name__ == '__main__':
    unittest.main()
