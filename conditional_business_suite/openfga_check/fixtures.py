"""Fixed userset union model, constructed graph and exact request contexts."""
import random

def make_fixture(scale='larger',seed=42):
 n={'small':7,'moderate':63,'larger':255}[scale]
 nodes=[dict(id=f'obj:{i}',type='PermissionObject',fields=dict(key=f'obj:{i}',kind='document' if i==0 else 'folder')) for i in range(n)]
 nodes.extend([dict(id='group:shared',type='PermissionObject',fields=dict(key='group:shared',kind='group')),
               dict(id='group:cycle',type='PermissionObject',fields=dict(key='group:cycle',kind='group'))])
 edges=[dict(source='@actor',type='SuiteEntry',target='obj:0')]
 def grant(obj,user,expires=200):
  k=f'grant:{obj}:{user}';nodes.append(dict(id=k,type='DirectGrant',fields=dict(key=k,subject=user,not_before=0,expires=expires)))
  edges.append(dict(source=obj,type='HasGrant',target=k))
 def link(a,b,position,relation='parent',expires=200):
  k=f'tuple:{a}:{position}';nodes.append(dict(id=k,type='UsersetTuple',fields=dict(key=k,relation=relation,position=position,not_before=0,expires=expires)))
  edges.extend([dict(source=a,type='HasUserset',target=k),dict(source=k,type='TupleTarget',target=b)])
 for i in range(n):
  for k,j in enumerate([2*i+1,2*i+2]):
   if j<n:link(f'obj:{i}',f'obj:{j}',k)
  if i>=n//2:link(f'obj:{i}','group:shared',2,'member')
 grant('obj:0','alice');grant(f'obj:{n-1}','bob');grant('group:shared','expired',50)
 link('group:shared','group:cycle',0,'member');link('group:cycle','group:shared',0,'member')
 rng=random.Random(seed);rng.shuffle(nodes);rng.shuffle(edges)
 return dict(nodes=nodes,edges=edges,metadata=dict(scale=scale,seed=seed,object_count=n+2,constructed_fixture=True,upstream_parallel_planner=False,cache_scope='Request tuple cache plus native object cache',model='folder/document viewer = direct or group#member or viewer from parent; group member = direct or group#member',evaluation='Serial deterministic union subset; not Go executor equivalence'))

def operations():
 return [dict(op_id=name,walker='PermissionCheck',target_key='obj:0',body=dict(user=user,now=now,max_depth=32)) for name,user,now in [('direct','alice',100),('deep','bob',100),('deny','nobody',100),('expired','expired',100)]]
