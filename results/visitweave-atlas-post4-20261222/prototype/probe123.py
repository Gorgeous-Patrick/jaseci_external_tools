"""Read-only lab prototype. Excludes partial/mixed/write scopes. Preserves existing validators."""
import os, threading, json, re
from uuid import UUID
from jaclang.data.store import PgStore,AnchorRow
from jaclang.server.session import Session
from jaclang.runtime.archetype import NodeAnchor,EdgeAnchor
from jaclang.data.serializer import Serializer
from jaclang.data import query_planner as qp
import jaclang.runtime.ttg_access_plan as ap

local_only=os.environ['EXCLUSION']=='local'
variant=os.environ['VW_DIAG']
assert variant in ('fuse','lazy','both')
lazy=variant in ('lazy','both')
fused=variant in ('fuse','both')
state=threading.local()
def uid(x):return UUID(str(x)) if x else None
columns="""a.id, a.kind, a.arch_type, a.arch_module, a.fingerprint,
 a.root_id, a.src, a.dst, a.undirected, a.props, a.version, """
adj="""CASE WHEN a.kind = 'NodeAnchor' THEN
 (SELECT string_agg(e.id::text, ',' ORDER BY e.seq, e.id)
 FROM anchors e WHERE e.src = a.id OR e.dst = a.id) END"""
project=columns+("NULL::text" if lazy else adj)
def parse(r):
 assert len(r)==12 and r[0]
 return AnchorRow(id=uid(r[0]),kind=r[1],arch_type=r[2],arch_module=r[3],fingerprint=r[4],
  root_id=uid(r[5]),src=uid(r[6]),dst=uid(r[7]),undirected=r[8],
  props=r[9] if isinstance(r[9],dict) else json.loads(r[9]),version=int(r[10]),
  adjacency=None if lazy or r[1]!='NodeAnchor' else list(dict.fromkeys(uid(x) for x in (r[11] or '').split(',') if x)))
def joined(sql,params,worker,excluded,with_edges=False):
 # Keep every native ordered result row; attach each target payload once.
 # Worker templates explicitly order by origin,rule,ord; native uses unique ordinality,seq,id.
 if worker:
  assert re.search(r'order by "?origin_id"?(?: ASC)?,\s*(?:"?rule_id"?(?: ASC)?,\s*)?"?ord"?(?: ASC)?\s+limit',sql,re.I)
  # same order as validated 12/14-column template, including empty markers
  ordering='r.origin_id,r.rule_id,r.ord' if 'rule_id' in sql.lower().rsplit('order by',1)[-1] else 'r.origin_id,r.ord'
  sub='SELECT r.*,row_number() over(order by '+ordering+') as vw_order FROM ('+sql+') r'
  target='target_id'
 else:
  assert sql.startswith('SELECT n1.id, e1.id FROM ') and sql.endswith('ORDER BY f0.ord, e1.seq, e1.id')
  sub=sql.replace('SELECT n1.id, e1.id FROM ','SELECT n1.id AS target_id,e1.id AS edge_id,row_number() over(order by f0.ord,e1.seq,e1.id) as vw_order FROM ',1)
  target='target_id'
 guard=''
 if excluded and not local_only:
  guard=' AND NOT (v.target_id = ANY(CAST(:vw_cached AS uuid[])))'
  params=dict(params,vw_cached=list(map(str,excluded)))
 if worker and ordering=='r.origin_id,r.ord':
  # Single-rule closed output tree only. The original validation checks
  # keys == {origin} union accepted targets, including terminal empty markers.
  # Keep the complete ordered raw relation rows for that validation.
  guard+=' AND EXISTS (SELECT 1 FROM vw_paths ok WHERE ok.origin_id=v.target_id)'
 text=f"""WITH vw_paths AS MATERIALIZED ({sub}),
 picked AS (SELECT v.target_id,min(v.vw_order) AS vw_order FROM vw_paths v
 WHERE v.target_id IS NOT NULL {guard} GROUP BY v.target_id)
 SELECT p.*,{project} FROM vw_paths p
 LEFT JOIN picked k ON k.vw_order=p.vw_order
 LEFT JOIN anchors a ON a.id=k.target_id ORDER BY p.vw_order"""
 if with_edges:
  # Every path (including empty markers) survives. An edge and a node
  # may each appear multiple times. Deduplicate their payloads separately.
  assert local_only and lazy and not excluded
  assert worker and ordering=='r.origin_id,r.rule_id,r.ord'
  edge_project=columns.replace('a.', 'b.')+'NULL::text'
  text=f'''WITH vw_paths AS MATERIALIZED ({sub}),
    picked AS (SELECT target_id,min(vw_order) AS vw_order FROM vw_paths
                WHERE target_id IS NOT NULL GROUP BY target_id),
    picked_edges AS (SELECT edge_id,min(vw_order) AS vw_order FROM vw_paths
                WHERE edge_id IS NOT NULL GROUP BY edge_id)
    SELECT p.*,{project.replace("a.props","NULL::jsonb")},{edge_project.replace("b.props","NULL::jsonb")} FROM vw_paths p
    LEFT JOIN picked k ON k.vw_order=p.vw_order
    LEFT JOIN anchors a ON a.id=k.target_id
    LEFT JOIN picked_edges j ON j.vw_order=p.vw_order
    LEFT JOIN anchors b ON b.id=j.edge_id ORDER BY p.vw_order'''
 return text,params
def native_edges(sql):
 # Both anchor aliases are already in the native join. No second join and
 # no new filters. Keep ordinality, ACL predicates and positional parameters.
 assert lazy and local_only
 return sql.replace('SELECT n1.id, e1.id FROM ',
  'SELECT n1.id, e1.id, '+project.replace('a.','n1.')+', '+project.replace('a.','e1.')+' FROM ',1)

def unpack_native(rows):
 paths=[];objects={}
 for r in rows:
  if len(r)!=26:raise ValueError('Invalid edge projection')
  paths.append((r[0],r[1]))
  for key,raw,kind in ((r[0],r[2:14],'NodeAnchor'),(r[1],r[14:],'EdgeAnchor')):
   if not key or uid(raw[0])!=uid(key) or raw[1]!=kind:raise ValueError('Invalid edge identity')
   if uid(key) not in objects:objects[uid(key)]=parse(raw)
 return paths,objects

def unpack_edges(rows):
 paths=[];objects={};required=set()
 for r in rows:
  path=tuple(r[:-25])
  if len(path)!=15 or int(r[-25])!=len(paths)+1:
   raise ValueError('Invalid path width/order')
  paths.append(path)
  pair=path[1:3]
  if (pair[0] is None)!=(pair[1] is None):
   raise ValueError('Partial edge path')
  for key,raw,kind in zip(pair,(r[-24:-12],r[-12:]),('NodeAnchor','EdgeAnchor')):
   if key is not None:required.add(uid(key))
   if raw[0] is not None:
    # Reuse the same props already projected for the 15-column validator.
    attrs=path[8] if kind=='NodeAnchor' else path[14]
    obj=parse((*raw[:9],attrs,*raw[10:]))
    if obj.id!=uid(key) or obj.kind!=kind or obj.id in objects:
     raise ValueError('Invalid edge join identity/kind')
    objects[obj.id]=obj
 if required!=objects.keys():raise ValueError('Incomplete edge join')
 return paths,objects

def unpack(rows):
 paths=[];objs={}
 for row in rows:
  paths.append(tuple(row[:-13]))
  if row[-12] is not None:
   obj=parse(row[-12:]);assert obj.id not in objs;objs[obj.id]=obj
 return paths,objs
# Narrow foreground-only variant. Use the already joined target.
_NATIVE="SELECT n1.id, e1.id FROM "
_DIRECT="SELECT n1.id, e1.id, "+project.removeprefix("a.id, ").replace("a.","n1.")+" FROM "
def native_project(sql):
 return sql.replace(_NATIVE,_DIRECT,1)
def decode_native(rows):
 paths=[];objects={}
 for row in rows:
  if len(row)!=13 or row[0] is None or row[1] is None or row[2]!='NodeAnchor':
   raise ValueError('Missing target, edge or invalid anchor type')
  paths.append((row[0],row[1]))
  key=uid(row[0])
  if key not in objects:
   obj=parse((row[0],*row[2:]))
   objects[key]=obj
 return paths,objects

def install(emit):
 import shape
 fg,bg=shape.install(emit)
 if os.environ.get('POST')=='1':
  from pathlib import Path
  import owner_inline
  ap._owner=owner_inline
  ap._post_project=fg
  ap._post_emit=emit
  path=Path(__file__).with_name('enqueue.py')
  assert Path(ap.__file__).read_bytes()==path.with_name('upstream.py').read_bytes()
  exec(compile(path.read_text(),str(path),'exec'),vars(ap))
  ap.BackgroundSQLRun.enqueue=ap.enqueue
 raw=PgStore.rows
 def specialized(self,sql,params):
  with self._lock:
   if sql.startswith("SELECT n1.id, e1.id"):
    sql,params=fg(self,sql,params)
   return raw(self,sql,params)
 PgStore.rows=specialized
 origload=PgStore.load_full
 def load(self,ids,_batch_end=False):
  if _batch_end and getattr(state,'combined',None) is not None:
   objects=state.combined
   state.combined=None
   # No cache publication until original relation checks have succeeded.
   want=set(ids)
   assert want.issubset(objects), (len(want),len(objects))
   emit(dict(kind='included',fetched=len(objects),used=len(want)))
   return {i:objects[i] for i in ids}
  if not lazy:return origload(self,ids,_batch_end)
  sql='SELECT '+project+' FROM anchors a WHERE a.id = ANY(CAST(:ids AS uuid[]))'
  args=dict(ids=[str(i) for i in ids])
  if not ids:
   if _batch_end:self._finish_read_batch([])
   return {}
  rows=self._finish_read_batch([(sql,args)])[0] if _batch_end else self._run(sql,args)
  return {obj.id:obj for obj in map(parse,rows)}
 PgStore.load_full=load
 if lazy:
  # Preserve default semantics for access to edges (including serialization).
  # Only _persist_hash can suppress loading: it drops edges unconditionally.
  gl=Session._materialize.__globals__
  persisted=gl['_persist_hash']
  def ph(a):
   prev=getattr(state,'hashing',None)
   state.hashing=a
   try:return persisted(a)
   finally:state.hashing=prev
  gl['_persist_hash']=ph
  original=Session._materialize
  def materialize(mem,row,edge_ids=None):
   existing=mem.__mem__.get(row.id)
   a=original(mem,row,edge_ids)
   if isinstance(a,NodeAnchor) and a is not existing and edge_ids is None and mem.store is not None:
    a.__dict__['_vw_pending']=mem
   return a
  Session._materialize=materialize
  oldget=NodeAnchor.__getattribute__
  def get(self,k):
   if k=='edges' and getattr(state,'hashing',None) is not self:
    data=oldget(self,'__dict__')
    mem=data.get('_vw_pending')
    if mem is not None:
     if mem.__mem__.get(self.id) is not self or not mem.store.in_txn():raise RuntimeError('Lazy adjacency outside owning session')
     rows=mem.store.rows('SELECT e.id FROM anchors e WHERE e.src=:vw_node OR e.dst=:vw_node ORDER BY e.seq,e.id',{'vw_node':str(self.id)})
     vals=[Serializer._id_to_stub(EdgeAnchor,str(r[0])) for r in rows if uid(r[0]) not in mem._deleted]
     assert all(isinstance(x,EdgeAnchor) for x in vals)
     data['edges']=vals
     del data['_vw_pending']
     emit(dict(kind='lazy_edges',size=len(vals)))
   return oldget(self,k)
  NodeAnchor.__getattribute__=get
 if not fused:return
 # Exact one-hop node projections and explicit edge visits only.
 oldpairs=qp._sql_pairs
 def pairs(mem,origin_ids,q,upto,*a,**kw):
  prev=getattr(state,'mem',None)
  old_edge=getattr(state,'include_edges',False)
  state.include_edges=bool(q.edges_only and q.from_visit and local_only and lazy)
  state.mem=mem if (not q.edges_only or state.include_edges) and len(q.hops)==1 and upto==1 and not mem._dirty and not mem._deleted else None
  try:return oldpairs(mem,origin_ids,q,upto,*a,**kw)
  finally:state.mem=prev;state.include_edges=old_edge
 qp._sql_pairs=pairs
 oldrows=PgStore.rows
 def rows(self,sql,params):
  mem=getattr(state,'mem',None)
  if mem is None or mem.store is not self or not sql.startswith('SELECT n1.id, e1.id FROM ') or not sql.endswith('ORDER BY f0.ord, e1.seq, e1.id'):
   return oldrows(self,sql,params)
  skip=None if local_only else set(mem.__mem__) | set(mem.__raw_mem__)
  if state.include_edges:
   paths,objs=unpack_native(oldrows(self,native_edges(sql),params))
  elif lazy and local_only and ' JOIN anchors n1 ON ' in sql and ' JOIN anchors e1 ON ' in sql:
   paths,objs=decode_native(oldrows(self,native_project(sql),params))
  else:
   paths,objs=unpack(oldrows(self,*joined(sql,params,False,skip)))
  duplicates=0
  for k,v in objs.items():
   with mem._raw_lock:
    resident=k in mem.__mem__ or k in mem.__raw_mem__ or k in mem._deleted
   if resident:duplicates+=1
   else:mem.store_raw(k,v)
  emit(dict(kind='native_join',loaded=len(objs),duplicates=duplicates,pairs=len(paths)))
  return paths
 PgStore.rows=rows
 original_work=ap._background_work_impl
 def work(job):
  state.job=job
  try:return original_work(job)
  finally:state.job=None;state.combined=None
 ap._background_work_impl=work
 original_batch=PgStore.rows_batch
 def batch(self,statements,isolation=None):
  job=getattr(state,'job',None)
  if job and job.get('tree') and isolation is not None and len(statements)>1 and statements[-2][0]=='SELECT pg_backend_pid()':
   cert=job['tree']
   edges=False
   if cert.get('traversal')=='visit_dependencies':
    rules=cert['rules']
    if any('edge_probe' in rule for rule in rules):return original_batch(self,statements,isolation)
    if any(r.get('edge_visit') for r in rules):
     edges=bool(local_only and lazy and all(r.get('edge_visit') for r in rules))
     if not edges:return original_batch(self,statements,isolation)
   sql,params=statements[-1]
   if re.search(r'order by "?origin_id"?(?: ASC)?,\s*(?:"?rule_id"?(?: ASC)?,\s*)?"?ord"?(?: ASC)?\s+limit',sql,re.I):
    sql,params=bg(sql,params,job,statements)
    if edges and 'rule_id' not in sql.lower().rsplit('order by',1)[-1]:
     return original_batch(self,statements,isolation)
    query=joined(sql,params,True,None if local_only else set(job['excluded']),edges)
    # Setup, combined data statement and original cleanup use one Sync.
    import bg_prepared
    first=bg_prepared.finish(self,statements[:-1]+[query],job)[:len(statements)]
    paths,objects=unpack_edges(first[-1]) if edges else unpack(first[-1]);first[-1]=paths
    state.combined=objects
    return first
  return original_batch(self,statements,isolation)
 PgStore.rows_batch=batch

