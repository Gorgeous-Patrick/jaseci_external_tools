"""DB-free batching, variant, cache and quantity semantic tests."""
import copy
import unittest
from jaseci_external_tools.conditional_business_suite.odoo_phantom_bom.fixtures import make_fixture,operations
from jaseci_external_tools.conditional_business_suite.odoo_phantom_bom.oracle import reference,validate_fixture

class OdooTests(unittest.TestCase):
    def setUp(self):self.f=make_fixture();self.ops=operations()
    def report(self,i=0):return reference(self.f,self.ops[i])
    def test_preload_is_variant_independent_and_shared(self):
        reports=[self.report(i) for i in range(3)]
        self.assertEqual(reports[0]['preload_batches'],reports[1]['preload_batches'])
        self.assertEqual(reports[0]['preload_batches'],reports[2]['preload_batches'])
        keys=[k for level in reports[0]['preload_batches'] for k in level]
        self.assertEqual(len(keys),len(set(keys)));self.assertGreater(len(reports[0]['preload_batches'][0]),1)
    def test_normal_inactive_negative_cached_not_exploded(self):
        r=self.report();self.assertIn('product:normal',r['cached_product_keys']);self.assertIn('product:inactive',r['cached_product_keys'])
        self.assertNotIn('bom:normal',{b['bom'] for b in r['boms_done']});self.assertNotIn('bom:inactive',{b['bom'] for b in r['boms_done']})
    def test_variant_and_no_variant_conditions(self):
        red,blue,never=[self.report(i) for i in range(3)]
        self.assertNotEqual(red['lines_done'],blue['lines_done']);self.assertNotEqual(red['skipped_paths'],never['skipped_paths'])
    def test_repeated_components_kept_by_occurrence(self):
        rows=[r for r in self.report(2)['lines_done'] if r['product']=='product:shared']
        self.assertGreater(len(rows),1);self.assertEqual(len(rows),len({tuple(r['path']) for r in rows}))
    def test_round_up_quantities(self):
        byid={n['id']:n['fields'] for n in self.f['nodes']}
        for r in self.report(2)['lines_done']:
            step=byid[r['line']]['rounding'];self.assertEqual(r['quantity']/step,int(r['quantity']/step))
    def test_bom_foreign_key_rejects_mismatch(self):
        bom=next(n for n in self.f['nodes'] if n['type']=='ManufacturingBOM' and n['id']!='bom:root')
        bom['fields']['product_key']='wrong'
        with self.assertRaises(ValueError):validate_fixture(self.f)
    def test_batch_control_is_not_replaced_by_native_per_line_reads(self):
        from pathlib import Path
        text=Path(__file__).with_name('server.jac').read_text()
        self.assertEqual(text.count('->:HasBOM:->'),1);self.assertIn('[eligible ->:HasBOM:->',text)
        self.assertIn('product_boms[line.product_key]',text)
    def test_determinism_and_scale(self):
        self.assertEqual(self.f,make_fixture());self.assertGreater(len(make_fixture('larger')['nodes']),len(self.f['nodes']))

if __name__=='__main__':unittest.main()
