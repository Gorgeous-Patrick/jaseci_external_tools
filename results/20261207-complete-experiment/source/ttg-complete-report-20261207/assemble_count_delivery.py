"""Assemble final count CSV without recomputing captures or timing outcomes."""
import argparse
import csv
import hashlib
import json
from pathlib import Path


def ref(path):
    p=Path(path).resolve(strict=True)
    return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())


def read_ref(r):
    assert ref(r['path'])=={k:r[k] for k in ('path','sha256')}
    return json.loads(Path(r['path']).read_text())


def main(args):
    out=args.output; assert not out.exists();out.mkdir(parents=True)
    sources=[ref(p) for p in (args.deep,args.remaining,args.jdrive,args.keycloak,args.performance)]
    deep=read_ref(sources[0]);remaining=read_ref(sources[1]);jdrive=read_ref(sources[2]);keycloak=read_ref(sources[3])
    assert all(d['passed'] for d in (deep,remaining,jdrive,keycloak))
    rows={r['case_id']:dict(r) for r in deep['rows']+remaining['rows']}
    ji=read_ref(jdrive['strict_intra_ref'])
    rows['jdrive255']=dict(case_id='jdrive255',native_accesses=jdrive['native_accesses'],
       dynamic_sqlblocks=jdrive['dynamic_sqlblocks'],dynamic_uncovered_accesses=jdrive['dynamic_uncovered_native_accesses'],
       intra_groups=ji['intra_groups'],intra_uncovered_accesses=ji['intra_uncovered_accesses'],
       intra_unknown_accesses=ji['intra_unknown_accesses'],intra_effective_units=ji['intra_effective_units'],
       evidence_status=jdrive['dynamic_sqlblock_status'],refs=dict(receipt=sources[2]))
    for r in keycloak['rows']:
        assert r['case_id'] not in rows
        rows[r['case_id']]=r
    with args.performance.open(newline='') as f:
        order=[r for r in csv.DictReader(f) if r['mode']=='off']
    assert len(rows)==len(order)==17 and set(rows)=={r['case_id'] for r in order}
    fields=['case_id','app','scale','native_accesses','intra_groups','intra_uncovered_accesses',
      'intra_unknown_accesses','intra_effective_units','dynamic_sqlblocks','dynamic_uncovered_accesses',
      'dynamic_unknown_accesses','dynamic_effective_units','evidence_status','group_evidence_method']
    exports=[]
    for p in order:
        r=rows[p['case_id']]
        assert r['intra_unknown_accesses']==0
        item={k:r[k] for k in fields if k in r}
        item.update(app=p['label'],scale='larger',dynamic_unknown_accesses=0,
            dynamic_effective_units=r['dynamic_sqlblocks']+r['dynamic_uncovered_accesses'],
            evidence_status='complete',group_evidence_method=r['evidence_status'])
        if p['case_id']=='jdrive255':item['app']='JDrive 255 folders';item['scale']='255 folders'
        if p['case_id']=='daytrader/holdings100':item['app']='DayTrader 100 holdings / 50 symbols';item['scale']='100 holdings / 50 symbols'
        assert item['intra_effective_units']==r['intra_groups']+r['intra_uncovered_accesses']
        assert 0<=item['dynamic_effective_units']<=r['native_accesses']
        exports.append(item)
    cp=out/'dynamic-counts.csv'
    with cp.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(exports)
    ep=out/'evidence-index.json'
    ep.write_text(json.dumps(dict(passed=True,inputs=sources,rows=list(rows.values()),
        semantics='Dynamic demand-linked groups; ungrouped native Accesses remain singleton fallback. No jobs/static-template substitution.',
        no_business_execution=True),indent=2)+'\n')
    receipt=dict(passed=True,input_refs=sources,output_refs=[ref(cp),ref(ep)],
        source=ref(Path(__file__)),cases=17)
    (out/'assembly-manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('deep','remaining','jdrive','keycloak','performance','output'):
        p.add_argument('--'+name,type=Path,required=True)
    main(p.parse_args())
