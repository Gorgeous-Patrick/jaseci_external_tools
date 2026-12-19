import re,json,csv
from pathlib import Path
A=Path(__file__).resolve().parents[1];W=A.parent;E=A/'evidence'
J=W/'jaseci_external_tools';R=W/'project-notes/measurements/visitweave-recursive-wait-20261219/candidate/jac/jaclang'
binds=json.loads((E/'bindings.json').read_bytes())
pattern=r'(?:[\w.-]+/)*[\w.-]+\.(?:java|go|php|ddl|jsp|json|py|sql|jac|xml|properties|toml)\b'
def paths(k,s,is_up):
 matches=[]
 for item in re.finditer(pattern,s,re.ASCII):
  name=item[0];base=A/'upstream'/k if is_up else J/binds[k]['root']
  p=base/name
  if not is_up and name in ("server.jac","assemble.py"):p=base/"app"/name
  if not is_up and name.startswith(('data/','runtime/','server/')):p=R/name
  if not is_up and name.startswith(('reproduction/','project-notes/')):p=W/name
  if not p.is_file():
   opts=[z for z in base.rglob(Path(name).name) if str(z).endswith(name) and z.is_file() and 'variants' not in z.parts and 'checkpoint-v1' not in z.parts]
   if len(opts)!=1:
    print('unresolved',k,name,len(opts));continue
   p=opts[0]
  rng=re.match(r'[^；，:]*:([\d,–-]+)',s[item.end():])
  if rng and max([0]+list(map(int,re.findall(r'\d+',rng[1]))))>len(p.read_bytes().splitlines()):print('line overflow',k,name,rng[1],len(p.read_bytes().splitlines()))
  matches.append(p.resolve())
 return matches
if __name__=='__main__':
 for k in binds:
  for i,r in enumerate(json.loads((A/'apps'/f'{k}.json').read_text())):
   for h in ('us','js'):
    if not paths(k,r[h],h=='us'):print('no reference',k,i+1,h,r[h])
