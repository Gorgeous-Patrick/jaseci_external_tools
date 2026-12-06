import copy
from pathlib import Path
import tempfile
import unittest
from .fixtures import make_fixture, operations
from .oracle import reference, validate_fixture
from .prepare import adapter


def hand_fixture():
    f=dict(nodes=[],edges=[dict(source='@actor',type='SuiteEntry',target='set:0')])
    for key,is_set in [('set:0',True),('set:1',True),('leaf:0',False)]:
        f['nodes'].append(dict(id=key,type='Concept',fields=dict(key=key,is_set=is_set,retired=True)))
    for key,parent,child,order in [('m0','set:0','set:1',0),('m1','set:0','set:1',1),
                                   ('m2','set:1','leaf:0',0),('m3','set:1','set:0',1)]:
        f['nodes'].append(dict(id=key,type='ConceptMember',fields=dict(key=key,sort_weight=order)))
        f['edges'] += [dict(source=parent,type='HasMember',target=key),
                       dict(source=key,type='MemberConcept',target=child)]
    return f


class ConceptTests(unittest.TestCase):
    def test_hand_dfs_occurrence_before_recursion_and_cycle(self):
        f=hand_fixture();validate_fixture(f)
        self.assertEqual(reference(f,dict(target_key='set:0')),dict(
            concepts=['set:1','leaf:0','set:0','set:1'],expanded=['set:0','set:1'],
            member_rows=['m0','m2','m3','m1'],membership_lookups=2))

    def test_actual_child_field_controls_expansion_not_retirement(self):
        f=hand_fixture();f['nodes'][1]['fields']['is_set']=False
        r=reference(f,dict(target_key='set:0'))
        self.assertEqual(r['concepts'],['set:1','set:1'])
        self.assertEqual(r['expanded'],['set:0'])

    def test_all_scales_shared_cycle_empty_and_physical_order(self):
        for scale in ('small','moderate','larger'):
            f=make_fixture(scale);validate_fixture(f)
            for op in operations():
                r=reference(f,op)
                shuffled=copy.deepcopy(f);shuffled['nodes'].reverse();shuffled['edges'].reverse()
                self.assertEqual(reference(shuffled,op),r)
            root=reference(f,operations()[0])
            self.assertGreater(len(root['concepts']),len(set(root['concepts'])))
            self.assertEqual(len(root['expanded']),f['metadata']['set_nodes'])
            self.assertEqual(reference(f,dict(target_key='set:empty'))['concepts'],[])

    def test_ambiguous_tied_order_is_explicitly_outside_subset(self):
        f=hand_fixture();f['nodes'][4]['fields']['sort_weight']=0
        with self.assertRaises(AssertionError):validate_fixture(f)

    def test_prepare_is_fresh_and_preserves_business(self):
        a=adapter(scale='small')
        with tempfile.TemporaryDirectory() as d:
            prepared=a.prepare_case(a.app,a.scale,a.seed,d)
            self.assertEqual(len(prepared['operations']),3)
            self.assertTrue((Path(d)/'server.jac').read_bytes().startswith(
                (Path(__file__).parent/'app/server.jac').read_bytes()))
            with self.assertRaises(ValueError):a.prepare_case(a.app,a.scale,a.seed,d)

    def test_compare_rejects_lost_occurrence(self):
        a=adapter(scale='small');op=a.operations[0]
        class Client:
            def one_report(self,x):return x
        r=reference(a.fixture,op);a.compare(Client(),op,r)
        bad=copy.deepcopy(r);bad['concepts'].pop()
        with self.assertRaises(AssertionError):a.compare(Client(),op,bad)
