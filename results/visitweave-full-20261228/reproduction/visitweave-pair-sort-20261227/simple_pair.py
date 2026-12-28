"""Restricted scalar rendering for certified compiler reads. No arbitrary SQL."""
import re
from uuid import UUID

class ScalarRead(str):
    _vw_scalar_read=True

def render(sql, params):
    if (not sql.startswith('SELECT a.*,b.* FROM (') or not sql.endswith('LIMIT :row_limit')
        or any(w in sql for w in (';', '--', '/*', '$', '\x00', '"', '\\'))):
        return sql,params
    # Reject all other SQL, including other quoted tokens and JSON predicates.
    if "'" in sql.replace("'NodeAnchor'",'').replace("'EdgeAnchor'",''):
        return sql,params
    values={}
    for k,v in params.items():
        if k in ('origin','actor_uuid'):
            if type(v) not in (str,UUID) or not re.fullmatch(r'[0-9a-fA-F-]{36}',str(v)):
                return sql,params
            values[k]="'"+str(v)+"'"
        elif k=='row_limit' and type(v) is int and 0<v<2**31:
            values[k]=str(v)
        elif type(v) is str and re.fullmatch('[a-zA-Z_][a-zA-Z_0-9]*',v) and re.fullmatch(r'p[0-9]+',k):
            values[k]="'"+v+"'"
        else:
            return sql,params
    pattern=r':([a-zA-Z_][a-zA-Z_0-9]*)'
    if not {'origin','actor_uuid','row_limit'}<=values.keys() or set(re.findall(pattern,sql))!=values.keys():
        return sql,params
    return ScalarRead(re.sub(pattern,lambda m:values[m[1]],sql)),{}
