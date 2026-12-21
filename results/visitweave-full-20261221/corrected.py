"""Only refresh ERPNext source, seed, object mapping and derived plans; no measurement carry."""
from batch_v3 import *
APP='erpnext_cost_rollup'
I=M/'visitweave-db-volume-images-20261216'
ATT='corrected-dec20-v1'
SEQ=I/'sequences'/ATT/'index.json'
SEED=I/'seeds'/(APP+'-'+ATT)
ER=H/'erp'
CODE=W/'jaseci_external_tools/conditional_business_suite'/APP
def meta():
    p=read(SEED/'prepared.json')
    old=read(M/'visitweave-fidelity-short-20261219/current'/APP/'case.json')
    assert p['operations']==old['operations'] and [o['op_id']for o in p['operations']]==['root','subassembly','bom_6']
    for k in ['fixture','business_source','oracle']:
        r=p['fixture_metadata'][k]
        assert ref(r['path'])['sha256']==r['sha256']==old['fixture_metadata'][k]['sha256']
    assert read(SEED/'seed-result.json')['passed']
    return p
def compile_new():
    from verify_selected import load_prepared
    meta()
    ER.mkdir()
    pr,j=load_prepared(SEED)
    v=adapt(read(SEED/'version.json'))
    write(ER/'version.json',v)
    j.compile_catalog(pr,v,ER/'compiled.json',timeout=300)
    assert next(x for x in read(ER/'compiled.json')['walkers']if x['walker']=='CostCollect')['blocks'][0]['descriptor']['kind']=='output_tree'
    print('compiled ERPNext',flush=True)
def count_new():
    sys.path.insert(0,str(Z.parent/'visitweave-large-db-diagnostics-20261216'))
    import adapter
    b=read(S/'counts-final17-carry-v1/plan.json')
    c=next(c for c in b['cells']if c['app']==APP)
    vr=b['bindings'][c['binding']]['version']
    v=adapt(check(vr))
    vr=write(ER/'count-version.json',v)
    adapter.compile_catalog(SEED,vr,ER/'count-catalog.json',kind='counts')
    assert read(ER/'count-catalog.json')['passed']
def replace_refs(items,im=None,img=None):
    sources=[]
    for x in items:
        p=Path(x['path'])
        q=p
        if im:
            for k in ('seed','owner','build','image','restore'):
                if p.is_relative_to(im[k]):
                    q=Path(img[k])/p.relative_to(im[k]);break
        if p in (CODE/'fixtures.py',CODE/'oracle.py') or p!=q:
            x=ref(q)
        sources.append(x)
    return sources
def image():
    r=read(SEQ); assert r['passed'] and not r['cleanup_errors']
    img,=r['accepted']
    assert img['app']==APP and img['seed']==str(SEED)
    for key in ('image','build','restore'):assert read(img[key])['passed']
    return img
def finish():
    img=image();pr=meta()
    result=read(Path(img['build']).parent/'remote-result.json')
    n=result['copies']+1
    size=int(img['restored_bytes'])
    assert 5e9<=size<=10e9 and result['passed'] and result['selected_exact_equal']
    rows=list(csv.DictReader((H/'draft-workloads.csv').open()))
    row=next(r for r in rows if r['app']==APP)
    nn,ne=[int(row[k]) for k in ('selected_nodes','selected_edges')]
    total=int(result['structural_verification']['rows'])
    assert total==n*(nn+ne+1)+4 and result['structural_verification']['bad_edges']==0
    row.update(database_bytes=size,GB=f'{size/1e9:.9f}',GiB=f'{size/2**30:.6f}',instances=n,database_nodes=nn*n,database_edges=ne*n,runtime_roots=n+4,anchors_rows=total)
    with (H/'workloads.csv').open('x') as f:
        w=csv.DictWriter(f,list(row),lineterminator='\n');w.writeheader();w.writerows(rows)
    for stage in ['pilot','main']:
        orig,=S.glob(f'{APP}-{stage}-*/plan.json')
        x=read(orig)
        x.update(sources=replace_refs(x['sources'],x['image'],img),image=img,catalog=ref(ER/'compiled.json'),source_sequence=ref(SEQ),pilot=None)
        assert x['native_ready']
        for f in x['sources']:assert f==ref(f['path']),f['path']
        write(ER/(stage+'.json'),x)
    print(row)
if __name__=='__main__':
    os.umask(0o077)
    {'compile':compile_new,'count':count_new,'finish':finish}[sys.argv[1]]()

def refresh(p,stage):
    """Replace old ERP-only references and validate all other inputs exactly."""
    img=image()
    sources=replace_refs(p['sources'],p['image'],img)
    p.update(sources=sources,image=img,catalog=ref(ER/'compiled.json'),prepared=ref(SEED/'prepared.json'),
            source_sequence=ref(SEQ),prepared_sources=[ref(f) for f in (SEED/'formal-fixture-app').rglob('*')if f.is_file() and f.suffix in ('.py','.jac','.json')])
    p['pilot']=None
    assert p['route']['app']==APP
    return p

def update_bindings(b,kind):
    from copy import deepcopy
    b=deepcopy(b)
    util=kind=='util'
    im=b['image'];img=image()
    key='source_closure_ref' if util else 'source_closure'
    closure=check(b[key])
    closure['files']=replace_refs(closure['files'],im,img)
    b[key]=write(ER/(kind+'-'+b[key]['sha256'][:16]+'-closure.json'),closure) if not (ER/(kind+'-'+b[key]['sha256'][:16]+'-closure.json')).exists() else ref(ER/(kind+'-'+b[key]['sha256'][:16]+'-closure.json'))
    assert check(b[key])==closure
    b['image']=img
    b['catalog_ref' if util else 'catalog']=ref(ER/('compiled.json' if util else 'count-catalog.json'))
    if not util:
        b['prepared']=ref(SEED/'prepared.json')
        receipt=ER/'source-reuse.json'
        if not receipt.exists():
            write(receipt,dict(passed=True,seed_prepared=b['prepared'],seed_version=ref(SEED/'version.json'),
              seed_result=ref(SEED/'seed-result.json'),image=img,source_closure=b[key],
              reuse='Corrected ERPNext image with bom_6; identical seed across this run.'))
        b['source_reuse']=ref(receipt)
    return b
