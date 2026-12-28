"""Reconstruct Deep Jac and split RW writes on closed, hash-bound wire evidence."""
import io,shlex,tarfile
from phases_s2 import *
from remote_owned import ssh
add(F)
import classify,extract_phases_q as extract_phases_v3
def entry_shape(sql):
    """Recognize only the non-expanding two-rule entry projection in a7bdd86."""
    import re
    if not re.match(r'^WITH o0 AS \(SELECT CAST\([^()]+ AS uuid\) AS origin_id\), q0 AS \(',sql):return False
    if any(x in sql for x in ('/*','--',';','WITH RECURSIVE')):return False
    if sql.count('o1 AS (SELECT DISTINCT target_id AS origin_id FROM q0 WHERE target_id IS NOT NULL)')!=1:return False
    for i in (0,1):
        prefix=(f'q{i} AS (SELECT c.origin_id,m.target_id,m.edge_id,m.arch_type,m.arch_module,'
             'm.ord,m.arity,s.props AS source_props,m.target_props,'
             f's.arch_type AS source_type,s.arch_module AS source_module,{i}::bigint AS rule_id '
             f'FROM o{i} c JOIN anchors s ON s.id=c.origin_id LEFT JOIN LATERAL '
             '(SELECT n.id AS target_id, e.id AS edge_id, n.arch_type, n.arch_module, ')
        if sql.count(prefix)!=1:return False
    return (sql.count('n.props AS target_props FROM anchors e JOIN anchors n ON')==2
            and bool(re.search(r' SELECT \* FROM \(SELECT \* FROM q0 UNION ALL SELECT \* FROM q1\) paths ORDER BY origin_id,rule_id,ord LIMIT [:$%()A-Za-z_0-9]+$',sql)))

def reviewed(row, views, job):
    original=classify.classifiers
    entry=(job['app'],row['cell']['arm'])==('openmrs_concept_set','jac-base-wait')
    legacy=combined_shapes.wrap(original())
    from shape import MAPSQL
    controls={extract_phases_v3.canonical(prefix + MAPSQL)
              for prefix in ('SELECT ', 'SELECT pg_export_snapshot(), ')}
    def extend(statements,views):
        if len(statements)==1 and statements[0] in controls:
            return 'control',['Exact canonical type metadata lookup with optional snapshot export']
        if job['app'] in RWAPPS and len(statements)==1:
            import hashlib
            add(Z.parent/'visitweave-supplemental-recovery-20261217')
            from rw_shapes import RW
            key=hashlib.sha256(json.dumps(statements).encode()).hexdigest()
            if key in RW:return RW[key][0],[RW[key][1]]
        if entry and len(statements)==6 and entry_shape(statements[-1]) and all(legacy([s],views)[0]=='control' for s in statements[:5]):
            return 'combined',['Two-rule Base query projects target/edge IDs, source props and target props, sharing one Ready with five controls']
        return legacy(statements,views)
    try:
        classify.classifiers=lambda:extend
        out=classify.classify(row,views)
        if job['app'] in RWAPPS:
            from rw_shapes import RW
            reqs={q['request_id']:q for q in out['requests']}
            for key,(cat,_,sub) in RW.items():
                if not sub or key not in out['classification']:continue
                c=out['classification'][key]
                assert c['category']==cat
                if c['write_statement_subtypes']:continue
                c['write_statement_subtypes']={sub:1}
                for cnt in row['counts']:
                    if cnt['shape']==key:
                        q=reqs[cnt['request_id']];field='write_'+sub+'_statements'
                        q[field]=q.get(field,0)+cnt['exchanges']
        return out
    finally:classify.classifiers=original

def extract(r):
    arc=check(r['archive']);mapping=check(arc['restore_map'])
    assert arc['passed'] and arc['map_sha256']==arc['restore_map']['sha256']
    assert arc['path'].startswith('/home/baichuan/data/visitweave/cold-storage/db-images/')
    assert Path(arc['path']).name.startswith('batch-') and '..' not in Path(arc['path']).parts
    data=subprocess.run(ssh()+[shlex.join(['cat','--',arc['path']])],timeout=300,capture_output=True,check=True).stdout
    import hashlib
    assert len(data)==arc['bytes'] and hashlib.sha256(data).hexdigest()==arc['sha256']
    files={f['relative']:f for f in mapping['files']};docs={};s=None
    with tarfile.open(fileobj=io.BytesIO(data),mode='r|gz') as a:
        for t in a:
            assert t.isfile()
            if t.name=='RESTORE-MAP.json':continue
            f=files.pop(t.name)
            primary=t.name.endswith('/summary.json') and f['sha256']==r['summary']['sha256']
            if not (primary or (Path(t.name).name.startswith('live-wire-2-') and t.name.endswith(('.api.jsonl','.batch.jsonl')))):continue
            raw=a.extractfile(t).read()
            assert hashlib.sha256(raw).hexdigest()==f['sha256']
            if t.name.endswith('/summary.json'):
                assert r['summary']['sha256']==f['sha256'] and s is None
                s=json.loads(raw)
            else:docs[t.name]=raw
    assert not files and s and (docs or s['cell']['arm'] in ('sequelize_original','reformulator'))
    c=r['item']['cell']
    arm=c.get('arm') or ('jac-'+c['mode']+('-wait' if c['mode']!='off' else ''))
    assert s['cell']['arm']==arm and s['cell']['repeat']==c['repeat'],(s['cell'],arm)
    if s['cell']['arm'].startswith('jac-'):
        reduced=extract_phases_v3.reduce_cell(s,[(n,lambda v=v:v) for n,v in docs.items()],source=r['summary'])
    else:
        from js_wire import reduce_js
        reduced=reduce_js(s,r['summary'])
    out=reviewed(reduced,read(classify.SCALE/'fig7-view-registry-v1.json')['views'],r['item'])
    if out['unknown']:
        print('Unclassified',r['item']['key'],out['unknown'][0],flush=True)
    assert out['passed'],out['unknown'][:1]
    out.update(archive=r['archive'],item_key=r['item']['key'],shapes=reduced['shapes'],counts=reduced['counts'])
    return out
if __name__=='__main__':
    os.umask(0o077)
    folder=H/'deep_protocol';folder.mkdir(exist_ok=True)
    paths=[p for a in DEEP for p in sorted((H/'accepted').glob(a+'-main-*.json'))]
    assert len(paths)==120
    rw=[p for a in RWAPPS for p in sorted((H/'other-v2').glob('external-'+a+'-main-*.json.gz'))]
    assert len(rw)==36
    extra=sorted((H/'other-v2').glob('external-openmrs_concept_set-main-*-jac-base-wait.json.gz'))
    assert len(extra)==3
    extra=sorted(p for p in (H/'other-v2').glob('external-*-main-*.json.gz') if p not in rw and
                json.loads(gzip.decompress(p.read_bytes()))['item']['mode'] not in ('reformulator','sequelize_original'))
    assert len(extra)==108
    (H/'review_protocol').mkdir(exist_ok=True)
    rest=sorted(p for p in (H/'accepted').glob('*-main-*.json') if p not in paths)+sorted((H/'other-v2').glob('e2e-*-main-*.json.gz'))
    assert len(rest)==132
    for i,p in enumerate(paths+extra+rw+rest):
        r=json.loads(gzip.decompress(p.read_bytes())) if p.suffix=='.gz' else read(p)
        assert r['passed']
        dest=(folder if r['item']['app'] in DEEP else H/'review_protocol')/(r['item']['key']+'.json.gz')
        if dest.exists():
            v=json.loads(gzip.decompress(dest.read_bytes()))
            assert v['passed'] and v['archive']==r['archive'] and v['source']==r['summary'];continue
        x=extract(r)
        with gzip.open(dest,'xb',compresslevel=2) as f:f.write(json.dumps(x).encode())
        print(i+1,p.stem,flush=True)
