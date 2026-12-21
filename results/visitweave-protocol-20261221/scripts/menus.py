from pathlib import Path
import json,os,hashlib
W=Path(os.environ['W'])
H=Path(os.environ['H'])
D=Path(os.environ['D'])
M=Path(os.environ['M'])
K=Path(os.environ['K'])
apps={'typo3_menu':('typo3_menu','5e80d0e9'),'contao_navigation':('departments','bc2ac303')}
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def get_source(app):
 name,sub=apps[app]
 m=M/name;k=K/'capture'/name;a=K/'analysis/v1'/app
 ctx=read(m/'private/context.json');ops=read(k/'case.json')['operations']
 expected=read(k/'formal-fixture-app/expected.json')
 assert len(ctx['mapping'])==781 and len(ops)==5 and set(expected)=={o['op_id']for o in ops}
 return m,k,a,ctx,ops,expected,Path(os.environ['Q'])/app
def credentials(m):
 cred=read(m/'owner/credentials.json')
 return read(m/'verified.json')['database'],cred['user'],cred['password']
if __name__=='__main__':
 import shutil
 refs={}
 for app in apps:
  m,k,a,ctx,ops,exp,d=get_source(app)
  raw=k/'formal-fixture-app'
  d.mkdir(exist_ok=True)
  for n in ('server.jac','dataset/fixture.json','native_suite.py','expected.json'):
   f=d/n;f.parent.mkdir(exist_ok=True)
   if not f.exists():shutil.copyfile(raw/n,f)
   assert sha(f)==sha(raw/n)
   refs[str(raw/n)]=sha(f)
  assert read(a/'manifest.json')['passed'] and not read(a/'manifest.json')['changed']
  for f in (a/'before').rglob('*.js'):
   g=a/'generated'/f.relative_to(a/'before')
   assert sha(f)==sha(g)
   refs[str(f)]=refs[str(g)]=sha(f)
  print(app,[o['op_id']for o in ops],[len(exp[o['op_id']]['rows'])for o in ops])
 with (H/'input-hashes.json').open('x')as f:json.dump(refs,f,indent=2)
