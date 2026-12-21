"""Bottom-up relational DAG oracle, independent of native recursive execution."""
from collections import defaultdict
from math import isfinite

def validate_fixture(f):
 nodes={n['id']:n for n in f['nodes']};assert len(nodes)==len(f['nodes'])
 owners=defaultdict(list);targets=defaultdict(list)
 for e in f['edges']:
  assert e['target'] in nodes and (e['source']=='@actor' or e['source'] in nodes)
  if e['type']=='HasItem':owners[e['target']].append(e['source'])
  elif e['type']=='SubAssembly':targets[e['source']].append(e['target'])
  else:assert e==dict(source='@actor',type='SuiteEntry',target='bom:0')
 for k,v in nodes.items():
  assert v['fields']['key']==k
  if v['type']=='BOMItem':
   assert len(owners[k])==len(targets[k])==1
   assert nodes[owners[k][0]]['type']==nodes[targets[k][0]]['type']=='BOM'
   assert int(owners[k][0].split(':')[1])<int(targets[k][0].split(':')[1]),'DAG fixture required'
  else:
   assert v['type']=='BOM'
   q=v['fields']['quantity']
   if type(q) not in (float,int) or not isfinite(q) or q<=0:
    raise ValueError(f"Expected a positive BOM quantity for {k}")
 return dict(passed=True,nodes=len(nodes),edges=len(f['edges']))

def reference(f,operation):
 validate_fixture(f)
 nodes={n['id']:n for n in f['nodes']};items=defaultdict(list);child={}
 for e in f['edges']:
  if e['type']=='HasItem':items[e['source']].append(e['target'])
  if e['type']=='SubAssembly':child[e['source']]=e['target']
 costs={}
 for key in sorted((k for k,n in nodes.items() if n['type']=='BOM'),key=lambda k:int(k.split(':')[1]),reverse=True):
  b=nodes[key]['fields'];q=b['quantity'];cost=b['operating_cost']/q
  for item in sorted(items[key],key=lambda k:nodes[k]['fields']['position']):
   row=nodes[item]['fields']
   if row['docstatus']==1:cost+=row['stock_qty']/q*costs[child[item]]
  costs[key]=cost
 return dict(operating_cost=float(operation['body']['initial_cost']+costs[operation['target_key']]))
