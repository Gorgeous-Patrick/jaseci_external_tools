import copy
import tempfile
import unittest
from .fixtures import make_fixture, operations
from .oracle import reference, validate_fixture, reachable
from .prepare import adapter


class RoleTests(unittest.TestCase):
    def test_direct_equality_has_no_composite_access(self):
        self.assertEqual(reference(make_fixture('small'),operations('small')[0]),
            dict(has_role=True,visited=[],composite_checks=[]))

    def test_direct_child_membership_precedes_recursion(self):
        r=reference(make_fixture('small'),operations('small')[1])
        self.assertTrue(r['has_role']);self.assertEqual(r['visited'],['role:0'])
        self.assertEqual(r['composite_checks'],['role:0'])

    def test_all_scales_nested_and_miss_agree_with_independent_bfs(self):
        for scale in ('small','moderate','larger'):
            f=make_fixture(scale);validate_fixture(f)
            for op in operations(scale):
                r=reference(f,op)
                self.assertEqual(r['has_role'],reachable(f,op['target_key'],op['body']['target_role']))
                self.assertEqual(len(r['visited']),len(set(r['visited'])))
            self.assertFalse(reference(f,operations(scale)[3])['has_role'])

    def test_leaf_is_not_added_by_anymatch_guard(self):
        f=make_fixture('small');r=reference(f,operations('small')[3])
        parents={e['source'] for e in f['edges'] if e['type']=='Composite'}
        self.assertTrue(set(r['visited'])<=parents)
        self.assertGreater(len(r['composite_checks']),len(r['visited']))

    def test_no_stored_composite_boolean_and_order_independent_fixture(self):
        f=make_fixture('small');op=operations('small')[2]
        other=copy.deepcopy(f);other['edges'].reverse()
        self.assertEqual(reference(f,op),reference(other,op))
        other['nodes'][0]['fields']['is_composite']=True
        with self.assertRaises(AssertionError):validate_fixture(other)

    def test_prepare_and_boolean_or_trace_corruption_rejected(self):
        a=adapter(scale='small')
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(len(a.prepare_case(a.app,a.scale,a.seed,d)['operations']),4)
        class Client:
            def one_report(self,x):return x
        op=a.operations[-1];r=reference(a.fixture,op);a.compare(Client(),op,r)
        r['has_role']=True
        with self.assertRaises(AssertionError):a.compare(Client(),op,r)
