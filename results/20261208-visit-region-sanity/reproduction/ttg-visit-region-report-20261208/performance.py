"""Post-stop summary arithmetic; preserve all independent process vectors."""
import csv
import hashlib
import json
import statistics
import sys
from pathlib import Path

def ref(path):
    path=Path(path).resolve();return dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
def read(r):
    assert ref(r['path'])==r;return json.loads(Path(r['path']).read_text())
def run(index_path, output):
    index=json.loads(Path(index_path).read_text())
    assert index['passed'] and index['source_after_passed'] and not index['cleanup_errors']
    assert index['guard_error'] is None and index['tunnel_exit']==0
    assert index['stopped']['after']['pg_status']==3 and not index['stopped']['after']['pidfile_exists']
    assert all(p['exit_code']==0 for p in index['owned_processes'])
    plan=read(index['plan']);assert len(index['rows'])==plan['declared']['process_cells']
    processes=[]
    for row in index['rows']:
        s=read(row['summary']);assert s['passed'] and s['native_and_physical_oracles_passed']
        c=s['cell']
        for phase,n in [('cold',1),('warmup',2),('evaluation',3)]:
            wf=[w for w in s['workflows'] if w['phase']==phase]
            assert len(wf)==n
            assert all(all(r['business_oracle_passed'] for r in w['business_requests']) for w in wf)
            values=[w['total_http_ms'] for w in wf]
            operation_ids=[r['operation_id'] for r in wf[0]['business_requests']]
            assert all([r['operation_id'] for r in w['business_requests']]==operation_ids for w in wf)
            operations={op:[w['business_requests'][i]['http_ms'] for w in wf]
                        for i,op in enumerate(operation_ids)}
            processes.append(dict(case=c['case_id'],mode=c['mode'],repeat=c['repeat'],phase=phase,
                mean_ms=statistics.mean(values),workflow_ms=values,summary=row['summary'],
                operation_http_ms=operations,
                mechanism=s['mechanism'].get('visit_dependencies'),
                scopes=[dict(counts=x['counts']) for x in s['mechanism']['scopes']]))
    table=[]
    for case in plan['cases']:
        vectors={}
        for mode in plan['modes']:
            p=sorted((x for x in processes if x['case']==case and x['mode']==mode and x['phase']=='evaluation'),key=lambda x:x['repeat'])
            assert [x['repeat'] for x in p]==[0,1,2]
            vectors[mode]=[x['mean_ms'] for x in p]
        points={m:statistics.mean(v) for m,v in vectors.items()}
        table.append(dict(case=case,off_ms=points['off'],base_ms=points['base'],adaptive_ms=points['adaptive'],
            base_vs_off_pct=100*(points['base']/points['off']-1),adaptive_vs_off_pct=100*(points['adaptive']/points['off']-1),
            base_paired_ratios=[b/o for b,o in zip(vectors['base'],vectors['off'])],
            adaptive_paired_ratios=[a/o for a,o in zip(vectors['adaptive'],vectors['off'])],vectors=vectors))
    out=Path(output);out.mkdir(parents=True,exist_ok=False)
    result=dict(passed=True,index=ref(index_path),plan=index['plan'],rows=table,processes=processes,
        method='Per-process arithmetic mean of three evaluation full-workflow HTTP sums, then equal arithmetic mean of three fresh processes. Fixed fixture; process repeats are not independent fixture draws. Cold/warmup retained separately. Post-response drain excluded from HTTP; common compact observer included. No CI/equivalence claim from n=3.')
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    fields=['case','off_ms','base_ms','adaptive_ms','base_vs_off_pct','adaptive_vs_off_pct']
    with (out/'performance.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(table)
    (out/'manifest.json').write_text(json.dumps(dict(passed=True,source=ref(__file__),files=[ref(p) for p in out.iterdir()]),indent=2)+'\n')
    print((out/'performance.csv').read_text())
if __name__=='__main__':run(*sys.argv[1:])
