import sys,unittest,importlib.util
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
from conditional_business_suite.erpnext_cost_rollup import fixtures as ef,oracle as eo
from conditional_business_suite.openfga_check import fixtures as ff,oracle as fo
spec=importlib.util.spec_from_file_location('cost_assemble',ROOT/'jaseci_external_tools/conditional_business_suite/erpnext_cost_rollup/app/assemble.py');assembly=importlib.util.module_from_spec(spec);spec.loader.exec_module(assembly)

def collect(f,op):
 n={r['id']:r for r in f['nodes']};out=defaultdict(list)
 for e in f['edges']:out[e['source']].append(e)
 queue=[op['target_key']];seen=set();owners={};boms=[];items=[]
 while queue:
  key=queue.pop(0);node=n[key];r=node['fields']
  if node['type']=='BOM':
   if key in seen:continue
   seen.add(key);boms.append(r)
   rows=[e['target'] for e in out[key] if e['type']=='HasItem' and n[e['target']]['fields']['docstatus']==1]
   for row in rows:owners[row]=key
   queue.extend(rows)
  else:
   child=[e['target'] for e in out[key] if e['type']=='SubAssembly'];assert len(child)==1
   items.append(dict(key=key,parent=owners[key],child=child[0],stock_qty=r['stock_qty'],position=r['position']));queue.extend(child)
 return boms,items

def permission(f,op,visit):
 nodes={n['id']:n for n in f['nodes']};out=defaultdict(list)
 for e in f['edges']:out[e['source']].append(e)
 grants={};tuples={};trace=[];events=[];body=op['body'];user=body['user'];now=body['now'];limit=body['max_depth']
 def object_stage(key,path,depth):
  events.append(('object',key,depth))
  if depth==limit:raise ValueError('Resolution depth exceeded')
  if key in path:return False,[]
  if key not in grants:
   trace.append(('grant',key));grants[key]=[nodes[e['target']]['fields'] for e in out[key] if e['type']=='HasGrant' and nodes[e['target']]['fields']['subject']==user]
  if any(r['not_before']<=now<r['expires'] for r in grants[key]):return True,[]
  if key not in tuples:
   trace.append(('userset',key));tuples[key]=sorted([e['target'] for e in out[key] if e['type']=='HasUserset'],key=lambda k:nodes[k]['fields']['position'])
  return False,[(r,path|{key},depth) for r in tuples[key]]
 def tuple_stage(key,path,depth):
  r=nodes[key]['fields'];events.append(('tuple',key,depth))
  if not r['not_before']<=now<r['expires']:return []
  trace.append(('target',key));targets=[e['target'] for e in out[key] if e['type']=='TupleTarget'];assert len(targets)==1
  return [(targets[0],path,depth+1)]
 def recursive(key,path,depth):
  yes,rs=object_stage(key,path,depth)
  if yes:return True
  for row in rs:
   for target in tuple_stage(*row):
    if recursive(*target):return True
  return False
 if not visit:allowed=recursive(op['target_key'],set(),0)
 else:
  queue=[(op['target_key'],set(),0)];allowed=False
  while queue:
   current=queue.pop(0)
   if nodes[current[0]]['type']=='PermissionObject':
    yes,new=object_stage(*current)
    if yes:allowed=True;break
   else:new=tuple_stage(*current)
   queue[0:0]=new # Actual osp_visit insert_loc=0 scheduling contract.
 return allowed,trace,events

class VisitSemantics(unittest.TestCase):
 def test_assemble_all_scales_operations(self):
  for scale in ('small','moderate','larger'):
   f=ef.make_fixture(scale)
   for op in ef.operations():
    b,i=collect(f,op);self.assertEqual(assembly.assemble(b,i,op['target_key'],op['body']['initial_cost']),eo.reference(f,op));self.assertEqual(len(b),len({x['key'] for x in b}));self.assertEqual(len(i),len({x['key'] for x in i}))
 def test_shared_child_keeps_every_weighted_edge(self):
  b=[dict(key='a',quantity=1.,operating_cost=2.),dict(key='b',quantity=1.,operating_cost=3.)]
  i=[dict(key=str(k),parent='a',child='b',stock_qty=float(k+1),position=k) for k in range(2)]
  self.assertEqual(assembly.assemble(b,i,'a',0.)['operating_cost'],11.)
 def test_incomplete_and_cycle_refused(self):
  b=[dict(key='a',quantity=1.,operating_cost=2.)]
  for child in ('missing','a'):
   with self.assertRaises(ValueError):assembly.assemble(b,[dict(key='i',parent='a',child=child,stock_qty=1.,position=0)],'a',0.)
 def test_fga_dfs_read_trace_and_result_equal(self):
  for scale in ('small','moderate','larger'):
   f=ff.make_fixture(scale)
   for op in ff.operations():
    native=permission(f,op,False);rewritten=permission(f,op,True)
    self.assertEqual(native,rewritten);self.assertEqual(native[0],fo.reference(f,op)['allowed'])
 def test_short_circuit_no_later_query(self):
  result,trace,_=permission(ff.make_fixture(),ff.operations()[0],True)
  self.assertTrue(result);self.assertEqual(trace,[('grant','obj:0')])
 def test_depth_error_preserved(self):
  op=ff.operations()[2];op['body']['max_depth']=2
  for variant in (False,True):
   with self.assertRaisesRegex(ValueError,'depth'):permission(ff.make_fixture('small'),op,variant)
 def test_condition_boundary_and_cycle_trace_preserved(self):
  op=ff.operations()[-1]
  for now in (49,50,200):
   op['body']['now']=now;f=ff.make_fixture('small');self.assertEqual(permission(f,op,False),permission(f,op,True))
if __name__=='__main__':unittest.main()
