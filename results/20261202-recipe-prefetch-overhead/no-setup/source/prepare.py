"""Isolated four-command removal experiment; production files stay untouched."""
import ast,copy,hashlib,json,os,shutil
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1]
E=ROOT/'project-notes/measurements'/OWN.name
PARENT=ROOT/'project-notes/measurements/ttg-recipe-stage-cost-20261202/plan.json'
def read(p):return json.loads(Path(p).read_text())
def ref(p):p=Path(p).resolve();return {'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
def write(p,v):Path(p).write_text(json.dumps(v,indent=2)+'\n')
def replace(p,data):
 t=p.with_name(p.name+'.new');assert not t.exists();t.write_bytes(data);os.replace(t,p)
def view(r,target,removed):
 assert ref(r['path'])==r;m=read(r['path']);src=Path(m['root']);assert not target.exists();target.mkdir()
 for n,h in m['files'].items():
  q=target/n;q.parent.mkdir(parents=True,exist_ok=True);assert ref(src/n)['sha256']==h
  if (src/n).is_symlink():q.write_bytes((src/n).read_bytes())
  else:os.link(src/n,q)
 changed=[]
 for n in ['jac/jaclang/data/pgwire.jac','jac/jaclang/data/impl/pgwire.impl.jac']:
  p=target/n;s=p.read_text()
  if n.endswith('/pgwire.jac'):
   old="        _batch_status: str = '';";new="        _batch_status: str = '',\n        backend_pid: int = 0;"
  else:
   old="        } elif mtype == 'K' {";new=old+"\n            self.backend_pid = struct.unpack(_INT32, payload[:4])[0];"
  assert s.count(old)==1;s=s.replace(old,new);replace(p,s.encode());changed.append(n)
 if removed:
  n='jac/jaclang/runtime/ttg_access_plan.py';p=target/n;s=p.read_text()
  start=s.index('        setup = [(f\'BEGIN {isolation.value}\'');end=s.index('        if len(setup) + len(queries) > 64:',start)
  s=s[:start]+"        # EXPERIMENT ONLY: omit timeout, READ ONLY, snapshot import and PID SELECT.\n        setup = [(f'BEGIN {isolation.value}', {})]\n"+s[end:]
  start=s.index('        try:\n            first = reader.rows_batch',start);end=s.index('        path_rows = first[len(setup):]',start)
  s=s[:start]+"        first = reader.rows_batch(setup + [(q.sql, q.params) for q in queries], isolation=isolation)\n        backend = reader._main().backend_pid\n        if not backend:\n            raise RuntimeError('Missing handshake backend PID')\n"+s[end:]
  old="background_job_event(dict(event, phase='imported', backend_pid=int(backend),\n                                  observation='after_setup_and_path_batch'))"
  new="background_job_event(dict(event, phase='setup_complete', backend_pid=int(backend),\n                                  observation='EXPERIMENT_NO_SNAPSHOT_IMPORT'))"
  assert s.count(old)==1;s=s.replace(old,new);ast.parse(s);replace(p,s.encode());changed.append(n)
 files=dict(m['files'])
 for n in changed:files[n]=ref(target/n)['sha256']
 return dict(m,root=str(target),files=files,experimental_four_command_removal=removed,parent=r,changed_files=changed,
  note='Both variants retain true backend PID from handshake. Removed variant has independent snapshot; no concurrent-consistency claim.')
def main():
 assert not E.exists();E.mkdir(parents=True);parent=read(PARENT)
 # Reuse accepted controller, complete workflow/oracles, timing and storage primitives.
 old=ROOT/'reproduction/ttg-recipe-typefact-performance-20261118'
 s=(old/'run.py').read_text().replace(old.name,OWN.name).replace('recipe-typefact-timing-v1','recipe-no-setup-timing-v1')
 s=s.replace("os.environ.update(TTG_PYTHON=","os.environ.update(JAC_DB_POOL='1',TTG_PYTHON=")
 (OWN/'run.py').write_text(s)
 old=ROOT/'reproduction/ttg-recipe-stage-cost-20261202'
 (OWN/'storage.py').write_text((old/'storage.py').read_text().replace(old.name,OWN.name))
 old=ROOT/'reproduction/ttg-recipe-reset-batch-performance-20261201'
 s=(old/'export.py').read_text().replace('Same Conservative algorithm/snapshot/cache/config; Conservative with separate reset versus reset in final read batch with exact frozen runtime identities. Freshn5only, no CPU/RTTextrapolation or historicalpooling.','Four-command removal experiment ONLY. Same algorithm/cache/config, but fixed has NO imported foreground snapshot and no explicit SERIALIZABLE READ ONLY/lock_timeout/PID SELECT. Independent snapshot may change concurrency correctness. Fresh n5 only; no timing pooling.')
 (OWN/'export.py').write_text(s)
 runtimes={};maps=[]
 for variant in ('before','fixed'):
  dest=E/('runtime-'+variant);dest.mkdir();runtimes[variant]={}
  for typ in ('clean','overlay'):
   m=view(parent['runtimes']['conservative'][typ],OWN/('runtime-'+variant+'-'+typ),variant=='fixed')
   path=dest/(typ+'-manifest.json');write(path,m);runtimes[variant][typ]=ref(path);maps.append(m)
 source=E/'source-v1';source.mkdir();files=dict(read(parent['sources']['path'])['files']);copies=[]
 for m in maps:files.update({str(Path(m['root'])/n):h for n,h in m['files'].items()})
 for pair in runtimes.values():
  for r in pair.values():files[r['path']]=r['sha256']
 for p in OWN.glob('*.py'):
  ast.parse(p.read_text());r=ref(p);files[r['path']]=r['sha256'];q=source/p.name;shutil.copyfile(p,q);copies.append({'live':r,'copy':ref(q)})
 write(source/'sources.json',{'files':files});write(source/'manifest.json',{'copies':copies,'sources':ref(source/'sources.json'),'parent':ref(PARENT)})
 p=copy.deepcopy(parent);p.update(kind='recipe-no-setup-timing-v1',runtimes=runtimes,sources=ref(source/'sources.json'),source_manifest=ref(source/'manifest.json'),pending_runtime=False,formal_release={'path':str(E/'formal-run-authorization.json')},scope='Two correctness, two excluded warmups and ten measured full19HTTP workflows. Before/current versus four-command removal. Independent snapshot experimental version; retain original foreground snapshot export and every other worker behavior. No heavy/stage observer.',counts={'correctness':2,'primary':12,'warmups':2,'measured':10,'n_per_variant':5})
 row=parent['schedules']['coverage'][0];schedules={'correctness':[],'primary':[]}
 def case(variant,phase,rep):
  r={k:v for k,v in row.items()if k not in ('probe_mode','timeliness_observer')};r.update(variant=variant,label='Conservative (current)'if variant=='before'else'Conservative (four commands removed; independent snapshot)',phase=phase,repeat=rep,trial_id=f'recipe_pantry-smoke-{variant}-{phase}-{rep}');return r
 for v in runtimes:schedules['correctness'].append(case(v,'correctness',0));schedules['primary'].append(case(v,'excluded_warmup',0))
 for i in range(5):
  for v in (('before','fixed')if i%2==0 else('fixed','before')):schedules['primary'].append(case(v,'measured',i))
 p['schedules']=schedules;free=shutil.disk_usage(E).free;assert free>5*1024**3;p['storage']['actual_free_bytes']=free
 write(E/'plan.json',p);print(json.dumps(ref(E/'plan.json')),flush=True)
if __name__=='__main__':main()
