"""Least-fixed-point authorization oracle; no recursion or native query cache."""
from collections import defaultdict

def validate_fixture(f):
 nodes={n['id']:n for n in f['nodes']};assert len(nodes)==len(f['nodes'])
 owners=defaultdict(list);targets=defaultdict(list)
 for e in f['edges']:
  assert e['target'] in nodes and (e['source']=='@actor' or e['source'] in nodes)
  if e['type']=='HasGrant':assert nodes[e['source']]['type']=='PermissionObject' and nodes[e['target']]['type']=='DirectGrant'
  elif e['type']=='HasUserset':owners[e['target']].append(e['source'])
  elif e['type']=='TupleTarget':targets[e['source']].append(e['target'])
  else:assert e==dict(source='@actor',type='SuiteEntry',target='obj:0')
 for k,n in nodes.items():
  assert n['fields']['key']==k
  if n['type']=='UsersetTuple':
   assert len(owners[k])==len(targets[k])==1
   a=nodes[owners[k][0]];b=nodes[targets[k][0]]
   assert a['type']==b['type']=='PermissionObject'
   assert (n['fields']['relation']=='parent' and a['fields']['kind']!='group' and b['fields']['kind']=='folder') or (n['fields']['relation']=='member' and b['fields']['kind']=='group')
 return dict(passed=True,nodes=len(nodes),edges=len(f['edges']))

def reference(f,op):
 validate_fixture(f);nodes={n['id']:n for n in f['nodes']};user=op['body']['user'];now=op['body']['now']
 target={e['source']:e['target'] for e in f['edges'] if e['type']=='TupleTarget'}
 active=lambda fields:fields['not_before']<=now<fields['expires']
 allowed={e['source'] for e in f['edges'] if e['type']=='HasGrant' and nodes[e['target']]['fields']['subject']==user and active(nodes[e['target']]['fields'])}
 relations=[(e['source'],target[e['target']]) for e in f['edges'] if e['type']=='HasUserset' and active(nodes[e['target']]['fields'])]
 while True:
  nxt=allowed|{a for a,b in relations if b in allowed}
  if nxt==allowed:break
  allowed=nxt
 return dict(allowed=op['target_key'] in allowed)
