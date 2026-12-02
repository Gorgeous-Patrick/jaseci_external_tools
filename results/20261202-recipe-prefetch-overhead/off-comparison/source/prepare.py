"""Same-window Off/current/no-four-command experiment; reuse frozen runtimes."""
import ast,copy,hashlib,json,shutil
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1]
E=ROOT/'project-notes/measurements'/OWN.name
OLD=OWN.parent/'ttg-recipe-no-setup-20261202'
PARENT=ROOT/'project-notes/measurements'/OLD.name/'plan.json'
def read(p):return json.loads(Path(p).read_text())
def ref(p):p=Path(p).resolve();return {'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
def write(p,v):Path(p).write_text(json.dumps(v,indent=2)+'\n')
def main():
 assert not E.exists();E.mkdir(parents=True);p=copy.deepcopy(read(PARENT))
 s=(OLD/'run.py').read_text().replace(OLD.name,OWN.name).replace('recipe-no-setup-timing-v1','recipe-no-setup-off-timing-v1')
 for a,b in [("(2 if stage=='correctness' else 12)","(3 if stage=='correctness' else 18)"),("in('before','fixed')","in('off','before','fixed')"),("len(correctness['rows'])==2","len(correctness['rows'])==3"),("=={'before','fixed'}","=={'off','before','fixed'}"),("if r['variant']=='before'","if r['variant']=='off'"),('Exact RecipePantry14','Exact RecipePantry21'),('Fresh two-policy correctness','Fresh three-policy correctness')]:
  assert a in s;s=s.replace(a,b)
 (OWN/'run.py').write_text(s)
 (OWN/'storage.py').write_text((OLD/'storage.py').read_text().replace(OLD.name,OWN.name))
 s=(OLD/'export.py').read_text()
 for a,b in [("len(i['rows'])==12 and len(p['schedules']['primary'])==12","len(i['rows'])==18 and len(p['schedules']['primary'])==18"),("for variant in ('before','fixed'):","for variant in ('off','before','fixed'):"),("len(samples)==12 and sum(s['phase']=='excluded_warmup'for s in samples)==2","len(samples)==18 and sum(s['phase']=='excluded_warmup'for s in samples)==3"),("primary=12,excluded_warmups=2,measured=10,cells=2","primary=18,excluded_warmups=3,measured=15,cells=3")]:
  assert a in s;s=s.replace(a,b)
 (OWN/'export.py').write_text(s)
 p['runtimes']['off']=copy.deepcopy(p['runtimes']['before'])
 original=p['schedules']['correctness'][0]
 def case(v,phase,rep):
  r=copy.deepcopy(original);r.update(variant=v,label={'off':'TTG Off','before':'Conservative (current)','fixed':'Conservative (four commands removed; independent snapshot)'}[v],config_id='off'if v=='off'else'restored',phase=phase,repeat=rep,trial_id=f'recipe_pantry-smoke-{v}-{phase}-{rep}');return r
 variants=('off','before','fixed');schedule={'correctness':[case(v,'correctness',0)for v in variants],'primary':[case(v,'excluded_warmup',0)for v in variants]}
 orders=[('off','before','fixed'),('before','fixed','off'),('fixed','off','before'),('fixed','before','off'),('off','fixed','before')]
 for i,order in enumerate(orders):schedule['primary'].extend(case(v,'measured',i)for v in order)
 source=E/'source-v1';source.mkdir();files=dict(read(p['sources']['path'])['files']);copies=[]
 for f in OWN.glob('*.py'):
  ast.parse(f.read_text());r=ref(f);files[r['path']]=r['sha256'];dst=source/f.name;shutil.copyfile(f,dst);copies.append({'live':r,'copy':ref(dst)})
 files[str(PARENT)]=ref(PARENT)['sha256'];write(source/'sources.json',{'files':files});write(source/'manifest.json',{'copies':copies,'sources':ref(source/'sources.json'),'parent':ref(PARENT),'runtime_reuse':'Exact prior frozen before/fixed manifests; Off uses before runtime with accepted off config. No new runtime/cache copies or core changes.'})
 free=shutil.disk_usage(E).free;assert free>5*1024**3
 p.update(kind='recipe-no-setup-off-timing-v1',schedules=schedule,sources=ref(source/'sources.json'),source_manifest=ref(source/'manifest.json'),formal_release={'path':str(E/'formal-run-authorization.json')},parent_plan=ref(PARENT),scope='Same-window three-way RecipePantry19HTTP comparison: Off/current/four-command removal. Three correctness +three excluded warmups+fifteen measured; fresh n5 per cell, no historical pooling. Removed variant independent snapshot, not production-equivalent under concurrent writes.',counts={'correctness':3,'primary':18,'warmups':3,'measured':15,'n_per_variant':5})
 p['storage']['actual_free_bytes']=free;write(E/'plan.json',p);print(json.dumps(ref(E/'plan.json')))
if __name__=='__main__':main()
