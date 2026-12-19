"""Offline only. No import of Jac, no application or PG launch. Run with python3 -B."""
from pathlib import Path
import csv,json,gzip,hashlib,runpy,collections,statistics
A=Path(__file__).resolve().parents[1]; W=A.parent; J=W/'jaseci_external_tools'; M=W/'project-notes/measurements'; H=M/'visitweave-full-20261219';P=W.parent/'TTG-VLDB'
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def save(path,x):(A/'evidence'/path).write_text(json.dumps(x,indent=1,ensure_ascii=False)+'\n')
def rows(p):
 with p.open() as f:return list(csv.DictReader(f))
def export(path,rs):
 with (A/'evidence'/path).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=rs[0].keys());w.writeheader();w.writerows(rs)
r=H/'results-s4'; binds=read(A/'evidence/bindings.json'); apps={b['app']:k for k,b in binds.items()}
inputs={}
for f in ['exchanges','e2e','dbtime','usage','prediction','operations','exchanges-process','e2e-process','graph/graph-counts','prediction-process']:
 p=r/(f+'.csv');q=P/'evidence/current-large-db'/('graph-counts' if '/' in f else 'results')/p.name
 assert sha(p)==sha(q)
 inputs[f]=[v for v in rows(p) if v['app'] in apps]
 if f!='operations':export(p.name,inputs[f])
ev={}
for x in map(json.loads,gzip.open(r/'graph/input.jsonl.gz','rt')):
 if x['app'] not in apps:continue
 c=apps[x['app']];events=x['events']
 assert len(events)==int(next(t['accesses'] for t in inputs['graph/graph-counts'] if t['app']==x['app']))
 ev[c]={'off':x['off'],'base':x['base'],'sites':dict(collections.Counter(f'{i[3]}@{i[4]}' for i in events)),'operations':dict(collections.Counter(i[0] for i in events))}
save('trace-sites.json',ev)
ops=collections.defaultdict(list)
for x in inputs['operations']:
 if x['phase']=='evaluation':ops[x['app'],x['mode'],x['operation'],x['repeat']].append(float(x['http_ms']))
out=[]
for a,m,o in sorted({k[:3] for k in ops}):
 v=[ops[a,m,o,str(i)] for i in range(3)]
 assert all(len(x)==8 for x in v)
 means=list(map(statistics.mean,v))
 out.append(dict(app=a,mode=m,operation=o,process_means_ms=means,mean_ms=statistics.mean(means)))
for z in inputs['e2e']:
 assert abs(sum(x['mean_ms'] for x in out if x['app']==z['app'] and x['mode']==z['mode'])-float(z['e2e_ms']))<1e-6
export('operation-means.csv',out)
for a in apps:
 for m in ['jac-off','jac-base-wait','jac-adaptive-wait','jac-adaptive-one-wait']:
  x,=[x for x in inputs['exchanges'] if x['app']==a and x['arm']==m]
  assert abs(sum(float(x[k]) for k in ['id','payload','combined','control','write'])-float(x['ready_messages']))<1e-6
  for y in inputs['exchanges-process']:
   if y['app']==a and y['arm']==m:
    z,=[z for z in inputs['e2e-process'] if z['app']==a and z['arm']==m and z['repeat']==y['repeat']]
    assert float(z['ready'])==float(y['ready_messages']) and float(z['sent'])==float(y['sql_statements_sent'])
export('sizes.csv',[x for x in rows(H/'workloads.csv') if x['app'] in apps])
for c in ('DT','AT'):
 b=binds[c];d=J/b['root'];f=read(M/b['fixture']/'dataset/fixture.json');e=read(A/'evidence'/c/'expected.json')
 fixture=runpy.run_path(str(d/'fixtures.py'));oracle=runpy.run_path(str(d/'oracle.py'))
 assert f==fixture['make_fixture']('holdings100' if c=='DT' else 'larger',42)
 oracle['validate_fixture'](f)
 if c=='DT':
  assert oracle['reference'](f)==e
  syms=collections.Counter(t['symbol'] for t in e['rows'])
  save('DT/check.json',dict(rows=len(e['rows']),distinct=len(syms),multiplicity=dict(collections.Counter(syms.values())),fixture_equal=True,sqlite_reference_equal=True))
 else:
  ops=fixture['operations']()
  for o in ops:assert oracle['reference'](f,o)==e[o['op_id']]
  # Counterexample to generalizing productive-only case. Compare upstream-style pairs vs edge-first event replay.
  bad={'nodes':f['nodes'],'edges':[t for t in f['edges'] if not(t['source']=='process:0' and t['type']=='AtlasProcessOutput')]}
  rel=next(t['fields']['guid'] for t in bad['edges'] if t['type']=='AtlasProcessInput' and t['source']=='process:0' and t['target']=='dataset:main:0')
  try:oracle['validate_fixture'](bad)
  except AssertionError as error:assert 'productive' in str(error)
  else:raise AssertionError('validation should reject nonproductive process')
  emitted={i['fields']['guid'] for i in bad['edges'] if i['type']=='AtlasProcessInput' for o in bad['edges'] if o['type']=='AtlasProcessOutput' and i['source']==o['source']}
  assert rel not in emitted
  n={t['id']:t['fields'] for t in f['nodes']}
  def hdr(k):return {i:v for i,v in n[k].items() if i!='key'}
  result=runpy.run_path(str(d/'app/assemble.py'))['assemble'](n['dataset:main:0']['guid'],[hdr('dataset:main:0'),hdr('process:0')],[dict(fromEntityId=n['dataset:main:0']['guid'],toEntityId=n['process:0']['guid'],relationshipId=rel)])
  assert result['relations'][0]['relationshipId']==rel
  save('AT/check.json',dict(fixture_equal=True,dfs_equal=True,headers_relations={k:[len(v['guidEntityMap']),len(v['relations'])] for k,v in e.items()},nonproductive_outside_domain=dict(input=rel,upstream_style_pair_includes=False,assembler_keeps_supplied_edge=True,full_runtime_executed=False)))
print({k:v['sites'] for k,v in ev.items()})
import sys,importlib,copy
sys.path.insert(0,str(J))
checks={'AT':3,'DT':1}
for code in ('MRS','KC','ERP','FGA','T3','CT'):
 b=binds[code];d=J/b['root'];f=read(M/b['fixture']/'dataset/fixture.json');e=read(A/'evidence'/code/'expected.json')
 if code in ('CT','T3'):
  adapter=runpy.run_path(str(W/'reproduction/visitweave-menu-reformulator-20261218/shapes.py'))['adapter'] if code=='CT' else importlib.import_module('conditional_candidate_ports.typo3_menu.prepare').adapter
  c=adapter(b['app'],'departments' if code=='CT' else 'moderate',42)
  assert f==c.fixture
  vals={o['op_id']:c.module.reference(f,o) for o in c.operations}
 else:
  fixture=runpy.run_path(str(d/'fixtures.py'));oracle=runpy.run_path(str(d/'oracle.py'))
  assert f==fixture['make_fixture']('larger',42)
  oracle['validate_fixture'](f)
  vals={o['op_id']:oracle['reference'](f,o) for o in fixture['operations']()}
 assert vals==e,code
 checks[code]=len(vals)
 if code=='KC':
  rev=copy.deepcopy(f)
  for x in rev['nodes']:
   if x['type']=='Group':x['fields']['port_order']=8-x['fields']['port_order']
  oracle['validate_fixture'](rev); op=next(o for o in fixture['operations']() if o['op_id']=='near')
  y=oracle['reference'](rev,op)
  assert e['near']['values']==y['values']
  save('KC/order-check.json',{v:dict(values=z['values'],group_entries=len(z['group_entries']),parent_reads=len(z['parent_reads'])) for v,z in [('given',e['near']),('reversed',y)]})
 if code=='CT':
  def count(t):
   x={r['page']:r for r in t['rows']}
   def inherited(row):
    par=row['parent']
    while par in x:
     if x[par]['protected']:return True
     par=x[par]['parent']
    return False
   return [k for k,r in x.items() if not r['protected'] and inherited(r)]
  save('CT/ancestor-candidates.json',{k:count(t) for k,t in e.items()})
 if code=='T3':
  assert e['pinned']['rows'][0]['page']=='root/0' and not e['pinned']['rows'][0]['active']
print(checks)
save('fixture-checks.json',dict(rebuilt_equal_and_oracle_inputs=checks,scope='Offline generators + oracle vs frozen Jac expected. No upstream deployment.'))
