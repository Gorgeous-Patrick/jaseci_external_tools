"""Experimental SQL specialization for the native single-DB lab path.
Only trusted compiler templates. User-supplied type names remain bound data.
"""
import os,re,json
from collections import OrderedDict
from threading import Lock
from uuid import UUID
from types import MappingProxyType
from functools import lru_cache

ORIG = 'unnest(CAST(:origin AS uuid[])) WITH ORDINALITY AS f0(id, ord) LEFT JOIN anchors s1 ON s1.id = f0.id JOIN anchors e1 ON '
TYPE = re.compile(r'\((?P<a>e1?|n1?)\.arch_type\s*=\s*(?P<p>:\w+) OR (?P=a)\.arch_type IN \(SELECT type_name FROM graph_types WHERE ancestor\s*=\s*(?P=p)\)\)')
# Only materialize stored entries. Do not compute any extra transitive pairs.
MAX_PAIRS=4096
MAX_BINDS=256
MAPSQL="""(SELECT COALESCE(json_agg(json_build_array(t.ancestor,t.type_name)), '[]'::json)::text
 FROM (SELECT ancestor,type_name FROM graph_types WHERE ancestor<>type_name LIMIT 4097) t)"""
def decode(raw):
 if not isinstance(raw,str) or len(raw)>1048576:return None
 try:rows=json.loads(raw)
 except (ValueError,RecursionError):return None
 if type(rows)!=list or len(rows)>MAX_PAIRS:return None
 d={}
 for pair in rows:
  if type(pair)!=list or len(pair)!=2 or not all(isinstance(k,str) for k in pair):return None
  ancestor,child=pair
  if ancestor!=child:d.setdefault(ancestor,set()).add(child)
 return MappingProxyType({a:tuple(sorted(b)) for a,b in d.items()})

@lru_cache(256)
def scalar(sql):
 if not sql.startswith('SELECT n1.id, e1.id') or not sql.endswith(' ORDER BY f0.ord, e1.seq, e1.id'):return sql
 before,marker,body=sql.partition(' FROM '+ORIG)
 if not marker or 's1.' in body or 's1.' in before or ' JOIN anchors n1 ON ' not in body:return sql
 edge,node=body.split(' JOIN anchors n1 ON ',1)
 node=node.removesuffix(' ORDER BY f0.ord, e1.seq, e1.id')
 if any(x in edge+node for x in ('f0.ord',' LIMIT ',' OFFSET ',' WHERE e1.')):return sql
 return (before+' FROM anchors e1 JOIN anchors n1 ON '+node+' WHERE '+edge+' ORDER BY e1.seq, e1.id').replace('f0.id','CAST(:vw_single AS uuid)')

def project(sql,params,mapping,worker=False):
 if not worker:
  ids=params.get('origin')
  if type(ids) in (tuple,list) and len(ids)==1 and ':vw_single' not in sql and 'vw_single' not in params:
   try:single=str(UUID(str(ids[0])))
   except ValueError:single=None
   if single and scalar(sql)!=sql:
    sql=scalar(sql)
    params={k:v for k,v in params.items() if k!='origin'}
    params['vw_single']=single
 if mapping is None or 'graph_types' not in sql:return sql,params
 extra={}
 reuse={}
 def pick(m):
  p=m['p']
  name=params.get(p[1:])
  if type(name)!=str:return m[0]
  children=mapping.get(name,())
  col=m['a']+'.arch_type'
  if not children:return col+'='+p
  if name not in reuse:
   if len(extra)+len(children)>MAX_BINDS:return m[0]
   keys=['vw_sub_'+str(len(extra)+i) for i in range(len(children))]
   if any(k in params or ':'+k in sql for k in keys):return m[0]
   extra.update(zip(keys,children))
   reuse[name]=','.join(':'+k for k in keys)
  return col+' IN ('+p+','+reuse[name]+')'
 sql=TYPE.sub(pick,sql)
 return sql,dict(params,**extra) if extra else params

def install(emit):
 from jaclang.data.store import PgStore,TxnIsolation
 assert os.environ['SHAPE'] in ('1','1m')
 use=os.environ['SHAPE']=='1m'
 orig=PgStore._run
 batch0=PgStore.rows_batch
 snapshots=OrderedDict()
 lock=Lock()
 def stable(s):
  return s.txn_isolation() in (TxnIsolation.SERIALIZABLE,TxnIsolation.SNAPSHOT_READ_ONLY)
 def remember(s,raw,scope):
  mapping=decode(raw)
  s._type_snapshot=(s._conn,mapping)
  emit(dict(kind='map',scope=scope,valid=mapping is not None,ancestors=len(mapping or {})))
  return mapping
 def run(s,sql,params):
  with s._lock:
   text=sql.strip()
   if text.startswith('BEGIN '):
    s._type_export_safe=True
   elif not text.startswith(('SELECT ','SET LOCAL ')):
    # Changes made here need not be visible in a snapshot imported on another connection.
    s._type_export_safe=False
   if not text.startswith('SELECT '):
    s._type_snapshot=None
   if use and sql=='SELECT pg_export_snapshot()' and stable(s) and getattr(s,'_type_export_safe',False):
    entry=getattr(s,'_type_snapshot',None)
    if entry and entry[0] is s._conn:
     mapping=entry[1]
     token=orig(s,sql,params)[0][0]
    else:
     token,raw=orig(s,sql+', '+MAPSQL,params)[0]
     mapping=remember(s,raw,'export')
    with lock:
     snapshots[token]=mapping
     if len(snapshots)>256:snapshots.popitem(last=False)
    return [(token,)]
   return orig(s,sql,params)
 def batch(s,statements,isolation=None):
  with s._lock:
   s._type_snapshot=None
   s._type_export_safe=False
   result=batch0(s,statements,isolation)
   if isolation is not None and stable(s) and all(q.strip().startswith(('BEGIN ','SELECT ','SET LOCAL ','SET TRANSACTION ')) for q,_ in statements):
    s._type_export_safe=True
   return result
 if use:
  PgStore._run=run
  PgStore.rows_batch=batch
 def foreground(s,sql,params):
  mapping=None
  with s._lock:
   if use and stable(s) and TYPE.search(sql):
    entry=getattr(s,'_type_snapshot',None)
    if not entry or entry[0] is not s._conn:
     mapping=remember(s,orig(s,'SELECT '+MAPSQL,{})[0][0],'foreground')
    else:mapping=entry[1]
   return project(sql,params,mapping)
 def background(sql,params,job,statements):
  token=job.get('snapshot')
  if use and token and [t for t,p in statements if t.startswith('SET TRANSACTION SNAPSHOT')]==["SET TRANSACTION SNAPSHOT '"+token+"'"]:
   with lock:mapping=snapshots.get(token)
   if mapping is not None:return project(sql,params,mapping,True)
  return sql,params
 return foreground,background

