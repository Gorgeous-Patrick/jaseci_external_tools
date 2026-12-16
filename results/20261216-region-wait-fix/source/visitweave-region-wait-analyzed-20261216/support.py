"""Small native workflow benchmark. No HTTP and no runtime overrides."""
import json,os,time,sys,hashlib
from pathlib import Path
from collections import Counter
from contextlib import nullcontext
ROOT=Path(__file__).resolve().parents[2]
from cases import specification,expected,actual,expected_nodes

def run(node_types,edge_types,walker_type):
 from jaclang import JacRuntimeInterface as Jac
 from jaclang.runtime.context import ExecutionContext
 from jaclang.runtime.runtime import JacRuntime
 from jaclang.runtime.archetype import Root
 from jaclang.runtime.ttg_dependency_prefetch import dependency_prefetch
 spec=specification(os.environ['RW_APP']);mode=os.environ['RW_MODE']
 out=Path(os.environ['RW_RESULT']);project=Path(os.environ['RW_PROJECT'])
 def context(actor=None):
  ctx=ExecutionContext(base_path_dir=str(project),full_target_path=str(project/'bench.jac'))
  JacRuntime.exec_ctx=ctx
  if actor:ctx.set_user_root(actor)
  return ctx
 metadata=Path(os.environ['RW_METADATA']);fixture_sha=hashlib.sha256(json.dumps(spec['fixture'],sort_keys=True).encode()).hexdigest()
 reused=metadata.exists()
 if reused:
  prior=json.loads(metadata.read_text());assert prior['app']==spec['app'] and prior['fixture_sha256']==fixture_sha
  mapping=prior['mapping'];actor_id=prior['actor']
 else:
  ctx=context();mapping={}
  try:
   actor=Root().__jac__;actor.persistent=True;setattr(actor,'root',actor.id)
   ctx.mem.put(actor);ctx.mem.commit();actor_id=str(actor.id);ctx.set_user_root(actor_id)
   objects={'@actor':Jac.root()}
   for row in spec['fixture']['nodes']:
    obj=node_types[row['type']](**row['fields']);Jac.save(obj)
    objects[row['id']]=obj;mapping[row['id']]=Jac.object_ref(obj)
   for row in spec['fixture']['edges']:Jac.connect(objects[row['source']],objects[row['target']],edge_types[row['type']])
   ctx.mem.commit()
  finally:ctx.close()
 target=mapping[spec['target_key']] if spec['field'] else None
 start=actor_id if spec['start_key']=='@actor' else mapping[spec['start_key']]
 wanted_fields={n['id']:n['fields'] for n in spec['fixture']['nodes']}
 root_inventory=prior["root_inventory"] if reused else None
 def verify(after):
  nonlocal root_inventory
  ctx=context(actor_id)
  try:
   # Fresh Session and actual persisted data, independent of the measured Session cache.
   rows=ctx.mem.store.rows("SELECT id::text,arch_type,props,src::text,dst::text,kind,root_id::text,undirected FROM anchors",{})
   reverse={str(v).replace('-',''):k for k,v in mapping.items()}
   observed={};edges=[];roots=[]
   for uid,typ,props,src,dst,kind,owner,undirected in rows:
    key=reverse.get(uid.replace('-',''))
    if key:
     assert kind=='NodeAnchor' and owner.replace('-','')==actor_id.replace('-',''),'Node kind/owner mismatch'
     p=json.loads(props) if isinstance(props,str) else props
     values=p['archetype']; wanted=wanted_fields[key]
     observed[key]=dict(type=typ,fields={k:values[k] for k in wanted})
    elif kind=='NodeAnchor':
     assert typ=='Root','Unexpected business node'
     roots.append((uid,typ,owner))
    elif kind!='EdgeAnchor':raise AssertionError('Unexpected anchor kind '+str(kind))
    if kind=='EdgeAnchor':
     assert src is not None and dst is not None and not undirected,'Invalid/directed edge mismatch'
     assert owner.replace('-','')==actor_id.replace('-',''),'Edge owner mismatch'
     a='@actor' if src.replace('-','')==actor_id.replace('-','') else reverse.get(src.replace('-',''))
     b=reverse.get(dst.replace('-',''))
     assert a is not None and b is not None,'Unexpected physical edge endpoint'
     edges.append((a,typ,b))
   if root_inventory is None:root_inventory=sorted(roots)
   assert [list(r) for r in sorted(roots)]==[list(r) for r in root_inventory],'Unexpected root changes'
   assert observed==expected_nodes(spec,after=after),'Persisted fields mismatch'
   assert Counter(edges)==Counter((x['source'],x['type'],x['target']) for x in spec['fixture']['edges']),'Persisted topology mismatch'
   assert len(observed)==len(mapping)
  finally:ctx.close()
 if reused and spec['field']:
  ctx=context(actor_id)
  try:
   obj=Jac.get_object(target);setattr(obj,spec['field'],spec['before']);ctx.mem.commit()
  finally:ctx.close()
 verify(False)
 if not reused:
  metadata.write_text(json.dumps(dict(app=spec['app'],fixture_sha256=fixture_sha,actor=actor_id,mapping=mapping,root_inventory=root_inventory),indent=2))
 # Match the existing benchmark convention: prepare optimizer statistics before timing.
 analyzed_started=time.time();ctx=context(actor_id)
 try:
  ctx.mem.store.rows("ANALYZE",{})
  ctx.mem.commit()
  table_stats=ctx.mem.store.rows("SELECT relname,reltuples::float8 FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r' ORDER BY relname",{})
  assert dict(table_stats)['anchors']==len(mapping)+len(spec['fixture']['edges'])+len(root_inventory),'Fixture/statistics row count differs'
 finally:ctx.close()
 (out.parent/'statistics-before.json').write_text(json.dumps(dict(passed=True,started=analyzed_started,ended=time.time(),command='ANALYZE',outside_timing=True,table_stats=table_stats),indent=2))
 results=[];total=1 if os.environ.get('RW_PILOT')=='1' else 5
 for i in range(total):
  reset_ms=0
  if spec['field']:
   reset_started=time.perf_counter();ctx=context(actor_id)
   try:
    obj=Jac.get_object(target);setattr(obj,spec['field'],spec['before']);ctx.mem.commit()
   finally:ctx.close()
   reset_ms=(time.perf_counter()-reset_started)*1000
  verify(False)
  op_results=[]
  for op in spec['operations']:
   started=time.perf_counter();ctx=context(actor_id);state=None
   try:
    manager=nullcontext(None) if mode=='off' else dependency_prefetch(ctx,max_length=16384,mode='thread',workers=1,fused_sql=True,background_sql=True,sqlregion_prediction=mode=='adaptive',block_wait=True,sqlregion_estimator='learned')
    with manager as state:
     obj=Jac.get_object(start)
     kwargs=dict(op['body'])
     if spec['field']:kwargs['target_id']=target
     loaded=JacRuntime.loaded_modules.get(walker_type.__module__)
     assert loaded is not None and Path(loaded.__file__).resolve()==(project/"server.jac").resolve(),"Unexpected business module"
     active_type=vars(loaded)[spec["walker"]]
     assert active_type.__name__==walker_type.__name__ and active_type.__module__==walker_type.__module__
     walker=active_type(**kwargs)
     Jac.spawn(walker,obj)
     output=actual(spec,walker)
     business_end=time.perf_counter()
    drain_end=time.perf_counter()
    ctx.mem.commit();commit_end=time.perf_counter()
   finally:ctx.close()
   finished=time.perf_counter()
   assert output==expected(spec,mapping,op),'Business result mismatch'
   assert not ctx.diagnostics,str(ctx.diagnostics)
   summary={} if state is None else state.summary()
   assert not summary.get('errors'),str(summary.get('errors'))
   if state is not None:
    f=summary['fusion'];bg=f['background_sql']
    assert f['ttg_mode']==mode and f['region_prediction_enabled']==(mode=='adaptive')
    assert bg['worker_errors']==0 and bg['block_wait_enabled'] is True
    assert not state.background_run.pending,'Undrained jobs'
    if spec['app']=='watershed_larger':
     assert bg['enqueued']==1 and bg['block_wait_count']==1 and bg['published_paths']>0 and bg['stale']==0,'Deep optimization mechanism not exercised'
   op_results.append(dict(walker_rebound=active_type is not walker_type,operation=op,operation_ms=(finished-started)*1000,business_through_readwrite_ms=(business_end-started)*1000,drain_ms=(drain_end-business_end)*1000,commit_ms=(commit_end-drain_end)*1000,close_ms=(finished-commit_end)*1000,business=output,prefetch=summary,oracle_passed=True))
  verify(bool(spec['field']))
  row=dict(index=i,phase='cold' if i==0 else 'warmup' if i==1 else 'eval',workflow_ms=sum(r['operation_ms'] for r in op_results),operations=op_results,reset_ms=reset_ms,business_passed=True,physical_passed=True)
  results.append(row)
  out.write_text(json.dumps(dict(passed=False,app=spec['app'],mode=mode,pid=os.getpid(),actor=actor_id,mapping=mapping,results=results),indent=2))
  print(json.dumps(dict(index=i,phase=row['phase'],workflow_ms=row['workflow_ms'],passed=True)),flush=True)
 out.write_text(json.dumps(dict(passed=True,app=spec['app'],mode=mode,pid=os.getpid(),actor=actor_id,mapping=mapping,fixture_nodes=len(mapping),fixture_edges=len(spec['fixture']['edges']),results=results),indent=2))
