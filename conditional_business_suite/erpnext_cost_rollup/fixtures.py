"""Constructed DAG of real BOM/BOM Item rows; no precomputed transitive closure."""
import random

def make_fixture(scale='larger',seed=42):
 n={'small':7,'moderate':63,'larger':255}[scale]
 nodes=[dict(id=f'bom:{i}',type='BOM',fields=dict(key=f'bom:{i}',operating_cost=float(2*(i%7+1)),quantity=1.0 if i%19==0 else 2.0)) for i in range(n)]
 edges=[dict(source='@actor',type='SuiteEntry',target='bom:0')]
 def row(i,j,k,status=1):
  key=f'item:{i}:{k}'
  nodes.append(dict(id=key,type='BOMItem',fields=dict(key=key,stock_qty=float(k%3+1),docstatus=status,position=k)))
  edges.extend([dict(source=f'bom:{i}',type='HasItem',target=key),dict(source=key,type='SubAssembly',target=f'bom:{j}')])
 for i in range(n):
  for k,j in enumerate([2*i+1,2*i+2]):
   if j<n:row(i,j,k)
  if i<n//2 and 2*i+2<n-1:row(i,n-1,2) # Shared leaf: memo is semantically required.
  if i<n-1:row(i,i+1,3,0) # Draft rows must not contribute.
 rng=random.Random(seed);rng.shuffle(nodes);rng.shuffle(edges)
 return dict(nodes=nodes,edges=edges,metadata=dict(scale=scale,seed=seed,bom_count=n,constructed_fixture=True,shared_subassemblies=True,cycles=False,cache_scope='Request memo plus native anchor cache; no cross-request Redis cache'))

def operations():
 return [dict(op_id=name,walker='CostRollup',target_key=key,body={'initial_cost':initial}) for name,key,initial in [('root','bom:0',3.0),('subassembly','bom:1',0.0),('bom_6','bom:6',7.0)]]
