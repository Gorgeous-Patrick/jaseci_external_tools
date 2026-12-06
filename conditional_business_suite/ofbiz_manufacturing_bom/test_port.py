"""DB-free independent record-contract tests; native correctness remains separate."""
import copy
import unittest
from jaseci_external_tools.conditional_business_suite.ofbiz_manufacturing_bom.fixtures import make_fixture,operations
from jaseci_external_tools.conditional_business_suite.ofbiz_manufacturing_bom.oracle import reference,validate_fixture
from jaseci_external_tools.conditional_business_suite.ofbiz_manufacturing_bom.prepare import assert_typed_equal

class OfbizTests(unittest.TestCase):
    def setUp(self):self.f=make_fixture();self.op=operations()[1]
    def report(self):return reference(self.f,self.op)
    def test_zero_targets_stop_but_wip_does_not(self):
        rows=self.report()['components'];zero=next(r for r in rows if r['product']=='product:zero');wip=next(r for r in rows if r['product']=='product:wip')
        self.assertTrue(zero['warehouse_managed']);self.assertFalse(wip['warehouse_managed'])
        self.assertIn('product:wip',self.report()['expanded_products'])
        self.assertNotIn('product:zero',self.report()['expanded_products'])
    def test_date_start_inclusive_end_exclusive(self):
        before=reference(self.f,operations()[0])['components'];at=self.report()['components']
        self.assertIn('product:expired',{r['product'] for r in before});self.assertNotIn('product:boundary',{r['product'] for r in before})
        self.assertNotIn('product:expired',{r['product'] for r in at});self.assertIn('product:boundary',{r['product'] for r in at})
    def test_repeated_parts_retain_path_quantity(self):
        rows=[r for r in self.report()['components'] if r['product']=='product:shared']
        self.assertGreater(len(rows),1);self.assertEqual(len(rows),len({tuple(r['path']) for r in rows}))
        self.assertTrue(all(type(r['quantity']) is float for r in rows))
    def test_complete_fields_not_positive_stock(self):
        zero=next(n for n in self.f['nodes'] if n['id']=='facility:product:zero')
        zero['fields']['reorder_quantity']=None
        self.assertFalse(next(r for r in self.report()['components'] if r['product']=='product:zero')['warehouse_managed'])
    def test_no_facility_reads_for_wip_and_cache_repeated(self):
        reads=self.report()['facility_cache_misses'];self.assertNotIn('product:wip',reads);self.assertEqual(len(reads),len(set(reads)))
    def test_virtual_out_of_scope_rejected(self):
        self.f['nodes'][0]['fields']['is_virtual']=True
        with self.assertRaises(ValueError):validate_fixture(self.f)
    def test_strict_output_does_not_accept_bool_as_int(self):
        with self.assertRaises(AssertionError):assert_typed_equal({'depth':False},{'depth':0})
    def test_deterministic_scale_and_different_seed(self):
        self.assertEqual(self.f,make_fixture());self.assertGreater(len(make_fixture('larger')['nodes']),len(self.f['nodes']))
        self.assertNotEqual(self.f,make_fixture(seed=43))

if __name__=='__main__':unittest.main()
