"""In-memory projection only. Does not run ERPNext/Frappe services or Jac."""
import ast, json, hashlib, collections, types, runpy
from pathlib import Path
root=Path(__file__).resolve().parent
A=root.parents[1]
meta=json.loads((A/'evidence/bindings.json').read_text())['ERP']
fixture=next((A.parent/k,v) for k,v in meta['files'].items() if k.endswith('/dataset/fixture.json'))
assert hashlib.sha256(fixture[0].read_bytes()).hexdigest()==fixture[1]['sha256']
f=json.loads(fixture[0].read_bytes())
boms={n['id']:n['fields'] for n in f['nodes'] if n['type']=='BOM'}
items={n['id']:n['fields'] for n in f['nodes'] if n['type']=='BOMItem'}
links={e['source']:e['target'] for e in f['edges'] if e['type']=='SubAssembly'}
owned=collections.defaultdict(list)
for e in f['edges']:
 if e['type']=='HasItem':owned[e['source']].append(e['target'])
def cached(kind,key,fields,as_dict):
 assert kind=='BOM' and fields==['operating_cost','quantity'] and as_dict
 visited.append(key)
 return types.SimpleNamespace(**boms[key])
def get_all(kind,filters,fields):
 key=filters['parent']
 assert kind=='BOM Item' and filters=={'parent':key,'parenttype':'BOM','docstatus':1,'bom_no':('is','set')} and fields==['bom_no','stock_qty']
 queried.append(key)
 ret=[]
 for i in owned[key]:
  if items[i]['docstatus']==1:
   found.append(dict(items[i],parent=key,child=links[i]))
   ret.append(types.SimpleNamespace(bom_no=links[i],stock_qty=items[i]['stock_qty']))
 return ret
g=dict(frappe=types.SimpleNamespace(get_cached_value=cached,get_all=get_all),flt=float)
src=(root/'erpnext/manufacturing/doctype/bom/bom.py').read_text()
tree=ast.parse(src)
tree.body=[fn for fn in tree.body if isinstance(fn,ast.FunctionDef) and fn.name in ['get_op_cost_from_sub_assemblies','_get_unit_operating_cost']]
assert len(tree.body)==2
exec(compile(tree,'bom.py','exec'),g)
assemble=runpy.run_path(str(A/'evidence/ERP/assemble.py'))['assemble']
expected=json.loads((A/'evidence/ERP/expected.json').read_text())
ops=runpy.run_path(str(A.parent/'jaseci_external_tools'/meta['root']/'fixtures.py'))['operations']()
out={'scope':__doc__,'zero_quantity':[i for i in boms if not boms[i]['quantity']],'requests':{}}
for op in ops:
 visited=[];queried=[];found=[]
 k=op['target_key'];init=op['body']['initial_cost']
 v=g['get_op_cost_from_sub_assemblies'](k,init)
 assert visited==queried and len(visited)==len(set(visited))
 w=assemble([boms[i] for i in visited],found,k,init)
 assert w==expected[op['op_id']] and v==w['operating_cost']
 out['requests'][op['op_id']]=dict(upstream_arithmetic=v,assembled=w,get_all_calls=len(queried),cached_value_calls=len(visited),projected_rows=len(found))
print(json.dumps(out,indent=2))
