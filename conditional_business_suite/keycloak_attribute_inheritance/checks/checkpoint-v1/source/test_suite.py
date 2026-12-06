import copy
import tempfile
import unittest
from .fixtures import make_fixture, operations
from .oracle import reference, validate_fixture
from .prepare import adapter


class AttributeTests(unittest.TestCase):
    def test_user_local_list_precedence_keeps_duplicates(self):
        r=reference(make_fixture('small'),operations()[0])
        self.assertEqual(r['values'],['en','en','fr'])
        self.assertEqual(r['collection_kind'],'list')
        self.assertEqual(r['group_entries'],[])

    def test_near_hit_queries_only_first_parent(self):
        r=reference(make_fixture('small'),operations()[1])
        self.assertEqual(r['values'],['first-parent'])
        self.assertEqual(r['group_entries'],['group:0:0','group:0:1'])
        self.assertEqual(r['parent_reads'],['group:0:0'])

    def test_distant_hit_stops_user_group_stream_and_missing_exhausts(self):
        f=make_fixture('small');d=reference(f,operations()[2]);m=reference(f,operations()[3])
        self.assertEqual(d['values'],['ancestor'])
        self.assertEqual(len(d['group_entries']),5)
        self.assertEqual(len(d['parent_reads']),4)
        self.assertEqual(m['values'],[])
        self.assertEqual(len(m['group_entries']),10)
        self.assertNotIn('group:shared',m['parent_reads'])

    def test_aggregate_revisits_shared_ancestor_and_dedups_values(self):
        for scale in ('small','moderate','larger'):
            f=make_fixture(scale);validate_fixture(f);r=reference(f,operations()[4])
            self.assertEqual(r['group_entries'].count('group:shared'),f['metadata']['groups_per_user'])
            self.assertEqual(r['values'],sorted(['user','common']+
                ['team-'+str(i) for i in range(f['metadata']['groups_per_user'])]))

    def test_nullable_fk_mismatch_and_parent_cycle_rejected(self):
        f=make_fixture('small');bad=copy.deepcopy(f)
        next(n for n in bad['nodes'] if n['id']=='group:shared')['fields']['parent_key']='group:0:0'
        with self.assertRaises(AssertionError):validate_fixture(bad)
        bad=copy.deepcopy(f)
        next(n for n in bad['nodes'] if n['id']=='group:shared')['fields']['parent_key']='group:0:0'
        bad['edges'].append(dict(source='group:shared',type='ParentGroup',target='group:0:0'))
        with self.assertRaises(AssertionError):validate_fixture(bad)

    def test_prepare_and_exact_comparison(self):
        a=adapter(scale='small')
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(len(a.prepare_case(a.app,a.scale,a.seed,d)['operations']),5)
        class Client:
            def one_report(self,x):return x
        op=a.operations[0];r=reference(a.fixture,op);a.compare(Client(),op,r)
        r['values']=sorted(set(r['values']))
        with self.assertRaises(AssertionError):a.compare(Client(),op,r)
