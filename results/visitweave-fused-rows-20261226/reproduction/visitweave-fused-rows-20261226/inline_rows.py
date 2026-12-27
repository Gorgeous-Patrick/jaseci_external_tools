"""Projection-only experiment for pinned, node-only, 12-field worker results."""
import atexit, json, os, threading
from hashlib import sha256
from pathlib import Path

FIELDS = ('kind', 'fingerprint', 'root_id', 'src', 'dst', 'undirected', 'version')
INNER = ','.join('n.'+f for f in FIELDS)
OUTER = ','.join('m.'+f for f in FIELDS)
OUT = ('SELECT c.origin_id,m.target_id,m.edge_id,m.arch_type,m.arch_module,m.ord,m.arity,'
       's.props AS source_props,m.target_props,s.arch_type AS source_type,s.arch_module AS source_module,')
MARK = ('SELECT c.origin_id,NULL::uuid AS target_id,NULL::uuid AS edge_id,NULL::text AS arch_type,'
        'NULL::text AS arch_module,NULL::bigint AS ord,NULL::bigint AS arity,s.props AS source_props,'
        'NULL::jsonb AS target_props,s.arch_type AS source_type,s.arch_module AS source_module,-1::bigint AS rule_id')
PATH = 'SELECT n.id AS target_id,e.id AS edge_id,n.arch_type,n.arch_module,row_number() OVER (ORDER BY e.seq,e.id) AS ord,count(*) OVER () AS arity,n.props AS target_props'
HELPER = 'SELECT n.id AS target_id, e.id AS edge_id, n.arch_type, n.arch_module, row_number() OVER (ORDER BY e.seq,e.id) AS ord, count(*) OVER () AS arity, n.props AS target_props'
TAIL = ' paths ORDER BY origin_id,rule_id,ord LIMIT :row_limit'
def project(sql):
    """Recognize only literal output arms. No substitution on discovery/frontier SELECTs."""
    if not sql.endswith(TAIL):
        return None
    visit = MARK in sql
    if visit:
        if sql.count(MARK)!=1 or MARK+' FROM reached c' not in sql or 'primary_paths' in sql:
            return None
        sql=sql.replace(MARK,MARK+','+','.join(['NULL']*len(FIELDS)))
    elif 'SELECT * FROM (SELECT * FROM q0 UNION ALL SELECT * FROM q1)'+TAIL not in sql:
        return None
    count=sql.count(OUT)
    if not count or (not visit and count!=2):
        return None
    for i in range(count):
        rel='reached' if visit else 'o'+str(i)
        key=OUT+str(i)+'::bigint AS rule_id'
        body=(' FROM '+rel+' c JOIN anchors s ON s.id=c.origin_id LEFT JOIN LATERAL ('+
              (PATH if visit else HELPER))
        suffix=' FROM anchors e JOIN anchors n ON n.id'+('=CASE' if visit else ' = CASE')
        if sql.count(key+body+suffix)!=1:
            return None
        sql=sql.replace(key+body+suffix,key+','+OUTER+body+','+INNER+suffix)
    # Preserve the pinned worker transaction and PgWire matcher. Explicit outer order.
    return "WITH vw_paths AS MATERIALIZED ("+sql+") SELECT * FROM vw_paths ORDER BY origin_id,rule_id,ord"

def decode(rows, parse):
    """Retain every ordered proof row. Build one raw anchor per target in this statement."""
    paths, objects, seen = [], {}, {}
    for row in rows:
        if len(row)!=19:
            raise ValueError('Invalid inline projection width')
        key=row[1]
        if key is None:
            if any(v is not None for v in row[12:]):
                raise ValueError('Unexpected metadata on null marker')
            paths.append(tuple(row[:12]))
            continue
        if row[12]!='NodeAnchor' or row[18] is None:
            raise ValueError('Unexpected target kind or version')
        payload=(key,row[12],row[3],row[4],*row[13:18],row[8],row[18],None)
        prev=seen.get(key)
        if prev is None:
            obj=parse(payload)
            if obj.id in objects or type(obj.props) is not dict:
                raise ValueError('Inconsistent inline identity or properties')
            objects[obj.id]=obj
            seen[key]=(payload,obj.props)
            props=obj.props
        else:
            if payload!=prev[0]:
                raise ValueError('Conflicting projection for one anchor')
            props=prev[1]
        # Existing validators accept decoded JSON. No change to the source proof.
        paths.append((*row[:8],props,*row[9:12]))
    return paths,objects

def install():
    cfg=Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG'])
    if cfg.name!='service-config-2.json':return
    import probe123 as pp
    orig,unpack=pp.joined,pp.unpack
    local=threading.local()
    stats=dict(direct=0,legacy=0,rows=0,objects=0)
    def joined(sql,params,worker,excluded,with_edges=False):
        local.direct=False
        if worker and not with_edges and pp.local_only and pp.lazy and excluded is None:
            direct=project(sql)
            if direct:
                local.direct=True
                stats['direct']+=1
                return direct,params
            stats['legacy']+=1
        return orig(sql,params,worker,excluded,with_edges)
    def split(rows):
        if not getattr(local,'direct',False):
            return unpack(rows)
        local.direct=False
        paths,objs=decode(rows,pp.parse)
        stats['rows']+=len(paths)
        stats['objects']+=len(objs)
        return paths,objs
    pp.joined,pp.unpack=joined,split
    def save():
        with (cfg.parent/'fast-proof.json').open('x') as f:
            json.dump(dict(source=sha256(Path(__file__).read_bytes()).hexdigest(),layout=stats),f)
    atexit.register(save)
