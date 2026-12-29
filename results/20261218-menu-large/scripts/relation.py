"""Sensitivity analysis. Canonicalize only the origin slot of a one-hop menu batch.
Uses the verified physical seed offline, never in a request or in any cache proof.
"""
from fold import *
from uuid import UUID
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'visitweave-large-db-utilization-20261216'))
from utilization_analyze import analyze,summary_from_rows
def uid(s):return str(UUID(str(s)))
def project(event,edges):
    if event['kind'] not in ('fetched','demand') or event.get('unit')!='relationship':return
    unit,valid,key,target,edge=event['identity']
    assert unit=='relationship' and key[:2]==['pairs',1]
    row=edges[uid(edge)]
    assert not row['undirected'] and dict(key[3])['h1et']==row['arch_type']
    assert uid(row['src'])!=uid(row['dst'])
    if uid(row['dst'])==uid(target):origin=uid(row['src'])
    else:
        assert uid(row['src'])==uid(target)
        origin=uid(row['dst'])
    origins=dict(key[3])['origin']
    assert origins.count(origin)==1 and (event['kind']=='demand' or len(origins)==1)
    for item in key[3]:
        if item[0]=='origin':item[1]=[origin]
def run(batch,out):
    final=read(E/batch/'final.json')
    accepted=final['accepted'];assert final['passed']
    result=[];per_op=[];alias=[]
    for item in accepted:
        receipt=obj(item['receipt']);r=receipt['row']
        if r['kind']!='util' or r['stage']!='main':continue
        home=Path(item['receipt']['path']).parent
        sub=home/r['name']
        seed=E/names[r['i']]
        edges={uid(x['id']):x for x in obj(read(seed/'seed-result.json')['selected_snapshot']) if x['kind']=='EdgeAnchor'}
        p=sub/'utilization-receipt.json'
        util=read(p) if p.is_file() else json.loads(gzip.decompress(Path(str(p)+'.gz').read_bytes()))
        assert util['passed'] and util['complete'] and len(util['capture_references'])==55
        proc=[];calls=0;copies=0
        for ref in util['capture_references']:
            chunk=obj(ref)
            if chunk['events'][0]['phase']!='evaluation':continue
            for event in chunk['events']:
                project(event,edges)
                if event['kind']=='verified_menu_alias':
                    calls+=1;copies+=len(event['copies'])
            analysis=analyze(chunk)['workflows']
            row,=[x for x in analysis if x['unit']=='relationship']
            assert row['complete'] and row['phase']=='evaluation'
            proc.append(row)
            ident=dict(app=s.cases[r['i']]['app'],mode=r['mode'],repeat=r['repeat'],pid=row['process_id'])
            per_op.append(dict(ident,operation=chunk['events'][0]['stage'],**row['counts']))
        assert len(proc)==40
        merged,=summary_from_rows(proc)['processes']
        assert merged['complete']
        assert merged['metrics']['overfetch']==merged['counts']['P_minus_U']
        result.append(dict(ident,**{k:v/8 for k,v in merged['counts'].items()},**dict(merged['metrics'],overfetch=merged['metrics']['overfetch']/8)))
        alias.append(dict(ident,alias_keys=calls,member_references=copies))
    metrics='P D intersection U P_minus_U P_minus_D prefetch_accuracy prefetch_coverage effective_utilization overfetch'.split()
    sums=list(aggregate(result,[],metrics));assert len(sums)==8
    for k,g in group(per_op,'app','operation'):
        assert len(g)==96 and len({x['D']for x in g})==1,k
    out.mkdir()
    for name,rows in [('processes',result),('requests',per_op),('aliases',alias),('normalized',sums)]:export(out/(name+'.csv'),rows)
if __name__=='__main__':run(sys.argv[1],E/sys.argv[2])
