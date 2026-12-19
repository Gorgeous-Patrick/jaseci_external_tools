"""Build a file-level source inventory and verify individual pinned Git blobs."""
from pathlib import Path
import csv,json,hashlib
A=Path(__file__).resolve().parents[1]
rows=[]
for k,b in json.loads((A/'evidence/bindings.json').read_text()).items():
 root=A/'upstream'/k
 path=root/'repo-tree.json'
 if not path.is_file():path=A/f'tools/{k}.tree.json'
 doc=json.loads(path.read_text())
 assert doc['sha']==b['commit']
 files={v['path']:v['sha'] for v in doc['tree'] if v['type']=='blob'}
 for p in sorted(root.rglob('*')):
  if not p.is_file() or p.name in ('repo-tree.json','source.tar.gz','audit_arithmetic.py','arithmetic.json'):continue
  repo=b['repo'];ref=b['commit'];name=p.relative_to(root).as_posix()
  if name.startswith('reference-frappe-v15.111.0/'):
   ref='82b27f94682a4cab673ad4259b7eb49b2a994b04';repo='frappe/frappe';name=name.split('/',1)[1]
  data=p.read_bytes()
  def blob(x):return hashlib.sha1(('blob %d'%len(x)).encode()+bytes([0])+x).hexdigest()
  expected=files.get(name) if repo==b['repo'] else {v['path']:v['sha'] for v in json.loads((A/'tools/frappe.tree.json').read_text())['tree']}[name]
  if expected and expected!=blob(data) and data.endswith(b'\n') and blob(data[:-1])==expected:
   data=data[:-1];p.write_bytes(data);print('removed surplus archive newline',name)
  assert expected==blob(data),(k,name,expected,blob(data))
  rows.append(dict(code=k,repository=repo,revision=ref,path=name,local=p.relative_to(A),lines=len(data.splitlines()),github_tree_match=(expected==blob(data)) if expected else 'not checked',sha256=hashlib.sha256(data).hexdigest(),source=f'https://github.com/{repo}/blob/{ref}/{name}'))
with (A/'evidence/source-files.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print(len(rows))
