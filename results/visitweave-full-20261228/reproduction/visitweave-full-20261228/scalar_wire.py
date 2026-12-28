"""Only the compiler's scalar or ordered UUID-array node projection. Never quote arbitrary input."""
from functools import lru_cache
import re
from uuid import UUID

START = 'SELECT n1.id, e1.id, n1.kind, n1.arch_type, n1.arch_module, n1.fingerprint, n1.root_id, n1.src, n1.dst, n1.undirected, n1.props, n1.version, NULL::text FROM anchors e1 JOIN anchors n1 ON '
END = ' ORDER BY e1.seq, e1.id'
ARRAY_START = (START.split(' FROM ')[0]+' FROM unnest(CAST(:origin AS uuid[])) WITH ORDINALITY AS f0(id, ord) '
               'LEFT JOIN anchors s1 ON s1.id = f0.id JOIN anchors e1 ON ')
ARRAY_END = ' ORDER BY f0.ord, e1.seq, e1.id'
MAX_ORIGINS = 16384  # larger lists keep the original bind path
TOKEN = re.compile(r'(?<!:):([A-Za-z_]\w*)',re.ASCII)
SAFE = re.compile(r'[A-Za-z0-9_./:@ -]{0,256}')
UID = re.compile(r'[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}')
@lru_cache(128)
def template(sql):
    s=' '.join(sql.split())
    if s.startswith(START) and s.endswith(END) and 'CAST(:vw_single AS uuid)' in s:
        origin='vw_single'
    elif (s.startswith(ARRAY_START) and s.endswith(ARRAY_END) and s.count(':origin')==1
          and ' JOIN anchors n1 ON ' in s and 'n1.root_id = CAST(:h1amu AS uuid)' in s):
        origin='origin'
    else:
        return
    if any(k in sql for k in (';', '--', '/*', '*/', '$', '"', '\\', '\0', '%')):
        return
    # All embedded literals must be fixed identifier tokens.
    unquoted=re.sub("'[a-zA-Z_][a-zA-Z0-9_]*'", '',sql)
    if "'" in unquoted or TOKEN.findall(unquoted)!=TOKEN.findall(sql):
        return
    tokens=TOKEN.split(sql)
    keys=frozenset(tokens[1::2])
    if not {origin,'h1amu','h1n0t','h1et'}<=keys:return
    if not all(k in (origin,'h1amu','h1n0t','h1et') or re.fullmatch(r'h1np[0-9]+v',k) for k in keys):return
    return keys,tokens[0],list(zip(tokens[1::2],tokens[2::2]))

def render(sql,params):
    if not sql.startswith('SELECT n1.id, e1.id,'):return
    plan=template(sql)
    if plan is None or plan[0]!=params.keys():return
    quoted={}
    for k,v in params.items():
        if k=='origin':
            if type(v) not in (list,tuple) or not 2<=len(v)<=MAX_ORIGINS:return
            # Use the same array input as PgWire._array_literal, including
            # duplicate origins and their order. UUIDs cannot contain quotes.
            ids=[]
            for item in v:
                if type(item) not in (str,UUID) or not UID.fullmatch(str(item)):return
                ids.append('"'+str(item)+'"')
            v='{'+','.join(ids)+'}'
        elif k in ('vw_single','h1amu'):
            if type(v) not in (str,UUID) or not UID.fullmatch(str(v)):return
        elif type(v) is str:
            if not SAFE.fullmatch(v):return
        elif type(v) is bool:v='true' if v else 'false'
        elif type(v) is not int or not -2**63<=v<2**63:return
        quoted[k]="'"+str(v)+"'"
    return plan[1]+''.join(quoted[k]+right for k,right in plan[2])

def install():
    from jaclang.data import pgwire
    pgwire.PgWireConnection._vw_read_render=staticmethod(render)
