"""Post-stop Deep catalog and actual bound-instance/job counts, not templates alone."""
import json
import sys
from pathlib import Path
from performance import read,ref

def run(index_path,output):
    index=json.loads(Path(index_path).read_text())
    assert index['passed'] and index['source_after_passed'] and index['stopped']['after']['pg_status']==3
    assert len(index['rows'])==90
    rows=[]
    for row in index['rows']:
        summary=read(row['summary']);evidence=read(summary['block_evidence']);catalog=read(summary['catalog'])
        declared=[w for w in catalog['walkers'] if w['walker_role']=='business_entry']
        assert declared and all(len(w['blocks'])==1 for w in declared)
        ids={r['request_id'] for w in summary['workflows'] for r in w['business_requests']}
        assert len(ids)==18
        mode=summary['cell']['mode'];observed=[]
        if mode!='off':
            for rid in sorted(ids):
                scopes=[s for s in evidence['native_scopes'] if s['origin_request_id']==rid]
                instances={};dropped=0
                for scope in scopes:
                    registry=scope['summary']['fusion'].get('background_sql',{}).get('sql_blocks',{})
                    dropped+=registry.get('dropped_bindings',0)
                    for b in registry.get('instances',[]):instances[b['instance_id']]=b
                assert len(instances)==1 and dropped==0,(summary['cell'],rid,len(instances),dropped)
                instance=next(iter(instances.values()))
                assert instance['activations'],(summary['cell'],rid)
                jobs=[j['native_event'] for j in evidence['job_events'] if j['phase']=='submitted' and j['origin_request_id']==rid]
                assert len(jobs)==1
                observed.append(dict(request_id=rid,instance_id=instance['instance_id'],block_id=instance['block_id'],
                    activations=len(instance['activations']),submitted_jobs=1,
                    submitted_regions=sum(bool(j.get('sql_region_id')) for j in jobs)))
        else:assert not evidence['job_events']
        rows.append(dict(cell=summary['cell'],business_requests=len(ids),
            catalog=[dict(walker=w['walker'],blocks=len(w['blocks']),regions=len(w['regions'])) for w in declared],
            bound_instances=observed,evidence=summary['block_evidence'],catalog_ref=summary['catalog']))
    Path(output).write_text(json.dumps(dict(passed=True,index=ref(index_path),rows=rows,
        definition='One actual demand-time bound output-tree instance and one submitted job per enabled native request, plus unchanged complete business/state oracles. Native activations are retained separately and not counted as new blocks. This is not a new resolver-level Access-count experiment.'),indent=2)+'\n')
    print(json.dumps(dict(passed=True,cells=len(rows),enabled_requests=sum(len(r['bound_instances'])for r in rows))))
if __name__=='__main__':run(*sys.argv[1:])
