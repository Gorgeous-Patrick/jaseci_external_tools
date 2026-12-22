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
def joined(sql,params,worker,excluded):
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
 return text,params
def unpack(rows):
 paths=[];objs={}
 for row in rows:
  paths.append(tuple(row[:-13]))
  if row[-12] is not None:
   obj=parse(row[-12:]);assert obj.id not in objs;objs[obj.id]=obj
 return paths,objs
def install(emit):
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
 # Fuse only read-only, exact one-hop node-pair projections.
 oldpairs=qp._sql_pairs
 def pairs(mem,origin_ids,q,upto,*a,**kw):
  prev=getattr(state,'mem',None)
  state.mem=mem if not q.edges_only and len(q.hops)==1 and upto==1 and not mem._dirty and not mem._deleted else None
  try:return oldpairs(mem,origin_ids,q,upto,*a,**kw)
  finally:state.mem=prev
 qp._sql_pairs=pairs
 oldrows=PgStore.rows
 def rows(self,sql,params):
  mem=getattr(state,'mem',None)
  if mem is None or mem.store is not self or not sql.startswith('SELECT n1.id, e1.id FROM ') or not sql.endswith('ORDER BY f0.ord, e1.seq, e1.id'):
   return oldrows(self,sql,params)
  skip=None if local_only else set(mem.__mem__) | set(mem.__raw_mem__)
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
   # The joined projection supplies only target nodes. Edge visits and
   # edge probes also consume edge anchors. Keep the original path batch
   # open for load_full() on that same snapshot in these cases.
   cert=job['tree']
   if cert.get('traversal')=='visit_dependencies' and any(
     rule.get('edge_visit') or 'edge_probe' in rule for rule in cert['rules']):
    return original_batch(self,statements,isolation)
   sql,params=statements[-1]
   if re.search(r'order by "?origin_id"?(?: ASC)?,\s*(?:"?rule_id"?(?: ASC)?,\s*)?"?ord"?(?: ASC)?\s+limit',sql,re.I):
    query=joined(sql,params,True,None if local_only else set(job['excluded']))
    # Setup, combined data statement and original cleanup use one Sync.
    import bg_prepared
    first=bg_prepared.finish(self,statements[:-1]+[query],job)[:len(statements)]
    paths,objects=unpack(first[-1]);first[-1]=paths
    state.combined=objects
    return first
  return original_batch(self,statements,isolation)
 PgStore.rows_batch=batch

