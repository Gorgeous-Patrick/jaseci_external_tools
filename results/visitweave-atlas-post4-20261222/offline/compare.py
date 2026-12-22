"""Audit both timing layers against the actual normalized SQL shapes, per request."""
from merge import NEW, OLD, TARGET, read, rows, write
from collections import defaultdict, Counter
from statistics import mean
import math,csv

AT='atlas_lineage'
OP=['cyclic_root','alternate_scc','isolated']
ARM=['sequelize_original','reformulator','jac-off','jac-base-wait','jac-adaptive-wait','jac-adaptive-one-wait']
def save(name,data):
    path=NEW/name
    if path.is_file():
        assert rows(path)==[{k:str(v) for k,v in r.items()} for r in data]
        return
    with path.open('x') as f:
        w=csv.DictWriter(f,list(data[0]),lineterminator='\n')
        w.writeheader();w.writerows(data)
def get(root,name):
    return [d for d in rows(root/'results-s4'/(name+'.csv')) if d['app']==AT]
def phase(root,version):
    v=[]
    for pat,layer in [('atlas_lineage-main-*.json.gz','e2e'),('external-atlas_lineage-main-*.json.gz','dbtime')]:
        ps=sorted((root/'review_protocol').glob(pat))
        assert len(ps)==12
        for p in ps:
            r=read(p)
            assert r['passed'] and not r['unknown']
            a=r['cell']['arm']
            ev=[q for q in r['requests'] if q['phase']=='evaluation']
            assert len(ev)==24 and [q['operation_id'] for q in ev]==OP*8
            by_id=defaultdict(Counter)
            for c in r['counts']:
                assert c['error_statements']==c['skipped_statements']==0
                sh=c['shape']; n=c['exchanges']
                qs=[' '.join(s.split()) for s in r['shapes'][sh]]
                k=by_id[c['request_id']]
                k['ready_messages']+=n
                k[r['classification'][sh]['category']]+=n
                if 'Exact canonical type metadata lookup with optional snapshot export' in r['classification'][sh]['reasons']:
                    assert r['classification'][sh]['category']=='control'
                    k['type_map']+=n
                k[c['role']]+=n
                k['sql_statements_sent']+=n*len(qs)
                if any('picked_edges AS (' in s and 'b.id, b.kind,' in s and 'a.id, a.kind,' in s for s in qs):
                    k['worker_edge_join']+=n
                if any(s.startswith('SELECT n1.id, e1.id, n1.id, n1.kind,') and 'e1.props, e1.version' in s for s in qs):
                    k['native_edge_join']+=n
            for q in ev:
                k=by_id[q['request_id']]
                for f in ['ready_messages','id','payload','combined','control','foreground','background_prefetch','sql_statements_sent']:
                    assert k[f]==q.get(f,0),(p,f,k,q)
                assert k['type_map']==1
                if root==TARGET:
                    if a=='jac-off':assert k['native_edge_join']==k['combined'] and k['id']==0
                    else:assert k['worker_edge_join']==k['background_prefetch']==1,(a,k)
                else:assert k['native_edge_join']==k['worker_edge_join']==0
                v.append((layer,a,q['operation_id'],k))
    out=[]
    for layer in ['e2e','dbtime']:
        for a in ARM[2:]:
            for op in OP:
                cc=[k for x,y,z,k in v if (x,y,z)==(layer,a,op)]
                assert len(cc)==24
                out.append(dict(version=version,layer=layer,arm=a,operation=op,requests=len(cc),
                    **{f:mean(i[f] for i in cc) for f in ['ready_messages','foreground','background_prefetch','id','payload','combined','control','sql_statements_sent','native_edge_join','worker_edge_join','type_map']}))
    return out
def compare():
    out=[];ops=[]
    for root,ver in [(OLD,'post4'),(TARGET,'post4+edge21')]:
        detail=phase(root,ver)
        ops.extend(detail)
        for a in ARM:
            def one(n):
                one,=[r for r in get(root,n) if r['arm']==a]
                return one
            def vector(n,f):
                group=sorted((r for r in get(root,n+'-process') if r['arm']==a),key=lambda r:int(r['repeat']))
                assert [int(r['repeat']) for r in group]==[0,1,2]
                v=[float(r[f]) for r in group]
                assert math.isclose(mean(v),float(one(n)[f]),abs_tol=1e-7)
                return v
            db=one('dbtime');ex=one('exchanges')
            assert all(float(db[f])==0 for f in ['sql_error','sql_skipped','missing_durations'])
            n=float(ex['ready_messages'])
            assert n==float(db['foreground_exchanges'])+float(db['background_exchanges'])
            assert float(ex['sql_statements_sent'])==float(db['sql_completed'])
            jac=a.startswith('jac-')
            if jac:
                for layer in ['e2e','dbtime']:
                    assert n==sum(r['ready_messages']for r in detail if r['layer']==layer and r['arm']==a)
            out.append(dict(version=ver,arm=a,protocol_ms=db['protocol_union_ms'],protocol_process_ms=vector('dbtime','protocol_union_ms'),
                pg_ms=db['server_ms'],pg_process_ms=vector('dbtime','server_ms'),e2e_ms=one('e2e')['e2e_ms'] if jac else '',
                e2e_process_ms=vector('e2e','e2e_ms') if jac else '',**{f:ex[f] for f in ['ready_messages','sql_statements_sent','combined','id','payload','control']},
                foreground=db['foreground_exchanges'],background=db['background_exchanges']))
    save('comparison.csv',out);save('requests.csv',ops)
    for r in out:print(r['version'],r['arm'],r['protocol_ms'],r['pg_ms'],r['e2e_ms'],r['ready_messages'])
if __name__=='__main__':compare()
