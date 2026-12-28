"""Lower a proven two-hop read into one outer relation and a correlated read.
Keep the existing per-edge identity and full property validation. No schema hints.
"""
import json
from uuid import UUID
from itertools import groupby
from jaclang.runtime.ttg_ordered_pair import _number, _ordered_key
from jaclang.runtime.ttg_call_hops import emitters
from jaclang.runtime.ttg_flat_pair import compile_pair, _proof
from jaclang.access_policy import OWNER_ONLY

PREFIX='SELECT a.*,b.* FROM ('
def compile_projected(rules,gated,desc,fields=False,directed=False):
    if not gated or not OWNER_ONLY or not compile_pair(rules,gated,desc):
        return None
    params={}
    _,path,_,_=emitters(True,params)
    def view(rule,origin):
        hop=path(origin,rule,payload=True)
        _,sep,tail=hop.partition(' FROM anchors e JOIN anchors n ON ')
        if not sep or 'n.root_id = CAST(:actor_uuid AS uuid)' not in tail:
            raise ValueError('uncertified owner')
        if directed:
            if rule['hops'][0][2]!=2:raise ValueError('expected outgoing edge')
            join='n.id = CASE WHEN e.src = '+origin+' THEN e.dst ELSE e.src END'
            guard='(e.src = '+origin+' OR (e.undirected AND e.dst = '+origin+'))'
            if tail.count(join)!=1 or tail.count(guard)!=1:raise ValueError('unknown direction')
            tail=tail.replace(join,'n.id = e.dst').replace(guard,'e.src = '+origin+' AND NOT e.undirected')
        # The SQL enforces kind and owner. Keep endpoint fields even for nodes.
        props='n.props'
        if fields:
            # Project business fields directly and omit canonical envelope.
            # Exceptions carry their actual metadata, without a second fetch.
            props="""n.props->'archetype', CASE WHEN n.props - 'archetype' =
              jsonb_build_object('id',n.id,'root',n.root_id,'persistent',true,
               'version',n.version,'access',NULL,'__type__','NodeAnchor',
               '__module__','jaclang.runtime.archetype')
              THEN NULL ELSE n.props - 'archetype' END"""
        return ('SELECT n.id AS target_id,e.id AS edge_id,e.seq AS edge_seq,'
                'n.arch_type,n.arch_module,n.fingerprint,n.version,n.src,n.dst,n.undirected,'
                +props+sep+tail)
    a=view(rules[0],'CAST(:origin AS uuid)')
    b=view(rules[1],'a.target_id')
    if params!=desc['params']:return None
    return (PREFIX+a+') a LEFT JOIN LATERAL ('+b+') b ON TRUE '
            'LIMIT :row_limit')

def source(job):
    name=job['source_type']
    binding=job['graph_bindings'][name]
    if (job['source_module']!=binding['module'] or job['tree']['rules'][0]['source_type']!=name
        or not set(binding['fields']).issubset(job['node'])):
        return None
    return (str(job['origin']),name,binding['module'],{'archetype':job['node']})

def unpack(raw,owner):
    if raw[0] is None:
        if any(v is not None for v in raw):raise ValueError('partial empty')
        return (None,)*14
    target,edge,seq,name,mod,fp,ver,src,dst,und,props=raw[:11]
    if len(raw)==12:
        meta=raw[11]
        if meta is None:
            meta=dict(id=target,root=owner,persistent=True,version=ver,access=None,
                      __type__='NodeAnchor',__module__='jaclang.runtime.archetype')
        elif isinstance(meta,str):
            meta=json.loads(meta)
        if type(meta) is not dict:raise ValueError('invalid envelope')
        props=dict(meta,archetype=json.loads(props) if isinstance(props,str) else props)
    return target,edge,name,mod,seq,None,props,'NodeAnchor',fp,owner,src,dst,und,ver

def reconstruct(rows,limit,confirmed,origin,owner,fields):
    width=12 if fields else 11
    if (type(limit)!=int or limit<1 or type(confirmed)!=int or len(rows)!=confirmed
        or confirmed>limit or any(len(r)!=2*width for r in rows)):
        raise ValueError('invalid projected batch')
    if not rows:return [_proof(origin,(None,)*14,0)]
    # Reject a clipped physical result before any reconstruction. An outer
    # join contributes at least one row per first hop. Preserve NULLS LAST
    # and PostgreSQL uuid order on canonical wire UUIDs, for each hop.
    def sort_key(r):
        return (r[2] is None,r[2],r[1],r[width+2] is None,r[width+2],r[width+1])
    rows=sorted(rows,key=sort_key)
    expanded={}
    first=[]
    out=[]
    prev=None
    ids=set()
    for eid,copies in groupby(rows,key=lambda r:r[1]):
        group=list(copies)
        p=unpack(group[0][:width],owner)
        key=_ordered_key(p,0)
        if prev is not None and key<=prev or eid in ids or p[0] is None:
            raise ValueError('invalid first edge')
        prev=key
        ids.add(eid)
        first.append(p)
        children=[]
        seen=set()
        last=None
        for copy in group:
            if copy[:width]!=group[0][:width]:raise ValueError('conflicting parent')
            t=unpack(copy[width:],owner)
            if t[0] is None:
                if len(group)!=1:raise ValueError('mixed null')
            else:
                k=_ordered_key(t,0)
                if t[1] in seen or last is not None and k<=last:raise ValueError('invalid child order')
                seen.add(t[1])
                last=k
            children.append(t)
        if p[0] in expanded:
            if expanded[p[0]]!=(p[2:4]+p[6:],children):raise ValueError('inconsistent repeated member')
        else:
            expanded[p[0]]=(p[2:4]+p[6:],children)
            child=p[0],p[2],p[3],p[6]
            out.extend(_proof(child,_number(t,0,i,len(children)) if t[0] else t,1)
                       for i,t in enumerate(children,1))
        if len(out)+len(first)>limit:raise ValueError('logical cap')
    out.extend(_proof(origin,_number(t,0,i,len(first)),0) for i,t in enumerate(first,1))
    # Self-loops can also return the origin. Match every captured business field
    # and use the actual serialized metadata for the validator's identity check.
    for row in out:
        if row[1]==origin[0]:
            obj=json.loads(row[8]) if isinstance(row[8],str) else row[8]
            if any(k not in obj['archetype'] or obj['archetype'][k]!=v or
                   type(obj['archetype'][k])!=type(v) for k,v in origin[3]['archetype'].items()):
                raise ValueError('conflicting origin')
            origin[3]['archetype']=obj['archetype']
            break
    out.sort(key=lambda r:(str(r[0]),r[11],r[5] or 0))
    return out

class Deferred(dict):
    """Only demanded targets become AnchorRows, after relation validation."""
    def __init__(self,parse):
        super().__init__()
        self.parse=parse
    def __getitem__(self,k):
        row=dict.__getitem__(self,k)
        if type(row)==tuple:
            obj=self.parse(row)
            if obj.id!=k:raise ValueError('identity')
            self[k]=obj
            return obj
        return row

def defer(rows,parse):
    paths=[]
    objects=Deferred(parse)
    seen={}
    for r in rows:
        if len(r)!=19:raise ValueError('shape')
        k=r[1]
        if k is None:
            if any(v is not None for v in r[12:]):raise ValueError('null payload')
            paths.append(r[:12])
            continue
        if r[12]!='NodeAnchor' or r[18] is None:raise ValueError('metadata')
        v=k,r[12],r[3],r[4],*r[13:18],r[8],r[18],None
        if k not in seen:
            uid=UUID(str(k))
            props=json.loads(r[8]) if type(r[8])==str else r[8]
            if uid in objects or type(props)!=dict:raise ValueError('payload')
            objects[uid]=(*v[:9],props,*v[10:])
            seen[k]=(v,props)
        else:
            prior,props=seen[k]
            if prior!=v:raise ValueError('conflicting target')
        paths.append((*r[:8],props,*r[9:12]))
    return paths,objects
