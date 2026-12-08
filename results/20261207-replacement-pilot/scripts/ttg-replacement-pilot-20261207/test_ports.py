import sys,unittest,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
from conditional_business_suite.erpnext_cost_rollup import fixtures as ef,oracle as eo
from conditional_business_suite.openfga_check import fixtures as ff,oracle as fo

class Ports(unittest.TestCase):
 def test_erp_bottom_up_matches_literal_upstream(self):
  for scale in ('small','moderate','larger'):
   f=ef.make_fixture(scale);nodes={n['id']:n['fields'] for n in f['nodes']};owner={e['target']:e['source'] for e in f['edges'] if e['type']=='HasItem'};target={e['source']:e['target'] for e in f['edges'] if e['type']=='SubAssembly'}
   counts={}
   def unit(b,cache):
    if b in cache:return cache[b]
    counts[b]=counts.get(b,0)+1;data=nodes[b];q=data['quantity'] or 1;cost=data['operating_cost']/q
    for r in sorted([k for k,v in owner.items() if v==b and nodes[k]['docstatus']==1],key=lambda k:nodes[k]['position']):cost+=nodes[r]['stock_qty']/q*unit(target[r],cache)
    cache[b]=cost;return cost
   for op in ef.operations():
    counts.clear();expected=unit(op['target_key'],{})+op['body']['initial_cost']
    self.assertEqual(expected,eo.reference(f,op)['operating_cost']);self.assertTrue(all(n==1 for n in counts.values()))
 def test_erp_drafts_ignored(self):
  f=ef.make_fixture('small');a=eo.reference(f,ef.operations()[0]);
  for n in f['nodes']:
   if n['type']=='BOMItem' and n['fields']['docstatus']==0:n['fields']['stock_qty']=999999.
  self.assertEqual(a,eo.reference(f,ef.operations()[0]))
 def test_erp_zero_quantity_fallback(self):
  f=ef.make_fixture('small');a=eo.reference(f,ef.operations()[0]);
  next(n['fields'] for n in f['nodes'] if n['id']=='bom:0')['quantity']=1.
  self.assertEqual(a,eo.reference(f,ef.operations()[0]))
 def test_fga_fixedpoint_matches_branch_local_dfs(self):
  for scale in ('small','moderate','larger'):
   f=ff.make_fixture(scale);nodes={n['id']:n['fields'] for n in f['nodes']};target={e['source']:e['target'] for e in f['edges'] if e['type']=='TupleTarget'}
   for op in ff.operations():
    user=op['body']['user'];now=op['body']['now'];cache={};seen_cycle=[]
    def check(obj,path):
     if obj in path:seen_cycle.append(obj);return False
     assert len(path)<32
     path=path|{obj}
     if obj not in cache:cache[obj]=[e for e in f['edges'] if e['source']==obj]
     for e in cache[obj]:
      r=nodes[e['target']]
      if e['type']=='HasGrant' and r['subject']==user and r['not_before']<=now<r['expires']:return True
     for e in sorted([e for e in cache[obj] if e['type']=='HasUserset'],key=lambda e:nodes[e['target']]['position']):
      r=nodes[e['target']]
      if r['not_before']<=now<r['expires'] and check(target[e['target']],path):return True
     return False
    self.assertEqual(check(op['target_key'],set()),fo.reference(f,op)['allowed'])
    if user=='nobody':self.assertTrue(seen_cycle)
 def test_fga_expected_four_results(self):
  self.assertEqual([fo.reference(ff.make_fixture(),op)['allowed'] for op in ff.operations()],[True,True,False,False])
 def test_fga_condition_boundary(self):
  op=ff.operations()[-1];op['body']['now']=49;self.assertTrue(fo.reference(ff.make_fixture('small'),op)['allowed'])
  op['body']['now']=50;self.assertFalse(fo.reference(ff.make_fixture('small'),op)['allowed'])
 def test_fga_invalid_relation_rejected(self):
  f=ff.make_fixture('small');next(n for n in f['nodes'] if n['type']=='UsersetTuple')['fields']['relation']='unsupported';
  with self.assertRaises(AssertionError):fo.validate_fixture(f)
if __name__=='__main__':unittest.main()
