"""Lossless one-hop row layouts. Caller must have proved literal type/kind/root predicates."""
import json
FULL='SELECT n1.id, e1.id, n1.kind, n1.arch_type, n1.arch_module, n1.fingerprint, n1.root_id, n1.src, n1.dst, n1.undirected, n1.props, n1.version, NULL::text'
BASE='SELECT n1.id, e1.id, n1.props, '
LAYOUTS={
    'J':FULL,
    'P':BASE+'n1.arch_module, n1.fingerprint, n1.version, n1.src, n1.dst, n1.undirected',
    'Q':BASE+'json_build_array(n1.arch_module,n1.fingerprint,n1.version,n1.src,n1.dst,n1.undirected)',
    'R':BASE+"n1.arch_module, n1.fingerprint, n1.version, CASE WHEN n1.src IS NOT NULL OR n1.dst IS NOT NULL OR n1.undirected IS DISTINCT FROM false THEN json_build_array(n1.src,n1.dst,n1.undirected) END",
}
def expand(arm, rows, tp, root):
    if arm=='J':return rows
    out=[]
    for r in rows:
        if arm=='P':
            nid,eid,props,module,fp,version,src,dst,undirected=r
        elif arm=='Q':
            nid,eid,props,meta=r
            module,fp,version,src,dst,undirected=json.loads(meta)
        elif arm=='R':
            nid,eid,props,module,fp,version,spill=r
            src,dst,undirected=json.loads(spill) if spill is not None else (None,None,False)
        else:raise ValueError(arm)
        out.append((nid,eid,'NodeAnchor',tp,module,fp,root,src,dst,undirected,props,version,None))
    return out
